"""AquaTwin 30-day SQLite database seeder (A4).

Creates data/water.db with the CONTRACT.md schema using stdlib sqlite3 (with
optional Postgres support when DATABASE_URL is set), simulates 30 clean days
at 5-minute ticks (8,640 ticks x 27 sensors = 233,280 rows), and batch-inserts
rows via executemany in >= 5,000-row batches.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from backend.simulator import DEFAULT_NETWORK_PATH, TICK_MINUTES, WaterNetworkSimulator
except ImportError:  # Allow running directly as `python seed.py` inside backend/
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from simulator import DEFAULT_NETWORK_PATH, TICK_MINUTES, WaterNetworkSimulator

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT_DIR / "data" / "water.db"
SEED_START_TIME = datetime(2026, 11, 18, 0, 0, 0, tzinfo=timezone.utc)
DAYS = 30
TICKS_PER_DAY = 24 * 60 // TICK_MINUTES  # 288
TOTAL_TICKS = DAYS * TICKS_PER_DAY  # 8,640
BATCH_SIZE = 5400  # 200 ticks x 27 sensors (>= 5,000)

SQLITE_SCHEMA = """
DROP TABLE IF EXISTS readings;
DROP TABLE IF EXISTS alerts;
DROP TABLE IF EXISTS actions;
DROP TABLE IF EXISTS faults;
DROP TABLE IF EXISTS benchmark_runs;
DROP TABLE IF EXISTS sensors;
DROP TABLE IF EXISTS pipes;
DROP TABLE IF EXISTS nodes;

CREATE TABLE nodes (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    zone TEXT,
    building_type TEXT,
    occupancy INTEGER,
    tank_capacity_l REAL,
    pos_x REAL NOT NULL,
    pos_y REAL NOT NULL,
    pos_z REAL NOT NULL
);

CREATE TABLE pipes (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    from_node TEXT NOT NULL,
    to_node TEXT NOT NULL,
    zone TEXT,
    level TEXT NOT NULL,
    diameter_mm INTEGER NOT NULL,
    length_m REAL NOT NULL,
    k REAL NOT NULL,
    valve_id TEXT,
    upstream_sensor TEXT,
    downstream_sensor TEXT
);

CREATE TABLE sensors (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    node_id TEXT NOT NULL,
    unit TEXT NOT NULL,
    hardware TEXT NOT NULL,
    min_range REAL NOT NULL,
    max_range REAL NOT NULL,
    building_id TEXT
);

CREATE TABLE readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    sensor_id TEXT NOT NULL,
    value REAL,
    pressure REAL,
    valve TEXT
);

CREATE TABLE alerts (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    severity TEXT NOT NULL,
    location TEXT NOT NULL,
    start TEXT NOT NULL,
    duration INTEGER NOT NULL,
    litres_lost REAL NOT NULL,
    rupees_lost REAL NOT NULL,
    explanation TEXT NOT NULL,
    trigger_readings TEXT NOT NULL,
    action_taken TEXT,
    status TEXT NOT NULL
);

CREATE TABLE actions (
    id TEXT PRIMARY KEY,
    alert_id TEXT,
    ts TEXT NOT NULL,
    action_type TEXT NOT NULL,
    target TEXT NOT NULL,
    new_state TEXT NOT NULL,
    reason TEXT NOT NULL,
    litres_saved REAL NOT NULL
);

CREATE TABLE faults (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    target TEXT NOT NULL,
    magnitude TEXT,
    start_tick INTEGER NOT NULL,
    end_tick INTEGER NOT NULL,
    start_ts TEXT NOT NULL,
    end_ts TEXT NOT NULL,
    source TEXT NOT NULL
);

CREATE TABLE benchmark_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    scenarios INTEGER NOT NULL,
    window_days INTEGER NOT NULL,
    precision REAL NOT NULL,
    recall REAL NOT NULL,
    f1 REAL NOT NULL,
    mean_ttd_minutes REAL NOT NULL,
    details_json TEXT NOT NULL
);
"""

SQLITE_INDEXES = """
CREATE INDEX idx_readings_sensor_ts ON readings(sensor_id, ts);
CREATE INDEX idx_readings_ts ON readings(ts);
"""


def _extract_metadata(network: dict[str, Any]) -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]], list[tuple[Any, ...]]]:
    node_rows = [
        (
            n["id"],
            n["name"],
            n["kind"],
            n.get("zone"),
            n.get("building_type"),
            n.get("occupancy"),
            n.get("tank_capacity_l"),
            float(n["position"]["x"]),
            float(n["position"]["y"]),
            float(n["position"]["z"]),
        )
        for n in network["nodes"]
    ]
    pipe_rows = [
        (
            p["id"],
            p["name"],
            p["from"],
            p["to"],
            p.get("zone"),
            p["level"],
            int(p["diameter_mm"]),
            float(p["length_m"]),
            float(p["k"]),
            p.get("valve_id"),
            p.get("upstream_sensor"),
            p.get("downstream_sensor"),
        )
        for p in network["pipes"]
    ]
    sensor_rows = [
        (
            s["id"],
            s["type"],
            s["node_id"],
            s["unit"],
            s["hardware"],
            float(s["min_range"]),
            float(s["max_range"]),
            s.get("building_id"),
        )
        for s in network["sensors"]
    ]
    return node_rows, pipe_rows, sensor_rows


def _seed_sqlite(db_path: Path, sim: WaterNetworkSimulator, days: int) -> int:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    ticks = days * TICKS_PER_DAY
    node_rows, pipe_rows, sensor_rows = _extract_metadata(sim.network)

    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(SQLITE_SCHEMA)

        with conn:
            conn.executemany(
                "INSERT INTO nodes (id, name, kind, zone, building_type, occupancy, tank_capacity_l, pos_x, pos_y, pos_z) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                node_rows,
            )
            conn.executemany(
                "INSERT INTO pipes (id, name, from_node, to_node, zone, level, diameter_mm, length_m, k, valve_id, upstream_sensor, downstream_sensor) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                pipe_rows,
            )
            conn.executemany(
                "INSERT INTO sensors (id, type, node_id, unit, hardware, min_range, max_range, building_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                sensor_rows,
            )

            batch: list[tuple[Any, ...]] = []
            total_rows = 0
            for _ in range(ticks):
                frame = sim.tick()
                ts = frame["sim_time"]
                for sid, payload in frame["sensors"].items():
                    batch.append(
                        (
                            ts,
                            sid,
                            payload["value"],
                            payload["pressure_bar"],
                            payload["valve"],
                        )
                    )
                if len(batch) >= BATCH_SIZE:
                    conn.executemany(
                        "INSERT INTO readings (ts, sensor_id, value, pressure, valve) VALUES (?, ?, ?, ?, ?)",
                        batch,
                    )
                    total_rows += len(batch)
                    batch.clear()

            if batch:
                conn.executemany(
                    "INSERT INTO readings (ts, sensor_id, value, pressure, valve) VALUES (?, ?, ?, ?, ?)",
                    batch,
                )
                total_rows += len(batch)

        conn.executescript(SQLITE_INDEXES)
        conn.commit()
    finally:
        conn.close()

    return total_rows


def _seed_postgres(database_url: str, sim: WaterNetworkSimulator, days: int) -> int:
    try:
        import psycopg  # type: ignore[import-not-found]
        connect_fn = psycopg.connect
    except ImportError:
        try:
            import psycopg2  # type: ignore[import-not-found]
            connect_fn = psycopg2.connect
        except ImportError as exc:
            raise RuntimeError(
                "DATABASE_URL is set to Postgres, but neither psycopg nor psycopg2 is installed."
            ) from exc

    ticks = days * TICKS_PER_DAY
    node_rows, pipe_rows, sensor_rows = _extract_metadata(sim.network)
    pg_schema = SQLITE_SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")

    conn = connect_fn(database_url)
    try:
        with conn.cursor() as cur:
            for stmt in pg_schema.strip().split(";"):
                s = stmt.strip()
                if s:
                    cur.execute(s)
            cur.executemany(
                "INSERT INTO nodes (id, name, kind, zone, building_type, occupancy, tank_capacity_l, pos_x, pos_y, pos_z) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                node_rows,
            )
            cur.executemany(
                "INSERT INTO pipes (id, name, from_node, to_node, zone, level, diameter_mm, length_m, k, valve_id, upstream_sensor, downstream_sensor) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                pipe_rows,
            )
            cur.executemany(
                "INSERT INTO sensors (id, type, node_id, unit, hardware, min_range, max_range, building_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                sensor_rows,
            )

            batch: list[tuple[Any, ...]] = []
            total_rows = 0
            for _ in range(ticks):
                frame = sim.tick()
                ts = frame["sim_time"]
                for sid, payload in frame["sensors"].items():
                    batch.append(
                        (
                            ts,
                            sid,
                            payload["value"],
                            payload["pressure_bar"],
                            payload["valve"],
                        )
                    )
                if len(batch) >= BATCH_SIZE:
                    cur.executemany(
                        "INSERT INTO readings (ts, sensor_id, value, pressure, valve) VALUES (%s, %s, %s, %s, %s)",
                        batch,
                    )
                    total_rows += len(batch)
                    batch.clear()

            if batch:
                cur.executemany(
                    "INSERT INTO readings (ts, sensor_id, value, pressure, valve) VALUES (%s, %s, %s, %s, %s)",
                    batch,
                )
                total_rows += len(batch)

            cur.execute("CREATE INDEX idx_readings_sensor_ts ON readings(sensor_id, ts)")
            cur.execute("CREATE INDEX idx_readings_ts ON readings(ts)")
        conn.commit()
    finally:
        conn.close()

    return total_rows


def seed_database(
    db_path: Path = DEFAULT_DB_PATH,
    seed: int = 42,
    days: int = DAYS,
    database_url: str | None = None,
) -> tuple[int, float]:
    """Simulate `days` of clean history and seed SQLite (or Postgres if DATABASE_URL set)."""
    t0 = time.perf_counter()
    sim = WaterNetworkSimulator(
        network_path=DEFAULT_NETWORK_PATH,
        seed=seed,
        start_time=SEED_START_TIME,
    )

    url = database_url if database_url is not None else os.environ.get("DATABASE_URL")
    if url and url.startswith(("postgres://", "postgresql://")):
        total_rows = _seed_postgres(url, sim, days=days)
    else:
        total_rows = _seed_sqlite(db_path, sim, days=days)

    elapsed = time.perf_counter() - t0
    return total_rows, elapsed


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed AquaTwin database with 30 days of history")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="SQLite DB path")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed")
    parser.add_argument("--days", type=int, default=DAYS, help="Number of days to backfill")
    args = parser.parse_args()

    rows, elapsed = seed_database(db_path=args.db, seed=args.seed, days=args.days)
    print(f"Seeded {rows:,} reading rows into {args.db} in {elapsed:.2f}s (seed={args.seed})")


if __name__ == "__main__":
    main()
