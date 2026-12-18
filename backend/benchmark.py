"""AquaTwin 100-scenario in-memory accuracy benchmark (B5).

Generates 100 seeded 7-day in-memory scenarios (never touching SQLite or
Postgres), scores the rule-based WaterDetectorEngine vs a naive fixed-threshold
detector on type, location, and timing separately, and prints both tables side
by side.
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

try:
    from backend.detectors import WaterDetectorEngine
    from backend.simulator import TICK_MINUTES, WaterNetworkSimulator
except ImportError:  # Allow `python benchmark.py` inside backend/
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from detectors import WaterDetectorEngine
    from simulator import TICK_MINUTES, WaterNetworkSimulator

SCENARIOS = 100
WINDOW_DAYS = 7
TICKS_PER_DAY = 24 * 60 // TICK_MINUTES  # 288
WINDOW_TICKS = WINDOW_DAYS * TICKS_PER_DAY  # 2,016
FAULT_START_MIN_TICK = 4 * TICKS_PER_DAY  # Day 4 (after weekday + weekend warmup)

FAULT_TYPES = ("leak", "burst", "overflow", "tap_left_open", "sensor_fault")

PIPE_TO_BLD = {f"PIPE-{i}": f"BLD-{i}" for i in range(1, 7)}
BLD_TO_PIPE = {v: k for k, v in PIPE_TO_BLD.items()}


@dataclass
class ScenarioSpec:
    idx: int
    seed: int
    fault_type: str
    target: str
    magnitude: float | str
    start_tick: int
    duration: int


def _ts_to_tick(ts: str, start_dt: datetime) -> int:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)
    return int(round((dt - start_dt).total_seconds() / (TICK_MINUTES * 60)))


def _location_matches(pred_loc: str, gt_loc: str) -> bool:
    """Strict location check: exact match or canonical pipe<->building inlet pair."""
    if pred_loc == gt_loc:
        return True
    if PIPE_TO_BLD.get(gt_loc) == pred_loc:
        return True
    if BLD_TO_PIPE.get(gt_loc) == pred_loc:
        return True
    return False


def _build_scenarios(n: int, seed: int) -> list[ScenarioSpec]:
    rng = np.random.default_rng(seed)
    specs: list[ScenarioSpec] = []

    trunk_zone_pipes = ("T1", "ZA", "ZB")
    all_pipes = ("T1", "ZA", "ZB", "PIPE-1", "PIPE-2", "PIPE-3", "PIPE-4", "PIPE-5", "PIPE-6")
    inlet_pipes = ("PIPE-1", "PIPE-2", "PIPE-3", "PIPE-4", "PIPE-5", "PIPE-6")
    buildings = ("BLD-1", "BLD-2", "BLD-3", "BLD-4", "BLD-5", "BLD-6")
    # Active sensors for sensor_fault scenarios
    fault_sensors = (
        "B1", "B2", "B3", "B4", "B5", "B6",
        "C1", "C2", "C3", "PR1", "PR2", "PR3", "L1", "L2",
    )
    sensor_modes = ("flatline", "spike", "dropout")

    for i in range(n):
        ftype = FAULT_TYPES[i % len(FAULT_TYPES)]
        sc_seed = int(rng.integers(1000, 1_000_000))
        day_offset = int(rng.integers(4, 6))  # Day 4 or 5 (Tue/Wed weekdays)

        if ftype == "leak":
            # Mix trunk/zone leaks (D1a) and building inlet slow leaks (D1b)
            target = str(rng.choice(all_pipes))
            if target in trunk_zone_pipes:
                mag: float | str = float(np.round(rng.uniform(12.0, 28.0), 1))
                dur = int(rng.integers(8, 16))
                hour = int(rng.integers(7, 20))
            else:
                mag = float(np.round(rng.uniform(8.0, 14.0), 1))
                dur = 78  # > 6h for D1b building balance window
                hour = int(rng.integers(6, 15))
            start_tick = day_offset * TICKS_PER_DAY + hour * 12

        elif ftype == "burst":
            target = str(rng.choice(inlet_pipes))
            mag = float(np.round(rng.uniform(55.0, 75.0), 1))
            dur = int(rng.integers(4, 8))
            hour = int(rng.integers(7, 21))
            start_tick = day_offset * TICKS_PER_DAY + hour * 12

        elif ftype == "overflow":
            target = str(rng.choice(buildings))
            mag = float(np.round(rng.uniform(42.0, 45.0), 1))
            dur = int(rng.integers(16, 26))
            hour = int(rng.integers(7, 19))
            start_tick = day_offset * TICKS_PER_DAY + hour * 12

        elif ftype == "tap_left_open":
            target = str(rng.choice(buildings))
            mag = float(np.round(rng.uniform(16.0, 26.0), 1))
            dur = int(rng.integers(26, 36))  # >= 24 ticks (2 hours) for D6
            hour = int(rng.integers(7, 16))
            start_tick = day_offset * TICKS_PER_DAY + hour * 12

        else:  # sensor_fault
            target = str(rng.choice(fault_sensors))
            mag = str(rng.choice(sensor_modes))
            dur = int(rng.integers(14, 22))
            hour = int(rng.integers(8, 17))
            start_tick = day_offset * TICKS_PER_DAY + hour * 12

        specs.append(
            ScenarioSpec(
                idx=i,
                seed=sc_seed,
                fault_type=ftype,
                target=target,
                magnitude=mag,
                start_tick=start_tick,
                duration=dur,
            )
        )
    return specs


def _run_naive_detector(
    frames: list[dict[str, Any]],
    start_dt: datetime,
) -> list[dict[str, Any]]:
    """Naive fixed-threshold detector: flow > fixed threshold per sensor."""
    alerts: list[dict[str, Any]] = []
    active: set[str] = set()

    for frame in frames:
        sensors = frame["sensors"]
        tick_idx = _ts_to_tick(frame["sim_time"], start_dt)

        for i in range(1, 7):
            b_sid = f"B{i}"
            c_sid = f"C{i}"
            b_val = sensors[b_sid]["value"]
            c_val = sensors[c_sid]["value"]
            bld_id = f"BLD-{i}"
            pipe_id = f"PIPE-{i}"

            # Fixed threshold on building inlet flow (> 42.0 L/min)
            if b_val is not None and b_val > 42.0:
                if b_sid not in active:
                    active.add(b_sid)
                    # Naive detector guesses burst if >= 50 else leak
                    atype = "burst" if b_val >= 50.0 else "leak"
                    alerts.append({"type": atype, "location": pipe_id, "tick": tick_idx})
            else:
                active.discard(b_sid)

            # Fixed threshold on building outlet flow (> 38.0 L/min)
            if c_val is not None and c_val > 38.0:
                if c_sid not in active:
                    active.add(c_sid)
                    alerts.append({"type": "tap_left_open", "location": bld_id, "tick": tick_idx})
            else:
                active.discard(c_sid)

        for z_sid, pipe_id, thresh in (("Z1", "ZA", 125.0), ("Z2", "ZB", 120.0), ("M0", "T1", 195.0)):
            z_val = sensors[z_sid]["value"]
            if z_val is not None and z_val > thresh:
                if z_sid not in active:
                    active.add(z_sid)
                    alerts.append({"type": "leak", "location": pipe_id, "tick": tick_idx})
            else:
                active.discard(z_sid)

    return alerts


def _score_detector(
    spec: ScenarioSpec,
    emitted: list[tuple[str, str, int]],
    stats: dict[str, dict[str, Any]],
) -> None:
    """Score emitted (type, location, tick) tuples against ground truth."""
    st = stats[spec.fault_type]
    gt_start = spec.start_tick
    gt_end = spec.start_tick + spec.duration
    matched = False
    best_ttd: float | None = None

    for a_type, a_loc, a_tick in emitted:
        in_window = gt_start <= a_tick <= gt_end + 12
        is_match = (
            a_type == spec.fault_type
            and _location_matches(a_loc, spec.target)
            and in_window
        )
        if is_match and not matched:
            matched = True
            st["tp"] += 1
            best_ttd = max(0.0, (a_tick - gt_start) * float(TICK_MINUTES))
            st["ttd"].append(best_ttd)
        elif not is_match:
            # Attribute false positives to the emitted fault type when known, else scenario type
            fp_bucket = a_type if a_type in stats else spec.fault_type
            stats[fp_bucket]["fp"] += 1

    if not matched:
        st["fn"] += 1


def _compute_metrics(stats: dict[str, dict[str, Any]]) -> tuple[dict[str, dict[str, float]], dict[str, float]]:
    per_type: dict[str, dict[str, float]] = {}
    tot_tp = tot_fp = tot_fn = 0
    tot_ttd: list[float] = []

    for ftype in FAULT_TYPES:
        s = stats[ftype]
        tp, fp, fn = s["tp"], s["fp"], s["fn"]
        tot_tp += tp
        tot_fp += fp
        tot_fn += fn
        tot_ttd.extend(s["ttd"])

        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        ttd = float(np.mean(s["ttd"])) if s["ttd"] else 0.0
        per_type[ftype] = {
            "precision": round(prec, 3),
            "recall": round(rec, 3),
            "f1": round(f1, 3),
            "mean_ttd_min": round(ttd, 1),
        }

    o_prec = tot_tp / (tot_tp + tot_fp) if (tot_tp + tot_fp) > 0 else 0.0
    o_rec = tot_tp / (tot_tp + tot_fn) if (tot_tp + tot_fn) > 0 else 0.0
    o_f1 = (2 * o_prec * o_rec / (o_prec + o_rec)) if (o_prec + o_rec) > 0 else 0.0
    o_ttd = float(np.mean(tot_ttd)) if tot_ttd else 0.0
    overall = {
        "precision": round(o_prec, 3),
        "recall": round(o_rec, 3),
        "f1": round(o_f1, 3),
        "mean_ttd_min": round(o_ttd, 1),
    }
    return per_type, overall


def run_benchmark(scenarios: int = SCENARIOS, seed: int = 2026) -> dict[str, Any]:
    """Execute 100 in-memory 7-day scenarios without touching any database."""
    t0 = time.perf_counter()
    specs = _build_scenarios(scenarios, seed=seed)

    rule_stats = {ft: {"tp": 0, "fp": 0, "fn": 0, "ttd": []} for ft in FAULT_TYPES}
    naive_stats = {ft: {"tp": 0, "fp": 0, "fn": 0, "ttd": []} for ft in FAULT_TYPES}

    for spec in specs:
        sim = WaterNetworkSimulator(seed=spec.seed)
        det = WaterDetectorEngine()
        start_dt = sim.clock.sim_time
        frames: list[dict[str, Any]] = []
        rule_emitted: list[tuple[str, str, int]] = []

        for t in range(WINDOW_TICKS):
            if t == spec.start_tick:
                if spec.fault_type == "overflow":
                    cap = float(sim.buildings_by_id[spec.target]["tank_capacity_l"])
                    sim.tank_litres[spec.target] = 0.96 * cap
                sim.inject(spec.fault_type, spec.target, spec.magnitude, spec.duration)

            frame = sim.tick()
            frames.append(frame)
            new_alerts = det.process_tick(frame)
            for a in new_alerts:
                a_tick = _ts_to_tick(a["start"], start_dt)
                rule_emitted.append((a["type"], a["location"], a_tick))

        _score_detector(spec, rule_emitted, rule_stats)

        naive_raw = _run_naive_detector(frames, start_dt)
        naive_emitted = [(a["type"], a["location"], a["tick"]) for a in naive_raw]
        _score_detector(spec, naive_emitted, naive_stats)

    rule_by_type, rule_overall = _compute_metrics(rule_stats)
    naive_by_type, naive_overall = _compute_metrics(naive_stats)
    elapsed = time.perf_counter() - t0

    return {
        "scenarios": scenarios,
        "window_days": WINDOW_DAYS,
        "elapsed_sec": round(elapsed, 2),
        "rule": {"overall": rule_overall, "by_type": rule_by_type},
        "naive": {"overall": naive_overall, "by_type": naive_by_type},
    }


def _print_comparison(results: dict[str, Any]) -> None:
    print(
        f"\nAquaTwin In-Memory Benchmark: {results['scenarios']} scenarios x "
        f"{results['window_days']} days ({results['elapsed_sec']:.2f}s, no DB)"
    )
    header = (
        f"{'Fault Type':<15} | "
        f"{'Rule P':>6} {'Rule R':>6} {'Rule F1':>7} {'TTD(m)':>6} | "
        f"{'Naive P':>7} {'Naive R':>7} {'Naive F1':>8} {'TTD(m)':>6}"
    )
    print("-" * len(header))
    print(header)
    print("-" * len(header))
    for ft in FAULT_TYPES:
        r = results["rule"]["by_type"][ft]
        n = results["naive"]["by_type"][ft]
        print(
            f"{ft:<15} | "
            f"{r['precision']:6.3f} {r['recall']:6.3f} {r['f1']:7.3f} {r['mean_ttd_min']:6.1f} | "
            f"{n['precision']:7.3f} {n['recall']:7.3f} {n['f1']:8.3f} {n['mean_ttd_min']:6.1f}"
        )
    print("-" * len(header))
    ro = results["rule"]["overall"]
    no = results["naive"]["overall"]
    print(
        f"{'OVERALL':<15} | "
        f"{ro['precision']:6.3f} {ro['recall']:6.3f} {ro['f1']:7.3f} {ro['mean_ttd_min']:6.1f} | "
        f"{no['precision']:7.3f} {no['recall']:7.3f} {no['f1']:8.3f} {no['mean_ttd_min']:6.1f}"
    )
    print("-" * len(header))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run AquaTwin 100-scenario accuracy benchmark")
    parser.add_argument("--scenarios", type=int, default=SCENARIOS)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    results = run_benchmark(scenarios=args.scenarios, seed=args.seed)
    _print_comparison(results)


if __name__ == "__main__":
    main()
