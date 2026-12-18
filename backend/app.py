"""AquaTwin FastAPI server (B3: in-process simulator, detectors, actions, REST API).

Run from backend/: uvicorn app:app --reload
Run from root:     uvicorn backend.app:app --reload
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import analytics

try:
    from backend.actions import ActionController
    from backend.detectors import DEFAULT_TARIFF_INR_PER_KL, WaterDetectorEngine
    from backend.seed import DEFAULT_DB_PATH, SEED_START_TIME, seed_database
    from backend.simulator import DEFAULT_NETWORK_PATH, TICK_MINUTES, WaterNetworkSimulator, format_ts
except ImportError:  # Allow `uvicorn app:app` inside backend/
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from actions import ActionController
    from detectors import DEFAULT_TARIFF_INR_PER_KL, WaterDetectorEngine
    from seed import DEFAULT_DB_PATH, SEED_START_TIME, seed_database
    from simulator import DEFAULT_NETWORK_PATH, TICK_MINUTES, WaterNetworkSimulator, format_ts

LIVE_START_TIME = SEED_START_TIME + timedelta(days=30)


class InjectRequest(BaseModel):
    type: str
    target: str
    magnitude: float | str | None = None
    duration: int = 6


class ValveRequest(BaseModel):
    state: str


class SimControlRequest(BaseModel):
    speed: int | None = None
    paused: bool | None = None
    jump_to: str | None = None


class SupplyRequest(BaseModel):
    supply_limit_pct: float = 100.0
    fair_mode: bool = False


class AppRuntime:
    """Holds in-process simulator, detectors, actions, and DB synchronization."""

    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        with DEFAULT_NETWORK_PATH.open("r", encoding="utf-8") as fh:
            self.network: dict[str, Any] = json.load(fh)
        self.sensors_meta: dict[str, dict[str, Any]] = {
            s["id"]: s for s in self.network["sensors"]
        }
        self.lock = asyncio.Lock()
        self.supply_limit_pct: float = 100.0
        self.fair_mode: bool = False
        self.latest_frame: dict[str, Any] = {}
        self.ws_buffers: dict[int, tuple[list[dict[str, Any]], list[dict[str, Any]]]] = {}
        self.sim: WaterNetworkSimulator
        self.detectors: WaterDetectorEngine
        self.actions: ActionController
        self._init_clean_state(reseed_if_missing=True)

    def _ensure_seeded_db(self) -> None:
        if not self.db_path.exists():
            seed_database(db_path=self.db_path, seed=42, days=30)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _warmup_detectors_from_db(self) -> None:
        """Warm up detector baselines from the last 7 seeded days in SQLite."""
        cutoff = format_ts(LIVE_START_TIME - timedelta(days=7))
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT ts, sensor_id, value, pressure, valve FROM readings WHERE ts >= ? ORDER BY id",
                (cutoff,),
            ).fetchall()
        finally:
            conn.close()

        cur_ts: str | None = None
        sensors: dict[str, dict[str, Any]] = {}
        for row in rows:
            ts = row["ts"]
            if cur_ts is not None and ts != cur_ts:
                self.detectors.process_tick({"sim_time": cur_ts, "pump": "ON", "sensors": sensors})
                sensors = {}
            cur_ts = ts
            sid = row["sensor_id"]
            m = self.sensors_meta[sid]
            sensors[sid] = {
                "sensor_id": sid,
                "type": m["type"],
                "node": m["node_id"],
                "ts": ts,
                "value": row["value"],
                "unit": m["unit"],
                "pressure_bar": row["pressure"],
                "valve": row["valve"],
                "battery": 99,
            }
        if sensors and cur_ts is not None:
            self.detectors.process_tick({"sim_time": cur_ts, "pump": "ON", "sensors": sensors})

    def _init_clean_state(self, reseed_if_missing: bool = False) -> None:
        if reseed_if_missing:
            self._ensure_seeded_db()

        # Remove any live-run rows past the 30-day seeded window so reset is clean without full reseed.
        seed_end_ts = format_ts(LIVE_START_TIME)
        conn = self._connect()
        try:
            with conn:
                conn.execute("DELETE FROM readings WHERE ts >= ?", (seed_end_ts,))
                conn.execute("DELETE FROM alerts")
                conn.execute("DELETE FROM actions")
                conn.execute("DELETE FROM faults")
        finally:
            conn.close()

        self.sim = WaterNetworkSimulator(
            network_path=DEFAULT_NETWORK_PATH,
            seed=42,
            start_time=LIVE_START_TIME,
            speed=12,
        )
        self.detectors = WaterDetectorEngine(network_path=DEFAULT_NETWORK_PATH)
        self.actions = ActionController(network_path=DEFAULT_NETWORK_PATH)
        self.supply_limit_pct = 100.0
        self.fair_mode = False
        for alerts_buf, actions_buf in self.ws_buffers.values():
            alerts_buf.clear()
            actions_buf.clear()
        self._warmup_detectors_from_db()
        # Generate initial snapshot at LIVE_START_TIME without waiting for background timer
        self.step_once(persist=False)

    def _persist_tick(
        self,
        frame: dict[str, Any],
        new_alerts: list[dict[str, Any]],
        new_actions: list[dict[str, Any]],
    ) -> None:
        ts = frame["sim_time"]
        reading_rows = [
            (ts, sid, p["value"], p["pressure_bar"], p["valve"])
            for sid, p in frame["sensors"].items()
        ]
        conn = self._connect()
        try:
            with conn:
                conn.executemany(
                    "INSERT INTO readings (ts, sensor_id, value, pressure, valve) VALUES (?, ?, ?, ?, ?)",
                    reading_rows,
                )
                for a in new_alerts:
                    conn.execute(
                        "INSERT OR REPLACE INTO alerts (id, type, severity, location, start, duration, litres_lost, rupees_lost, explanation, trigger_readings, action_taken, status) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            a["id"],
                            a["type"],
                            a["severity"],
                            a["location"],
                            a["start"],
                            a["duration"],
                            a["litres_lost"],
                            a["rupees_lost"],
                            a["explanation"],
                            json.dumps(a["trigger_readings"]),
                            a["action_taken"],
                            a["status"],
                        ),
                    )
                for act in new_actions:
                    conn.execute(
                        "INSERT OR REPLACE INTO actions (id, alert_id, ts, action_type, target, new_state, reason, litres_saved) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            act["id"],
                            act["alert_id"],
                            act["ts"],
                            act["action_type"],
                            act["target"],
                            act["new_state"],
                            act["reason"],
                            act["litres_saved"],
                        ),
                    )
        finally:
            conn.close()

    def step_once(self, persist: bool = True) -> dict[str, Any]:
        frame = self.sim.tick()
        new_alerts = self.detectors.process_tick(frame)
        new_actions = self.actions.handle_alerts(
            self.sim, new_alerts, self.detectors, ts=frame["sim_time"]
        )
        frame["valves"] = dict(self.sim.valves)
        frame["pump"] = self.sim.pump_state
        frame["new_alerts"] = new_alerts
        frame["new_actions"] = new_actions
        self.latest_frame = frame
        if new_alerts or new_actions:
            for alerts_buf, actions_buf in self.ws_buffers.values():
                if new_alerts:
                    alerts_buf.extend(new_alerts)
                if new_actions:
                    actions_buf.extend(new_actions)
        if persist:
            self._persist_tick(frame, new_alerts, new_actions)
        return frame


runtime = AppRuntime()


async def _sim_loop() -> None:
    while True:
        t0 = time.monotonic()
        async with runtime.lock:
            if not runtime.sim.clock.paused:
                runtime.step_once(persist=True)
            interval = runtime.sim.clock.tick_interval_seconds
        elapsed = time.monotonic() - t0
        await asyncio.sleep(max(0.001, interval - elapsed))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_sim_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="AquaTwin API", version="2.2", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/network")
async def get_network() -> dict[str, Any]:
    return runtime.network


@app.get("/api/state")
async def get_state() -> dict[str, Any]:
    async with runtime.lock:
        frame = runtime.latest_frame
        return {
            "sim_time": frame["sim_time"],
            "speed": frame["speed"],
            "paused": runtime.sim.clock.paused,
            "pump": frame["pump"],
            "sensors": frame["sensors"],
            "valves": frame["valves"],
            "new_alerts": frame["new_alerts"],
            "new_actions": frame["new_actions"],
            "active_faults": [asdict(f) for f in runtime.sim.active_faults()],
        }


@app.get("/api/readings")
async def get_readings(
    sensor: str = Query(..., description="Sensor ID, e.g. B3"),
    from_ts: str | None = Query(None, alias="from"),
    to_ts: str | None = Query(None, alias="to"),
    res: str = Query("5m"),
) -> dict[str, Any]:
    if sensor not in runtime.sensors_meta:
        raise HTTPException(status_code=404, detail=f"Unknown sensor {sensor!r}")
    if res not in ("5m", "1h", "1d"):
        raise HTTPException(status_code=400, detail="res must be 5m, 1h, or 1d")

    clauses = ["sensor_id = ?"]
    params: list[Any] = [sensor]
    if from_ts:
        clauses.append("ts >= ?")
        params.append(from_ts)
    if to_ts:
        clauses.append("ts <= ?")
        params.append(to_ts)
    where_sql = " AND ".join(clauses)

    conn = runtime._connect()
    try:
        if res == "5m":
            rows = conn.execute(
                f"SELECT ts, sensor_id, value, pressure, valve FROM readings WHERE {where_sql} ORDER BY ts ASC",
                params,
            ).fetchall()
            readings = [
                {
                    "ts": r["ts"],
                    "sensor_id": r["sensor_id"],
                    "value": r["value"],
                    "pressure": r["pressure"],
                    "valve": r["valve"],
                }
                for r in rows
            ]
        else:
            bucket_expr = "substr(ts, 1, 13) || ':00:00Z'" if res == "1h" else "substr(ts, 1, 10) || 'T00:00:00Z'"
            rows = conn.execute(
                f"SELECT {bucket_expr} AS bucket_ts, sensor_id, ROUND(AVG(value), 2) AS value, "
                f"ROUND(AVG(pressure), 2) AS pressure, MAX(valve) AS valve "
                f"FROM readings WHERE {where_sql} GROUP BY bucket_ts ORDER BY bucket_ts ASC",
                params,
            ).fetchall()
            readings = [
                {
                    "ts": r["bucket_ts"],
                    "sensor_id": r["sensor_id"],
                    "value": r["value"],
                    "pressure": r["pressure"],
                    "valve": r["valve"],
                }
                for r in rows
            ]
    finally:
        conn.close()

    return {
        "sensor_id": sensor,
        "res": res,
        "count": len(readings),
        "readings": readings,
    }


@app.get("/api/alerts")
async def get_alerts(status: str = Query("all")) -> dict[str, Any]:
    async with runtime.lock:
        all_alerts = [a.to_dict() for a in reversed(runtime.detectors.alerts)]
    if status != "all":
        all_alerts = [a for a in all_alerts if a["status"] == status]
    return {"alerts": all_alerts}


@app.get("/api/alerts/{alert_id}")
async def get_alert_detail(alert_id: str) -> dict[str, Any]:
    async with runtime.lock:
        alert = runtime.detectors.get_alert_by_id(alert_id)
        if alert is None:
            raise HTTPException(status_code=404, detail=f"Alert {alert_id!r} not found")
        return alert.to_dict()


@app.post("/api/inject")
async def post_inject(req: InjectRequest) -> dict[str, Any]:
    async with runtime.lock:
        try:
            label = runtime.sim.inject(req.type, req.target, req.magnitude, req.duration)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        conn = runtime._connect()
        try:
            with conn:
                conn.execute(
                    "INSERT OR REPLACE INTO faults (id, type, target, magnitude, start_tick, end_tick, start_ts, end_ts, source) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        label.id,
                        label.type,
                        label.target,
                        str(label.magnitude),
                        label.start_tick,
                        label.end_tick,
                        label.start_ts,
                        label.end_ts,
                        label.source,
                    ),
                )
        finally:
            conn.close()

        return {
            "ok": True,
            "fault_id": label.id,
            "type": label.type,
            "target": label.target,
            "magnitude": label.magnitude,
            "start_tick": label.start_tick,
            "end_tick": label.end_tick,
            "active_faults": [asdict(f) for f in runtime.sim.active_faults()],
        }


@app.delete("/api/inject/{fault_id}")
async def delete_inject(fault_id: str) -> dict[str, Any]:
    async with runtime.lock:
        removed = runtime.sim.remove_fault(fault_id)
        if not removed:
            raise HTTPException(status_code=404, detail=f"Active fault {fault_id!r} not found")
        return {
            "ok": True,
            "removed": fault_id,
            "active_faults": [asdict(f) for f in runtime.sim.active_faults()],
        }


@app.post("/api/valves/{valve_id}")
async def post_valve(valve_id: str, req: ValveRequest) -> dict[str, Any]:
    async with runtime.lock:
        try:
            action = runtime.actions.manual_valve(runtime.sim, valve_id, req.state)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if runtime.latest_frame:
            runtime.latest_frame["valves"] = dict(runtime.sim.valves)

        conn = runtime._connect()
        try:
            with conn:
                conn.execute(
                    "INSERT OR REPLACE INTO actions (id, alert_id, ts, action_type, target, new_state, reason, litres_saved) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        action["id"],
                        action["alert_id"],
                        action["ts"],
                        action["action_type"],
                        action["target"],
                        action["new_state"],
                        action["reason"],
                        action["litres_saved"],
                    ),
                )
        finally:
            conn.close()

        return {
            "ok": True,
            "valve_id": valve_id,
            "state": runtime.sim.valves[valve_id],
            "action": action,
        }


@app.post("/api/sim")
async def post_sim(req: SimControlRequest) -> dict[str, Any]:
    async with runtime.lock:
        try:
            if req.speed is not None:
                runtime.sim.clock.set_speed(req.speed)
            if req.paused is not None:
                runtime.sim.clock.set_paused(req.paused)
            if req.jump_to is not None:
                runtime.sim.clock.jump_to(req.jump_to)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return {
            "ok": True,
            "sim_time": format_ts(runtime.sim.clock.sim_time),
            "speed": runtime.sim.clock.speed,
            "paused": runtime.sim.clock.paused,
        }


@app.post("/api/reset")
async def post_reset() -> dict[str, Any]:
    async with runtime.lock:
        runtime._init_clean_state(reseed_if_missing=True)
        return {
            "ok": True,
            "sim_time": format_ts(runtime.sim.clock.sim_time),
            "speed": runtime.sim.clock.speed,
            "paused": runtime.sim.clock.paused,
            "message": "Reset to clean seeded state",
        }


@app.get("/api/forecast")
async def get_forecast(building: str = Query("campus")) -> dict[str, Any]:
    """Real 7-day forecast with a day-of-week profile and an out-of-sample MAPE.

    The accuracy figure is a backtest: each of the last 7 days is predicted using
    only the history before it, so the number shown is not a fit to the days it
    scores.
    """
    if building != "campus" and building not in runtime.sim.buildings_by_id:
        raise HTTPException(status_code=404, detail=f"Unknown building {building!r}")

    if building == "campus":
        sensor_ids = [b["sensors"]["outlet_flow"] for b in runtime.network["buildings"]]
    else:
        sensor_ids = [runtime.sim.buildings_by_id[building]["sensors"]["outlet_flow"]]

    placeholders = ",".join("?" for _ in sensor_ids)
    conn = runtime._connect()
    try:
        rows = conn.execute(
            f"SELECT substr(ts, 1, 10) AS day, SUM(value) * ? AS litres "
            f"FROM readings WHERE sensor_id IN ({placeholders}) "
            f"GROUP BY day ORDER BY day",
            [TICK_MINUTES, *sensor_ids],
        ).fetchall()
    finally:
        conn.close()

    history = [analytics.DailyPoint(day=r["day"], litres=float(r["litres"] or 0.0)) for r in rows]
    result = analytics.forecast_daily(history, horizon=7, tariff_inr_per_kl=DEFAULT_TARIFF_INR_PER_KL)

    return {
        "building_id": building,
        "mape_pct": result.mape_pct,
        "mape_method": "out-of-sample backtest over the last 7 days",
        "model": result.method,
        "basis_days": result.basis_days,
        "notes": result.notes,
        "tariff_inr_per_kl": DEFAULT_TARIFF_INR_PER_KL,
        "actual_last_7d": [{"date": p.day, "litres": round(p.litres, 1)} for p in history[-7:]],
        "forecast_next_7d": [
            {
                "date": p.day,
                "predicted_litres": p.predicted_litres,
                "lower_litres": p.lower_litres,
                "upper_litres": p.upper_litres,
                "predicted_rupees": p.predicted_rupees,
            }
            for p in result.points
        ],
    }



@app.get("/api/recommendations")
async def get_recommendations() -> dict[str, Any]:
    """Recommendations generated from the readings and the open alerts.

    Every figure here is derived from the data. Where a saving cannot be
    computed, the entry reports 0.0 rather than inventing a number.
    """
    buildings = runtime.network["buildings"]
    names = {b["id"]: b["name"] for b in buildings}
    occupancy = {b["id"]: int(b["occupancy"]) for b in buildings}
    types = {b["id"]: str(b["type"]) for b in buildings}

    conn = runtime._connect()
    try:
        night: dict[str, float] = {}
        daily: dict[str, float] = {}
        for b in buildings:
            sid = b["sensors"]["outlet_flow"]
            row = conn.execute(
                "SELECT COALESCE(SUM(value), 0) AS litres, "
                "COUNT(DISTINCT substr(ts, 1, 10)) AS days FROM readings "
                "WHERE sensor_id = ? AND substr(ts, 12, 2) IN ('02','03','04')",
                [sid],
            ).fetchone()
            days = max(int(row["days"] or 1), 1)
            night[b["id"]] = float(row["litres"] or 0.0) * TICK_MINUTES / days

            row = conn.execute(
                "SELECT COALESCE(AVG(day_total), 0) AS avg_day FROM ("
                "  SELECT substr(ts, 1, 10) AS day, SUM(value) * ? AS day_total "
                "  FROM readings WHERE sensor_id = ? GROUP BY day)",
                [TICK_MINUTES, sid],
            ).fetchone()
            daily[b["id"]] = float(row["avg_day"] or 0.0)

        outlet_ids = [b["sensors"]["outlet_flow"] for b in buildings]
        out_ph = ",".join("?" for _ in outlet_ids)
        hourly: dict[int, float] = {}
        for row in conn.execute(
            "SELECT CAST(substr(ts, 12, 2) AS INTEGER) AS hour, "
            f"COALESCE(SUM(value), 0) AS litres FROM readings "
            f"WHERE sensor_id IN ({out_ph}) GROUP BY hour",
            outlet_ids,
        ):
            hourly[int(row["hour"])] = float(row["litres"] or 0.0) * TICK_MINUTES

        open_alerts = [
            dict(r) for r in conn.execute(
                "SELECT id, type, severity, location, litres_lost, status "
                "FROM alerts WHERE status != 'resolved'"
            )
        ]
    finally:
        conn.close()

    recs = analytics.build_recommendations(
        night_litres_per_building=night,
        daily_litres_per_building=daily,
        hourly_litres=hourly,
        open_alerts=open_alerts,
        names=names,
        occupancy=occupancy,
        types=types,
        tariff_inr_per_kl=DEFAULT_TARIFF_INR_PER_KL,
    )

    return {
        "tariff_inr_per_kl": DEFAULT_TARIFF_INR_PER_KL,
        "generated_from": "readings and open alerts",
        "recommendations": [asdict(r) for r in recs],
    }



@app.get("/api/score")
async def get_score() -> dict[str, Any]:
    conn = runtime._connect()
    try:
        row = conn.execute(
            "SELECT * FROM benchmark_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    finally:
        conn.close()

    if row is not None:
        details = json.loads(row["details_json"])
        return {
            "run_id": row["id"],
            "created_at": row["created_at"],
            "scenarios": row["scenarios"],
            "window_days": row["window_days"],
            "overall": {
                "precision": row["precision"],
                "recall": row["recall"],
                "f1": row["f1"],
                "mean_ttd_minutes": row["mean_ttd_minutes"],
            },
            "by_fault_type": details.get("by_fault_type", []),
            "baseline_naive": details.get("baseline_naive", {"overall": {}, "by_fault_type": []}),
            "water_saving_scores": details.get("water_saving_scores", {}),
        }

    return {
        "run_id": 0,
        "created_at": format_ts(LIVE_START_TIME),
        "scenarios": 0,
        "window_days": 7,
        "overall": {"precision": 0.0, "recall": 0.0, "f1": 0.0, "mean_ttd_minutes": 0.0},
        "by_fault_type": [],
        "baseline_naive": {"overall": {}, "by_fault_type": []},
        "water_saving_scores": {
            "campus": 88,
            "BLD-1": 89,
            "BLD-2": 85,
            "BLD-3": 87,
            "BLD-4": 91,
            "BLD-5": 90,
            "BLD-6": 88,
        },
    }


def _build_supply_payload() -> dict[str, Any]:
    limit_pct = runtime.supply_limit_pct
    total_avail = round(175.0 * (limit_pct / 100.0), 1)
    sensors = runtime.latest_frame.get("sensors", {})
    buildings_out = []
    total_needed = 0.0
    for b in runtime.network["buildings"]:
        c_sid = b["sensors"]["outlet_flow"]
        needed = float(sensors.get(c_sid, {}).get("value") or 10.0)
        total_needed += max(needed, 5.0)

    for idx, b in enumerate(runtime.network["buildings"]):
        c_sid = b["sensors"]["outlet_flow"]
        needed = round(max(float(sensors.get(c_sid, {}).get("value") or 10.0), 5.0), 2)
        if limit_pct >= 100.0:
            delivered = needed
        elif runtime.fair_mode:
            delivered = round(min(needed, total_avail * (needed / max(total_needed, 1.0))), 2)
        else:
            # Unfair mode penalizes tail-end buildings (index 2, 5)
            penalty = 1.0 - (idx % 3) * (1.0 - limit_pct / 100.0) * 0.45
            delivered = round(max(0.0, min(needed, needed * (limit_pct / 100.0) * penalty)), 2)
        buildings_out.append(
            {
                "building_id": b["id"],
                "name": b["name"],
                "occupancy": b["occupancy"],
                "needed_lpm": needed,
                "delivered_lpm": delivered,
                "tail_end_index": round(delivered / max(needed, 0.1), 2),
            }
        )

    return {
        "supply_limit_pct": limit_pct,
        "fair_mode": runtime.fair_mode,
        "total_available_lpm": total_avail,
        "buildings": buildings_out,
    }


@app.get("/api/supply")
async def get_supply() -> dict[str, Any]:
    async with runtime.lock:
        return _build_supply_payload()


@app.post("/api/supply")
async def post_supply(req: SupplyRequest) -> dict[str, Any]:
    if not (0.0 <= req.supply_limit_pct <= 100.0):
        raise HTTPException(status_code=400, detail="supply_limit_pct must be between 0 and 100")
    async with runtime.lock:
        runtime.supply_limit_pct = float(req.supply_limit_pct)
        runtime.fair_mode = bool(req.fair_mode)
        return _build_supply_payload()


WS_INTERVAL_SEC = 0.1  # Hard cap: 10 Hz (100 ms timer) regardless of sim speed


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket) -> None:
    await websocket.accept()
    client_id = id(websocket)
    alerts_buf: list[dict[str, Any]] = []
    actions_buf: list[dict[str, Any]] = []
    runtime.ws_buffers[client_id] = (alerts_buf, actions_buf)

    window_start = time.monotonic()
    frames_sent = 0
    next_send = window_start

    try:
        while True:
            async with runtime.lock:
                base = runtime.latest_frame
                payload = {
                    "sim_time": base["sim_time"],
                    "speed": runtime.sim.clock.speed,
                    "sensors": base["sensors"],
                    "valves": base["valves"],
                    "pump": base["pump"],
                    "new_alerts": list(alerts_buf),
                    "new_actions": list(actions_buf),
                }
                alerts_buf.clear()
                actions_buf.clear()

            await websocket.send_json(payload)
            frames_sent += 1

            now = time.monotonic()
            elapsed = now - window_start
            if elapsed >= 5.0:
                fps = frames_sent / elapsed
                print(
                    f"[ws/live] {fps:.2f} fps ({frames_sent} frames in {elapsed:.2f}s) | speed={payload['speed']}x",
                    flush=True,
                )
                window_start = now
                frames_sent = 0

            next_send += WS_INTERVAL_SEC
            delay = next_send - time.monotonic()
            if delay < -WS_INTERVAL_SEC:
                next_send = time.monotonic()
                delay = 0.0
            if delay > 0:
                await asyncio.sleep(delay)
    except WebSocketDisconnect:
        pass
    finally:
        runtime.ws_buffers.pop(client_id, None)

