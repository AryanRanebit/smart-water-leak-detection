"""AquaTwin leak, burst, overflow, dry-run, waste, and sensor-fault detectors (B1 + B2).

Implements rules D1a, D1b, D2, D3, D4, D5, D6, and D7 from PRD §8.2 returning
alerts in the CONTRACT.md 12-field shape. Baselines use the median of the same
5-minute time slot over the last 4 days of the same type (weekday vs weekend),
excluding periods that have an active alert.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from backend.simulator import DEFAULT_NETWORK_PATH, TICK_MINUTES
except ImportError:  # Allow direct execution inside backend/
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from simulator import DEFAULT_NETWORK_PATH, TICK_MINUTES

DEFAULT_TARIFF_INR_PER_KL = 25.0
RUPEES_PER_LITRE = DEFAULT_TARIFF_INR_PER_KL / 1000.0
BASELINE_DAYS = 4
WINDOW_6H_TICKS = 72  # 6 hours / 5 min
BURST_PRESSURE_DROP_BAR = 0.70  # Tuned above max normal float-valve reopen drop (0.57 bar)
FLATLINE_TICKS = 12
DROPOUT_TICKS = 3
TAP_OPEN_TICKS = 24


@dataclass
class Alert:
    """Alert object matching the 12-field CONTRACT.md schema."""

    id: str
    type: str
    severity: str
    location: str
    start: str
    duration: int
    litres_lost: float
    rupees_lost: float
    explanation: str
    trigger_readings: list[dict[str, Any]]
    action_taken: str | None
    status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _parse_ts(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)


def _slot_key(dt: datetime) -> tuple[int, int]:
    """Return (day_type, slot_idx) where day_type is 0=weekday, 1=weekend."""
    day_type = 1 if dt.weekday() >= 5 else 0
    slot_idx = dt.hour * 12 + dt.minute // TICK_MINUTES
    return day_type, slot_idx


class WaterDetectorEngine:
    """Stateful streaming detector engine evaluating one tick frame at a time."""

    def __init__(
        self,
        network_path: Path | str | None = None,
        tariff_inr_per_kl: float = DEFAULT_TARIFF_INR_PER_KL,
    ) -> None:
        path = Path(network_path) if network_path is not None else DEFAULT_NETWORK_PATH
        with path.open("r", encoding="utf-8") as fh:
            self.network: dict[str, Any] = json.load(fh)

        self.rupees_per_litre = tariff_inr_per_kl / 1000.0
        self.buildings: list[dict[str, Any]] = self.network["buildings"]
        self.buildings_by_id: dict[str, dict[str, Any]] = {
            b["id"]: b for b in self.buildings
        }
        self.sensors_meta: dict[str, dict[str, Any]] = {
            s["id"]: s for s in self.network["sensors"]
        }

        # Clean baseline buckets: (sensor_id, day_type, slot_idx) -> deque(maxlen=4)
        self._slot_history: dict[tuple[str, int, int], deque[float]] = {}
        # Clean night floor buckets (02:00-04:00): (sensor_id, day_type) -> deque(maxlen=96)
        self._night_history: dict[tuple[str, int], deque[float]] = {}

        # Rolling windows for D1b (6h) and D7 flatline (12 ticks).
        self._b_inflow_hist: dict[str, deque[float]] = {
            b["id"]: deque(maxlen=WINDOW_6H_TICKS + 1) for b in self.buildings
        }
        self._b_outflow_hist: dict[str, deque[float]] = {
            b["id"]: deque(maxlen=WINDOW_6H_TICKS + 1) for b in self.buildings
        }
        self._b_level_hist: dict[str, deque[float]] = {
            b["id"]: deque(maxlen=WINDOW_6H_TICKS + 1) for b in self.buildings
        }
        self._b_clean_hist: dict[str, deque[bool]] = {
            b["id"]: deque(maxlen=WINDOW_6H_TICKS + 1) for b in self.buildings
        }
        self._recent_sensor_vals: dict[str, deque[float | None]] = {
            sid: deque(maxlen=FLATLINE_TICKS) for sid in self.sensors_meta
        }

        # Previous tick values for single-tick deltas & streak counters.
        self._prev_pressure: dict[str, float] = {}
        self._prev_readings: dict[str, dict[str, Any]] = {}
        self._streaks: dict[str, int] = {}
        self._streak_buffers: dict[str, list[dict[str, Any]]] = {}

        # Active & historical alerts keyed by (rule_key, location) for deduplication.
        self._alert_seq = 0
        self.alerts: list[Alert] = []
        self._active_by_key: dict[tuple[str, str], Alert] = {}
        self._tick_counter = 0

    def get_baseline(self, sensor_id: str, dt: datetime) -> float | None:
        """Median of same time slot over last 4 clean days of the same day type."""
        bucket = self._slot_history.get((sensor_id, *_slot_key(dt)))
        if not bucket:
            return None
        return float(statistics.median(bucket))

    def get_night_floor(self, sensor_id: str, dt: datetime) -> float | None:
        """Learned clean night floor for 02:00-04:00 on the same day type."""
        day_type = 1 if dt.weekday() >= 5 else 0
        bucket = self._night_history.get((sensor_id, day_type))
        if not bucket:
            return None
        return float(statistics.median(bucket))

    def get_alert_by_id(self, alert_id: str) -> Alert | None:
        for alert in self.alerts:
            if alert.id == alert_id:
                return alert
        return None

    def mark_mitigated(self, alert_id: str, action_desc: str) -> None:
        alert = self.get_alert_by_id(alert_id)
        if alert is not None:
            alert.action_taken = action_desc
            alert.status = "mitigated"

    def _emit_or_update_alert(
        self,
        rule_key: str,
        alert_type: str,
        severity: str,
        location: str,
        start_ts: str,
        loss_lpm: float,
        explanation: str,
        trigger_readings: list[dict[str, Any]],
        new_alerts_out: list[dict[str, Any]],
    ) -> None:
        key = (rule_key, location)
        added_litres = max(0.0, loss_lpm) * TICK_MINUTES
        added_rupees = added_litres * self.rupees_per_litre

        existing = self._active_by_key.get(key)
        if existing is not None:
            existing.duration += TICK_MINUTES
            existing.litres_lost = round(existing.litres_lost + added_litres, 1)
            existing.rupees_lost = round(existing.rupees_lost + added_rupees, 2)
            return

        self._alert_seq += 1
        alert = Alert(
            id=f"ALT-{self._alert_seq:04d}",
            type=alert_type,
            severity=severity,
            location=location,
            start=start_ts,
            duration=TICK_MINUTES,
            litres_lost=round(added_litres, 1),
            rupees_lost=round(added_rupees, 2),
            explanation=explanation,
            trigger_readings=trigger_readings,
            action_taken=None,
            status="open",
        )
        self.alerts.append(alert)
        self._active_by_key[key] = alert
        new_alerts_out.append(alert.to_dict())

    def _clear_active_alert(self, rule_key: str, location: str) -> None:
        key = (rule_key, location)
        existing = self._active_by_key.pop(key, None)
        if existing is not None and existing.status == "open":
            existing.status = "resolved"

    def _update_streak(
        self,
        streak_key: str,
        condition: bool,
        snapshot: dict[str, Any],
        required: int,
    ) -> tuple[bool, list[dict[str, Any]]]:
        if condition:
            count = self._streaks.get(streak_key, 0) + 1
            buf = self._streak_buffers.setdefault(streak_key, [])
            buf.append(snapshot)
            if len(buf) > required:
                buf.pop(0)
            self._streaks[streak_key] = count
            return count >= required, list(buf)
        self._streaks[streak_key] = 0
        self._streak_buffers[streak_key] = []
        return False, []

    def _nearby_sensors_changed(self, sid: str) -> bool:
        """Check whether peer sensors in the same building/zone varied over the last 12 ticks."""
        meta = self.sensors_meta[sid]
        bid = meta.get("building_id")
        peers: list[str]
        if bid is not None:
            bld = self.buildings_by_id[bid]
            peers = [s for s in bld["sensors"].values() if s != sid]
            peers.append("Z1" if bld["zone"] == "A" else "Z2")
        else:
            peers = [s for s in ("M0", "Z1", "Z2", "B1", "B4") if s != sid]

        for pid in peers:
            hist = self._recent_sensor_vals.get(pid)
            if not hist or len(hist) < 2:
                continue
            non_null = [v for v in hist if v is not None]
            if len(set(non_null)) >= 3 and (max(non_null) - min(non_null)) > 0.5:
                return True
        return False

    def _detect_sensor_faults(
        self,
        sensors: dict[str, dict[str, Any]],
        ts: str,
        new_alerts: list[dict[str, Any]],
    ) -> set[str]:
        """D7: Detect dropout (3 ticks), out-of-range, or flatline (12 ticks). Info only."""
        faulted: set[str] = set()
        for sid, payload in sensors.items():
            meta = self.sensors_meta[sid]
            v = payload.get("value")
            self._recent_sensor_vals[sid].append(v)

            # 1. No data for 3 consecutive ticks
            is_missing = v is None
            drop_fired, drop_trig = self._update_streak(
                f"d7_drop:{sid}",
                is_missing,
                {"ts": ts, "sensor_id": sid, "value": v, "pressure_bar": payload.get("pressure_bar"), "baseline": None},
                DROPOUT_TICKS,
            )
            if drop_fired:
                faulted.add(sid)
                self._emit_or_update_alert(
                    "D7",
                    "sensor_fault",
                    "info",
                    sid,
                    drop_trig[0]["ts"],
                    0.0,
                    f"Sensor fault on {sid}: no data received for {DROPOUT_TICKS} ticks.",
                    drop_trig,
                    new_alerts,
                )
                continue

            if v is None:
                # Pending dropout streak (< 3 ticks) — still exclude from water rules
                faulted.add(sid)
                continue

            # 2. Out of physical sensor range (0.0 is valid closed-valve reading)
            max_rng = float(meta["max_range"])
            if v < 0.0 or v > max_rng:
                faulted.add(sid)
                snap = {"ts": ts, "sensor_id": sid, "value": v, "pressure_bar": payload.get("pressure_bar"), "baseline": max_rng}
                self._emit_or_update_alert(
                    "D7",
                    "sensor_fault",
                    "info",
                    sid,
                    ts,
                    0.0,
                    f"Sensor fault on {sid}: reading {v} {meta['unit']} is outside hardware range [0, {max_rng}].",
                    [snap],
                    new_alerts,
                )
                continue

            # 3. Flatline: identical reading for 12 ticks while nearby sensors change
            #    (ignore < 1.0 L/min night trickle where 2-decimal rounding repeats naturally)
            hist = self._recent_sensor_vals[sid]
            is_flatline = False
            if len(hist) == FLATLINE_TICKS and all(x is not None for x in hist):
                vals = [float(x) for x in hist if x is not None]
                all_identical = len(set(vals)) == 1
                min_active = 1.0 if meta["type"] == "flow" else 0.01
                if all_identical and vals[0] >= min_active and self._nearby_sensors_changed(sid):
                    # For tank level, only flag if inlet/outlet had meaningful movement
                    if meta["type"] == "level" and meta.get("building_id"):
                        bld = self.buildings_by_id[meta["building_id"]]
                        inlet_hist = self._recent_sensor_vals[bld["sensors"]["inlet_flow"]]
                        outlet_hist = self._recent_sensor_vals[bld["sensors"]["outlet_flow"]]
                        moved = any((x or 0.0) > 5.0 for x in inlet_hist) or any((x or 0.0) > 5.0 for x in outlet_hist)
                        is_flatline = moved
                    else:
                        is_flatline = True

            if is_flatline:
                faulted.add(sid)
                snap = {"ts": ts, "sensor_id": sid, "value": v, "pressure_bar": payload.get("pressure_bar"), "baseline": None}
                self._emit_or_update_alert(
                    "D7",
                    "sensor_fault",
                    "info",
                    sid,
                    ts,
                    0.0,
                    f"Sensor fault on {sid}: flatlined at {v} {meta['unit']} for {FLATLINE_TICKS} ticks while nearby meters changed.",
                    [snap],
                    new_alerts,
                )
            else:
                self._clear_active_alert("D7", sid)

        return faulted

    def process_tick(self, frame_or_sensors: dict[str, Any]) -> list[dict[str, Any]]:
        """Evaluate one tick of sensor readings and return newly fired alert dicts."""
        sensors = frame_or_sensors["sensors"] if "sensors" in frame_or_sensors else frame_or_sensors
        ts = frame_or_sensors.get("sim_time") or next(iter(sensors.values()))["ts"]
        pump_state = frame_or_sensors.get("pump", "ON")
        dt = _parse_ts(ts)
        day_type, slot_idx = _slot_key(dt)
        self._tick_counter += 1

        new_alerts: list[dict[str, Any]] = []

        # Run D7 first: a faulted sensor must never trigger a water alert.
        faulted_sensors = self._detect_sensor_faults(sensors, ts, new_alerts)
        alerted_sensors: set[str] = set(faulted_sensors)

        def val(sid: str) -> float | None:
            if sid in faulted_sensors or sid not in sensors:
                return None
            return sensors[sid]["value"]

        # --- D1a: Water balance at trunk and zone levels (3 consecutive ticks) ---
        m0 = val("M0")
        z1 = val("Z1")
        z2 = val("Z2")
        b_vals = {f"B{i}": val(f"B{i}") for i in range(1, 7)}

        trunk_active = False
        if m0 is not None and z1 is not None and z2 is not None:
            imb_trunk = m0 - (z1 + z2)
            thresh_trunk = max(0.03 * m0, 5.0)
            snap = {"ts": ts, "sensor_id": "M0", "value": m0, "pressure_bar": sensors["M0"].get("pressure_bar"), "baseline": round(z1 + z2, 2)}
            fired, trig = self._update_streak("d1a:T1", imb_trunk > thresh_trunk, snap, 3)
            if fired:
                trunk_active = True
                alerted_sensors.update({"M0", "Z1", "Z2"})
                self._emit_or_update_alert(
                    "D1a",
                    "leak",
                    "high",
                    "T1",
                    trig[0]["ts"],
                    imb_trunk,
                    f"Trunk pipe T1 imbalance of {imb_trunk:.1f} L/min (M0={m0:.1f} vs Z1+Z2={z1 + z2:.1f} L/min).",
                    trig,
                    new_alerts,
                )
            elif imb_trunk <= thresh_trunk:
                self._clear_active_alert("D1a", "T1")

        zone_alerts_active: dict[str, bool] = {"A": False, "B": False}
        if not trunk_active:
            zone_specs = (
                ("A", "ZA", "Z1", ("B1", "B2", "B3")),
                ("B", "ZB", "Z2", ("B4", "B5", "B6")),
            )
            for zone_id, pipe_id, z_sid, b_sids in zone_specs:
                z_flow = val(z_sid)
                b_list = [b_vals[s] for s in b_sids]
                if z_flow is None or any(x is None for x in b_list):
                    continue
                b_sum = sum(x for x in b_list if x is not None)
                imb_z = z_flow - b_sum
                thresh_z = max(0.03 * z_flow, 5.0)
                snap = {
                    "ts": ts,
                    "sensor_id": z_sid,
                    "value": z_flow,
                    "pressure_bar": sensors[z_sid].get("pressure_bar"),
                    "baseline": round(b_sum, 2),
                }
                fired, trig = self._update_streak(f"d1a:{pipe_id}", imb_z > thresh_z, snap, 3)
                if fired:
                    zone_alerts_active[zone_id] = True
                    alerted_sensors.add(z_sid)
                    self._emit_or_update_alert(
                        "D1a",
                        "leak",
                        "high",
                        pipe_id,
                        trig[0]["ts"],
                        imb_z,
                        f"Zone {zone_id} pipe {pipe_id} imbalance of {imb_z:.1f} L/min ({z_sid}={z_flow:.1f} vs buildings={b_sum:.1f} L/min).",
                        trig,
                        new_alerts,
                    )
                elif imb_z <= thresh_z:
                    self._clear_active_alert("D1a", pipe_id)

        # --- Building-level rules: D2, D4, D5, D3, D6, D1b ---
        for bld in self.buildings:
            bid = bld["id"]
            zone_id = bld["zone"]
            suppressed_by_upstream = trunk_active or zone_alerts_active[zone_id]

            inlet_sid = bld["sensors"]["inlet_flow"]
            outlet_sid = bld["sensors"]["outlet_flow"]
            level_sid = bld["sensors"]["level"]
            press_sid = bld["sensors"]["pressure"]

            b_flow = val(inlet_sid)
            c_flow = val(outlet_sid)
            l_pct = val(level_sid)
            p_bar = val(press_sid)

            if b_flow is not None and c_flow is not None and l_pct is not None:
                self._b_inflow_hist[bid].append(b_flow)
                self._b_outflow_hist[bid].append(c_flow)
                self._b_level_hist[bid].append(l_pct)
                self._b_clean_hist[bid].append(True)
            else:
                self._b_clean_hist[bid].append(False)

            # D2: Burst (flow > 2x baseline AND pressure drop > BURST_PRESSURE_DROP_BAR within 1 tick)
            b_base = self.get_baseline(inlet_sid, dt)
            prev_p = self._prev_pressure.get(press_sid)
            if (
                not suppressed_by_upstream
                and b_flow is not None
                and p_bar is not None
                and prev_p is not None
                and b_base is not None
            ):
                p_drop = prev_p - p_bar
                is_burst = b_flow > 2.0 * max(b_base, 1.0) and p_drop > BURST_PRESSURE_DROP_BAR
                if is_burst:
                    alerted_sensors.update({inlet_sid, press_sid})
                    prev_snap = self._prev_readings.get(inlet_sid)
                    curr_snap = {
                        "ts": ts,
                        "sensor_id": inlet_sid,
                        "value": b_flow,
                        "pressure_bar": p_bar,
                        "baseline": round(b_base, 2),
                    }
                    trig = [prev_snap, curr_snap] if prev_snap else [curr_snap]
                    self._emit_or_update_alert(
                        "D2",
                        "burst",
                        "critical",
                        bld["inlet_pipe"],
                        ts,
                        max(0.0, b_flow - b_base),
                        f"Burst on {bld['name']} inlet ({bld['inlet_pipe']}): flow {b_flow:.1f} L/min (>2x baseline {b_base:.1f}) and pressure dropped {p_drop:.2f} bar.",
                        trig,
                        new_alerts,
                    )
                else:
                    self._clear_active_alert("D2", bld["inlet_pipe"])

            # D4: Tank overflow (level >= 98% AND inlet flow > 0 for 2 ticks)
            if l_pct is not None and b_flow is not None:
                is_ovf = l_pct >= 98.0 and b_flow > 0.0
                snap = {"ts": ts, "sensor_id": level_sid, "value": l_pct, "pressure_bar": None, "baseline": 95.0}
                fired, trig = self._update_streak(f"d4:{bid}", is_ovf, snap, 2)
                if fired:
                    alerted_sensors.update({level_sid, inlet_sid})
                    self._emit_or_update_alert(
                        "D4",
                        "overflow",
                        "high",
                        bid,
                        trig[0]["ts"],
                        b_flow,
                        f"Tank overflow at {bld['name']} ({bid}): level at {l_pct:.1f}% while inlet flow is {b_flow:.1f} L/min.",
                        trig,
                        new_alerts,
                    )
                elif not is_ovf:
                    self._clear_active_alert("D4", bid)

            # D5: Dry run (level <= 10% while pump is running)
            if l_pct is not None and pump_state == "ON" and l_pct <= 10.0:
                alerted_sensors.add(level_sid)
                snap = {"ts": ts, "sensor_id": level_sid, "value": l_pct, "pressure_bar": p_bar, "baseline": 80.0}
                self._emit_or_update_alert(
                    "D5",
                    "dry_run",
                    "high",
                    bid,
                    ts,
                    0.0,
                    f"Dry run risk at {bld['name']} ({bid}): tank level fell to {l_pct:.1f}% while pump P1 is ON.",
                    [snap],
                    new_alerts,
                )
            elif l_pct is not None and (l_pct > 10.0 or pump_state != "ON"):
                self._clear_active_alert("D5", bid)

            # D3: Night flow (02:00-04:00, consumption > learned night floor + max(25%, 5 L/min) for 6 ticks)
            in_night_window = 2 <= dt.hour < 4
            night_floor = self.get_night_floor(outlet_sid, dt)
            if in_night_window and c_flow is not None and night_floor is not None:
                night_thresh = night_floor + max(0.25 * night_floor, 5.0)
                is_night_leak = c_flow > night_thresh
                snap = {
                    "ts": ts,
                    "sensor_id": outlet_sid,
                    "value": c_flow,
                    "pressure_bar": sensors[outlet_sid].get("pressure_bar"),
                    "baseline": round(night_floor, 2),
                }
                fired, trig = self._update_streak(f"d3:{bid}", is_night_leak, snap, 6)
                if fired:
                    alerted_sensors.add(outlet_sid)
                    self._emit_or_update_alert(
                        "D3",
                        "leak",
                        "medium",
                        bid,
                        trig[0]["ts"],
                        c_flow - night_floor,
                        f"Night leak in {bld['name']} ({bid}): flow {c_flow:.1f} L/min exceeds night floor {night_floor:.1f} L/min.",
                        trig,
                        new_alerts,
                    )
                elif not is_night_leak:
                    self._clear_active_alert("D3", bid)
            else:
                self._streaks[f"d3:{bid}"] = 0
                self._streak_buffers[f"d3:{bid}"] = []

            # D6: Tap left open / waste (daytime 06:00-22:00 flow > 1.5x baseline for 24 ticks with normal pressure)
            in_daytime = 6 <= dt.hour < 22
            c_base = self.get_baseline(outlet_sid, dt)
            normal_pressure = p_bar is None or p_bar >= 1.8
            if in_daytime and c_flow is not None and c_base is not None and normal_pressure:
                is_waste = c_flow > 1.5 * max(c_base, 2.0)
                snap = {
                    "ts": ts,
                    "sensor_id": outlet_sid,
                    "value": c_flow,
                    "pressure_bar": p_bar,
                    "baseline": round(c_base, 2),
                }
                fired, trig = self._update_streak(f"d6:{bid}", is_waste, snap, TAP_OPEN_TICKS)
                if fired:
                    alerted_sensors.add(outlet_sid)
                    self._emit_or_update_alert(
                        "D6",
                        "tap_left_open",
                        "low",
                        bid,
                        trig[0]["ts"],
                        c_flow - c_base,
                        f"Possible tap left open in {bld['name']} ({bid}): daytime flow {c_flow:.1f} L/min > 1.5x baseline ({c_base:.1f} L/min) for 2 hours.",
                        trig,
                        new_alerts,
                    )
                elif not is_waste:
                    self._clear_active_alert("D6", bid)
            elif not in_daytime:
                self._streaks[f"d6:{bid}"] = 0
                self._streak_buffers[f"d6:{bid}"] = []

            # D1b: Building balance slow loss (6h rolling window, evaluated hourly — never per tick)
            window_clean = (
                len(self._b_clean_hist[bid]) == WINDOW_6H_TICKS + 1
                and all(self._b_clean_hist[bid])
                and inlet_sid not in faulted_sensors
                and outlet_sid not in faulted_sensors
                and level_sid not in faulted_sensors
            )
            if (
                not suppressed_by_upstream
                and window_clean
                and len(self._b_inflow_hist[bid]) == WINDOW_6H_TICKS + 1
                and self._tick_counter % 12 == 0
            ):
                inflow_vals = list(self._b_inflow_hist[bid])[1:]
                outflow_vals = list(self._b_outflow_hist[bid])[1:]
                lvl_vals = list(self._b_level_hist[bid])
                inflow_6h = sum(inflow_vals) * TICK_MINUTES
                outflow_6h = sum(outflow_vals) * TICK_MINUTES
                cap_l = float(bld["tank_capacity_l"])
                delta_tank_6h = (lvl_vals[-1] - lvl_vals[0]) / 100.0 * cap_l
                loss_6h = inflow_6h - outflow_6h - delta_tank_6h
                thresh_6h = max(0.05 * inflow_6h, 200.0)
                if loss_6h > thresh_6h:
                    alerted_sensors.update({inlet_sid, outlet_sid, level_sid})
                    loss_lpm = loss_6h / (WINDOW_6H_TICKS * TICK_MINUTES)
                    trig = [
                        {
                            "ts": ts,
                            "sensor_id": inlet_sid,
                            "value": round(inflow_6h, 1),
                            "pressure_bar": p_bar,
                            "baseline": round(outflow_6h + delta_tank_6h, 1),
                        }
                    ]
                    self._emit_or_update_alert(
                        "D1b",
                        "leak",
                        "medium",
                        bid,
                        ts,
                        loss_lpm,
                        f"6-hour building balance loss at {bld['name']} ({bid}): {loss_6h:.0f} L unaccounted between inlet and tank/outlet.",
                        trig,
                        new_alerts,
                    )
                else:
                    self._clear_active_alert("D1b", bid)

        # --- Update clean baselines (excluding any sensor currently in an active alert) ---
        for sid, payload in sensors.items():
            v = payload.get("value")
            if v is not None:
                if sid not in alerted_sensors:
                    key = (sid, day_type, slot_idx)
                    hist = self._slot_history.get(key)
                    if hist is None:
                        hist = deque(maxlen=BASELINE_DAYS)
                        self._slot_history[key] = hist
                    hist.append(float(v))

                    if 2 <= dt.hour < 4:
                        nkey = (sid, day_type)
                        nhist = self._night_history.get(nkey)
                        if nhist is None:
                            nhist = deque(maxlen=96)
                            self._night_history[nkey] = nhist
                        nhist.append(float(v))

                self._prev_readings[sid] = {
                    "ts": ts,
                    "sensor_id": sid,
                    "value": v,
                    "pressure_bar": payload.get("pressure_bar"),
                    "baseline": self.get_baseline(sid, dt),
                }
                if payload.get("type") == "pressure":
                    self._prev_pressure[sid] = float(v)

        return new_alerts
