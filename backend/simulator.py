"""AquaTwin campus water network simulator (A1 + A2 + A3: demand, tanks, pressure, faults).

Implements 5-minute ticks, seeded building demand profiles (hostel, canteen,
academic, workshop) with distinct weekday/weekend curves, +/-1% meter noise,
a 60 L/min hard cap on building flow nodes (YF-B5), rooftop tank dynamics with
95%/80% float-valve hysteresis, pipe pressure loss P_node = P_upstream - k*Q^2,
trunk/zone water conservation checks, and fault injection with ground-truth labels.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TICK_MINUTES = 5
VALID_SPEEDS = (1, 12, 60)
DEFAULT_SPEED = 12
HARD_FLOW_CAP_LPM = 60.0
FLOAT_CLOSE_PCT = 95.0
FLOAT_REOPEN_PCT = 80.0
NOMINAL_PUMP_MAX_LPM = 175.0
DEFAULT_NETWORK_PATH = Path(__file__).resolve().parent / "network.json"
DEFAULT_START_TIME = datetime(2026, 12, 18, 0, 0, 0, tzinfo=timezone.utc)

VALID_FAULT_TYPES = (
    "leak",
    "burst",
    "overflow",
    "tap_left_open",
    "sensor_fault",
    "supply_cut",
)
VALID_SENSOR_FAULT_MODES = ("flatline", "spike", "dropout")

BASE_RATE_LPM_PER_PERSON: dict[str, float] = {
    "residential": 0.08,
    "canteen": 0.068,
    "academic": 0.042,
    "workshop": 0.13,
}


@dataclass
class FaultLabel:
    """Ground-truth label recorded at fault injection time for benchmark scoring."""

    id: str
    type: str
    target: str
    magnitude: float | str
    start_tick: int
    end_tick: int
    start_ts: str
    end_ts: str
    source: str = "inject"


def _gaussian(x: float, center: float, sigma: float) -> float:
    z = (x - center) / sigma
    return math.exp(-0.5 * z * z)


def _sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    exp_x = math.exp(x)
    return exp_x / (1.0 + exp_x)


def base_rate(building_type: str) -> float:
    """Return base L/min per occupant for a building type."""
    if building_type not in BASE_RATE_LPM_PER_PERSON:
        raise ValueError(f"Unknown building type: {building_type}")
    return BASE_RATE_LPM_PER_PERSON[building_type]


def time_slot_profile(building_type: str, hour_float: float, is_weekend: bool) -> float:
    """Return the diurnal demand multiplier for the given building type and time."""
    h = hour_float % 24.0

    if building_type == "residential":
        if not is_weekend:
            morning = 3.45 * _gaussian(h, 7.5, 1.0)
            midday = 0.85 * _gaussian(h, 13.0, 2.0)
            evening = 3.25 * _gaussian(h, 20.0, 1.3)
            return 0.36 + morning + midday + evening
        morning = 2.85 * _gaussian(h, 9.5, 1.35)
        midday = 1.55 * _gaussian(h, 14.5, 2.4)
        evening = 2.75 * _gaussian(h, 20.5, 1.45)
        return 0.40 + morning + midday + evening

    if building_type == "canteen":
        if not is_weekend:
            breakfast = 2.90 * _gaussian(h, 8.25, 0.70)
            lunch = 3.95 * _gaussian(h, 13.0, 0.85)
            tea = 1.35 * _gaussian(h, 17.0, 0.60)
            dinner = 3.35 * _gaussian(h, 20.25, 0.85)
            return 0.03 + breakfast + lunch + tea + dinner
        brunch = 2.45 * _gaussian(h, 9.5, 0.95)
        lunch = 2.95 * _gaussian(h, 13.5, 0.95)
        dinner = 2.55 * _gaussian(h, 20.5, 0.95)
        return 0.03 + brunch + lunch + dinner

    if building_type == "academic":
        if not is_weekend:
            workday_window = _sigmoid((h - 8.2) * 3.0) * (1.0 - _sigmoid((h - 17.8) * 3.0))
            mid_morning = 0.65 * _gaussian(h, 11.0, 1.1)
            afternoon = 0.55 * _gaussian(h, 14.5, 1.2)
            return 0.02 + workday_window * (2.95 + mid_morning + afternoon)
        return 0.06 + 0.12 * _gaussian(h, 13.0, 3.0)

    if building_type == "workshop":
        if not is_weekend:
            workday_window = _sigmoid((h - 8.5) * 3.0) * (1.0 - _sigmoid((h - 17.3) * 3.0))
            morning_run = 0.75 * _gaussian(h, 10.5, 0.9)
            afternoon_wash = 0.90 * _gaussian(h, 15.2, 0.9)
            return 0.02 + workday_window * (2.45 + morning_run + afternoon_wash)
        return 0.04

    raise ValueError(f"Unknown building type: {building_type}")


def format_ts(dt: datetime) -> str:
    """Format a UTC datetime as ISO-8601 with trailing Z."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SimulationClock:
    """Manages 5-minute simulation time, playback speed, pause, and jump_to."""

    def __init__(
        self,
        start_time: datetime = DEFAULT_START_TIME,
        speed: int = DEFAULT_SPEED,
        paused: bool = False,
    ) -> None:
        self.set_speed(speed)
        self.sim_time = start_time.astimezone(timezone.utc)
        self.paused = paused
        self.tick_count = 0

    def set_speed(self, speed: int) -> None:
        if speed not in VALID_SPEEDS:
            raise ValueError(f"Speed must be one of {VALID_SPEEDS}, got {speed}")
        self.speed = speed

    def set_paused(self, paused: bool) -> None:
        self.paused = bool(paused)

    @property
    def tick_interval_seconds(self) -> float:
        return 1.0 / self.speed

    def jump_to(self, hh_mm: str) -> datetime:
        """Advance clock forward to the next occurrence of HH:MM (5-min aligned)."""
        parts = hh_mm.strip().split(":")
        if len(parts) != 2:
            raise ValueError(f"Expected HH:MM, got {hh_mm!r}")
        hour = int(parts[0])
        minute = int(parts[1])
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError(f"Invalid HH:MM time: {hh_mm!r}")

        aligned_minute = (minute // TICK_MINUTES) * TICK_MINUTES
        target = self.sim_time.replace(hour=hour, minute=aligned_minute, second=0, microsecond=0)
        if target <= self.sim_time:
            target += timedelta(days=1)
        self.sim_time = target
        return self.sim_time

    def advance(self) -> datetime:
        """Advance the clock by one 5-minute tick."""
        self.sim_time += timedelta(minutes=TICK_MINUTES)
        self.tick_count += 1
        return self.sim_time


class WaterNetworkSimulator:
    """Tick-by-tick simulator returning CONTRACT.md frames."""

    def __init__(
        self,
        network_path: Path | str | None = None,
        seed: int = 42,
        start_time: datetime = DEFAULT_START_TIME,
        speed: int = DEFAULT_SPEED,
        debug: bool = False,
    ) -> None:
        path = Path(network_path) if network_path is not None else DEFAULT_NETWORK_PATH
        with path.open("r", encoding="utf-8") as fh:
            self.network: dict[str, Any] = json.load(fh)

        self.seed = seed
        self.debug = debug
        self.rng = random.Random(seed)
        self.clock = SimulationClock(start_time=start_time, speed=speed)

        self.buildings: list[dict[str, Any]] = self.network["buildings"]
        self.buildings_by_id: dict[str, dict[str, Any]] = {
            b["id"]: b for b in self.buildings
        }
        self.pipes_by_id: dict[str, dict[str, Any]] = {
            p["id"]: p for p in self.network["pipes"]
        }
        self.sensors_meta: dict[str, dict[str, Any]] = {
            s["id"]: s for s in self.network["sensors"]
        }
        self.valves: dict[str, str] = {
            v["id"]: v["default_state"] for v in self.network["valves"]
        }
        self.pump_state: str = self.network["pump"]["default_state"]
        self.supply_pressure_bar: float = float(self.network["pump"]["supply_pressure_bar"])

        # Tank volumes in litres (start at 85% with float valve open).
        self.tank_litres: dict[str, float] = {
            b["id"]: 0.85 * float(b["tank_capacity_l"]) for b in self.buildings
        }
        self.float_valve_open: dict[str, bool] = {
            b["id"]: True for b in self.buildings
        }

        self.fault_labels: list[FaultLabel] = []
        self._fault_seq = 0
        self._flatline_cache: dict[str, float] = {}
        self._last_true_values: dict[str, float] = {}

        self.max_building_flow: float = 0.0
        self.max_flow_by_sensor: dict[str, float] = {
            sid: 0.0 for sid in self.sensors_meta
        }
        self.min_tank_pct: float = 100.0
        self.max_tank_pct: float = 0.0
        self.min_pressure_bar: float = 999.0
        self.max_pressure_bar: float = 0.0
        self.worst_imbalance_pct: float = 0.0
        self.worst_imbalance_detail: str = ""

    def inject(
        self,
        fault_type: str,
        target: str,
        magnitude: float | str | None = None,
        duration: int = 6,
        source: str = "inject",
        idempotent: bool = True,
    ) -> FaultLabel:
        """Inject a fault and immediately record its exact ground-truth label."""
        if fault_type not in VALID_FAULT_TYPES:
            raise ValueError(f"Unknown fault type {fault_type!r}; expected {VALID_FAULT_TYPES}")
        if duration < 1:
            raise ValueError(f"Duration must be >= 1 tick, got {duration}")

        norm_target, norm_mag = self._validate_fault_args(fault_type, target, magnitude)

        if idempotent:
            for existing in self.active_faults():
                if existing.type == fault_type and existing.target == norm_target:
                    return existing

        self._fault_seq += 1
        start_tick = self.clock.tick_count
        end_tick = start_tick + int(duration)
        start_ts = format_ts(self.clock.sim_time)
        end_ts = format_ts(self.clock.sim_time + timedelta(minutes=TICK_MINUTES * int(duration)))

        label = FaultLabel(
            id=f"FLT-{self._fault_seq:04d}",
            type=fault_type,
            target=norm_target,
            magnitude=norm_mag,
            start_tick=start_tick,
            end_tick=end_tick,
            start_ts=start_ts,
            end_ts=end_ts,
            source=source,
        )
        self.fault_labels.append(label)

        if fault_type == "sensor_fault" and norm_mag == "flatline":
            self._flatline_cache[norm_target] = self._last_true_values.get(norm_target, 0.0)

        return label

    def _validate_fault_args(
        self,
        fault_type: str,
        target: str,
        magnitude: float | str | None,
    ) -> tuple[str, float | str]:
        if fault_type in ("leak", "burst"):
            if target not in self.pipes_by_id:
                raise ValueError(f"Unknown pipe target {target!r} for {fault_type}")
            default_mag = 18.0 if fault_type == "leak" else 65.0
            mag_val = float(default_mag if magnitude is None else magnitude)
            if mag_val <= 0:
                raise ValueError(f"{fault_type} magnitude must be > 0, got {mag_val}")
            return target, mag_val

        if fault_type in ("overflow", "tap_left_open"):
            resolved = self._resolve_building_id(target)
            default_mag = 44.0 if fault_type == "overflow" else 18.0
            mag_val = float(default_mag if magnitude is None else magnitude)
            if mag_val <= 0:
                raise ValueError(f"{fault_type} magnitude must be > 0, got {mag_val}")
            return resolved, mag_val

        if fault_type == "sensor_fault":
            if target not in self.sensors_meta:
                raise ValueError(f"Unknown sensor target {target!r} for sensor_fault")
            mode = "flatline" if magnitude is None else str(magnitude).lower()
            if mode not in VALID_SENSOR_FAULT_MODES:
                raise ValueError(
                    f"sensor_fault mode must be one of {VALID_SENSOR_FAULT_MODES}, got {magnitude!r}"
                )
            return target, mode

        # supply_cut
        cut_pct = float(40.0 if magnitude is None else magnitude)
        if not (0.0 < cut_pct <= 100.0):
            raise ValueError(f"supply_cut magnitude must be in (0, 100], got {cut_pct}")
        return (target or "campus"), cut_pct

    def _resolve_building_id(self, target: str) -> str:
        if target in self.buildings_by_id:
            return target
        for b in self.buildings:
            if target in (b["tank_node"], b["inlet_node"], b["outlet_node"], b["name"]):
                return b["id"]
        raise ValueError(f"Unknown building/tank target {target!r}")

    def active_faults(self, tick_idx: int | None = None) -> list[FaultLabel]:
        """Return faults active at tick_idx (defaults to current tick_count)."""
        t = self.clock.tick_count if tick_idx is None else tick_idx
        return [f for f in self.fault_labels if f.start_tick <= t < f.end_tick]

    def remove_fault(self, fault_id: str) -> bool:
        """End an active fault early at the current tick."""
        now_tick = self.clock.tick_count
        for f in self.fault_labels:
            if f.id == fault_id and f.start_tick <= now_tick < f.end_tick:
                f.end_tick = now_tick
                f.end_ts = format_ts(self.clock.sim_time)
                return True
        return False

    def get_fault_labels(self) -> list[dict[str, Any]]:
        """Return all recorded ground-truth fault labels as dicts."""
        return [asdict(f) for f in self.fault_labels]

    def _noisy_meter(self, value: float, cap: float | None = None) -> float:
        """Apply bounded +/-0.35% seeded meter noise (stays within +/-1% combined balance)."""
        if value <= 0.0:
            return 0.0
        noisy = value * self.rng.uniform(0.9965, 1.0035)
        if cap is not None:
            noisy = min(noisy, cap)
        return round(max(0.0, noisy), 2)

    def _noisy_pressure(self, pressure_bar: float) -> float:
        """Apply +/-0.5% seeded transducer noise."""
        if pressure_bar <= 0.0:
            return 0.0
        return round(max(0.0, pressure_bar * self.rng.uniform(0.995, 1.005)), 2)

    def _build_sensor_payload(
        self,
        sensor_id: str,
        ts: str,
        value: float | None,
        pressure_bar: float | None,
        valve_state: str | None,
        battery: int = 99,
    ) -> dict[str, Any]:
        meta = self.sensors_meta[sensor_id]
        return {
            "sensor_id": sensor_id,
            "type": meta["type"],
            "node": meta["node_id"],
            "ts": ts,
            "value": value,
            "unit": meta["unit"],
            "pressure_bar": pressure_bar,
            "valve": valve_state,
            "battery": battery,
        }

    def _apply_sensor_fault(
        self,
        sensor_id: str,
        mode: str,
        payload: dict[str, Any],
    ) -> None:
        """Corrupt only the target sensor's reported payload; physical water is untouched."""
        meta = self.sensors_meta[sensor_id]
        if mode == "flatline":
            frozen = self._flatline_cache.get(sensor_id, payload["value"])
            payload["value"] = frozen
            if meta["type"] == "pressure":
                payload["pressure_bar"] = frozen
        elif mode == "spike":
            if meta["type"] == "flow":
                spike_val = round(float(meta["max_range"]) * 1.45, 2)
            elif meta["type"] == "level":
                spike_val = 118.0
            else:
                spike_val = 14.5
                payload["pressure_bar"] = spike_val
            payload["value"] = spike_val
        elif mode == "dropout":
            payload["value"] = None
            if meta["type"] == "pressure":
                payload["pressure_bar"] = None

    def _check_conservation(
        self,
        ts: str,
        m0_val: float,
        z1_val: float,
        z2_val: float,
        b_vals: dict[str, float],
        has_trunk_loss: bool,
        has_zone_a_loss: bool,
        has_zone_b_loss: bool,
    ) -> None:
        """Track and assert trunk/zone water conservation on non-leaking segments."""
        checks = [
            ("trunk", m0_val, z1_val + z2_val, has_trunk_loss),
            ("zone_A", z1_val, b_vals["B1"] + b_vals["B2"] + b_vals["B3"], has_zone_a_loss),
            ("zone_B", z2_val, b_vals["B4"] + b_vals["B5"] + b_vals["B6"], has_zone_b_loss),
        ]
        for label, inflow, outflow, segment_faulted in checks:
            if segment_faulted:
                continue
            if inflow == 0.0 and outflow == 0.0:
                pct = 0.0
            else:
                denom = max(inflow, 5.0)
                pct = 100.0 * abs(inflow - outflow) / denom
            if pct > self.worst_imbalance_pct:
                self.worst_imbalance_pct = pct
                self.worst_imbalance_detail = (
                    f"{label} at {ts}: in={inflow:.2f}, out={outflow:.2f} ({pct:.3f}%)"
                )
            if self.debug:
                assert pct < 1.0, (
                    f"Water conservation violated on {label} at {ts}: "
                    f"in={inflow:.2f}, out={outflow:.2f} ({pct:.3f}% >= 1.0%)"
                )

    def tick(self) -> dict[str, Any]:
        """Advance one 5-minute tick and return a CONTRACT.md WebSocket frame."""
        current_dt = self.clock.sim_time
        ts = format_ts(current_dt)
        hour_float = current_dt.hour + current_dt.minute / 60.0
        is_weekend = current_dt.weekday() >= 5

        active = self.active_faults()
        pipe_losses: dict[str, tuple[float, bool]] = {}
        overflow_targets: dict[str, float] = {}
        tap_open_targets: dict[str, float] = {}
        sensor_faults: dict[str, str] = {}
        supply_cut_pct = 0.0

        for f in active:
            if f.type in ("leak", "burst"):
                prev_rate, prev_burst = pipe_losses.get(f.target, (0.0, False))
                pipe_losses[f.target] = (
                    prev_rate + float(f.magnitude),
                    prev_burst or (f.type == "burst"),
                )
            elif f.type == "overflow":
                overflow_targets[f.target] = max(
                    overflow_targets.get(f.target, 0.0), float(f.magnitude)
                )
            elif f.type == "tap_left_open":
                tap_open_targets[f.target] = (
                    tap_open_targets.get(f.target, 0.0) + float(f.magnitude)
                )
            elif f.type == "sensor_fault":
                sensor_faults[f.target] = str(f.magnitude)
            elif f.type == "supply_cut":
                supply_cut_pct = max(supply_cut_pct, float(f.magnitude))

        building_step: list[dict[str, Any]] = []
        zone_true_flows: dict[str, float] = {"A": 0.0, "B": 0.0}

        # Step 1: Compute demand, float-valve inlet flow, and tank requests.
        for bld in self.buildings:
            bid = bld["id"]
            b_type = bld["type"]
            occ = bld["occupancy"]
            cap_l = float(bld["tank_capacity_l"])
            zone = bld["zone"]
            valve_id = bld["valve_id"]
            zone_valve_id = f"V-{zone}"

            process_noise = self.rng.uniform(0.99, 1.01)
            raw_demand = (
                base_rate(b_type)
                * time_slot_profile(b_type, hour_float, is_weekend)
                * occ
                * process_noise
            )
            extra_tap = tap_open_targets.get(bid, 0.0)
            true_outlet = min(raw_demand + extra_tap, HARD_FLOW_CAP_LPM * 0.98)

            level_pct_before = 100.0 * self.tank_litres[bid] / cap_l
            is_overflow = bid in overflow_targets
            if is_overflow:
                self.float_valve_open[bid] = True
            elif level_pct_before >= FLOAT_CLOSE_PCT:
                self.float_valve_open[bid] = False
            elif level_pct_before <= FLOAT_REOPEN_PCT:
                self.float_valve_open[bid] = True

            supply_open = (
                self.pump_state == "ON"
                and self.valves.get(zone_valve_id, "OPEN") == "OPEN"
                and self.valves.get(valve_id, "OPEN") == "OPEN"
            )

            if supply_open and self.float_valve_open[bid]:
                if is_overflow:
                    desired_inlet = overflow_targets[bid]
                else:
                    headroom_pct = max(0.0, FLOAT_CLOSE_PCT - level_pct_before)
                    desired_inlet = true_outlet * 1.15 + headroom_pct * 0.8
                tank_inlet = min(desired_inlet, 45.0, HARD_FLOW_CAP_LPM * 0.98)
            else:
                tank_inlet = 0.0

            building_step.append(
                {
                    "bld": bld,
                    "supply_open": supply_open,
                    "tank_inlet": tank_inlet,
                    "true_outlet": true_outlet,
                }
            )

        # Apply supply_cut throttling if total demand exceeds available pump supply.
        supply_factor = 1.0 - (supply_cut_pct / 100.0)
        if supply_cut_pct > 0.0:
            available_lpm = NOMINAL_PUMP_MAX_LPM * supply_factor
            total_requested = sum(item["tank_inlet"] for item in building_step)
            if total_requested > available_lpm and total_requested > 0.0:
                # Upstream buildings take water first; tail-end buildings lose head.
                remaining = available_lpm
                for item in building_step:
                    req = item["tank_inlet"]
                    delivered = min(req, remaining)
                    item["tank_inlet"] = delivered
                    remaining = max(0.0, remaining - delivered)

        # Step 2: Update tank levels and sum pipe flows including leaks/bursts.
        for item in building_step:
            bld = item["bld"]
            bid = bld["id"]
            zone = bld["zone"]
            cap_l = float(bld["tank_capacity_l"])
            tank_inlet = item["tank_inlet"]
            true_outlet = item["true_outlet"]

            inlet_litres = tank_inlet * TICK_MINUTES
            consumption_litres = true_outlet * TICK_MINUTES
            new_litres = max(0.0, min(cap_l, self.tank_litres[bid] + inlet_litres - consumption_litres))
            self.tank_litres[bid] = new_litres
            item["true_level_pct"] = max(0.0, min(100.0, 100.0 * new_litres / cap_l))

            pipe_id = bld["inlet_pipe"]
            pipe_loss_rate, pipe_is_burst = pipe_losses.get(pipe_id, (0.0, False))
            if not item["supply_open"]:
                pipe_loss_rate = 0.0
                pipe_is_burst = False

            # Water passing B# includes tank inlet plus any leak/burst on that inlet pipe.
            true_b_meter = tank_inlet + pipe_loss_rate
            item["true_b_meter"] = true_b_meter
            item["pipe_is_burst"] = pipe_is_burst
            zone_true_flows[zone] += true_b_meter

        # Zone-level pipe leaks (ZA, ZB) raise Z1/Z2 while B1..B6 stay unaffected.
        za_loss, za_burst = pipe_losses.get("ZA", (0.0, False))
        zb_loss, zb_burst = pipe_losses.get("ZB", (0.0, False))
        if self.pump_state != "ON" or self.valves["V-A"] != "OPEN":
            za_loss, za_burst = 0.0, False
        if self.pump_state != "ON" or self.valves["V-B"] != "OPEN":
            zb_loss, zb_burst = 0.0, False

        q_zone_a = zone_true_flows["A"] + za_loss
        q_zone_b = zone_true_flows["B"] + zb_loss

        t1_loss, t1_burst = pipe_losses.get("T1", (0.0, False))
        if self.pump_state != "ON":
            t1_loss, t1_burst = 0.0, False
        q_trunk = q_zone_a + q_zone_b + t1_loss

        # Step 3: Compute hydraulic pressures P_node = P_upstream - k * Q^2 per pipe.
        p_pump = (
            self.supply_pressure_bar * (0.4 + 0.6 * supply_factor)
            if self.pump_state == "ON"
            else 0.0
        )
        p_junction = max(0.0, p_pump - float(self.pipes_by_id["T1"]["k"]) * (q_trunk ** 2))
        if t1_burst:
            p_junction = max(0.0, p_junction - 0.45)

        p_zone: dict[str, float] = {}
        for z, zpipe_id, q_z, z_burst in (
            ("A", "ZA", q_zone_a, za_burst),
            ("B", "ZB", q_zone_b, zb_burst),
        ):
            if self.pump_state == "ON" and self.valves[f"V-{z}"] == "OPEN":
                k_z = float(self.pipes_by_id[zpipe_id]["k"])
                p_val = max(0.0, p_junction - k_z * (q_z ** 2))
                if z_burst:
                    p_val = max(0.0, p_val - 0.45)
                p_zone[z] = p_val
            else:
                p_zone[z] = 0.0

        # Step 4: Build sensor readings with seeded noise (before sensor_fault overrides).
        sensors_payload: dict[str, dict[str, Any]] = {}
        b_inlet_readings: dict[str, float] = {}

        for item in building_step:
            bld = item["bld"]
            zone = bld["zone"]
            valve_id = bld["valve_id"]
            valve_state = self.valves[valve_id]
            inlet_pipe = self.pipes_by_id[bld["inlet_pipe"]]
            k_inlet = float(inlet_pipe["k"])

            if item["supply_open"]:
                p_inlet_true = max(0.0, p_zone[zone] - k_inlet * (item["true_b_meter"] ** 2))
                if item["pipe_is_burst"]:
                    p_inlet_true = max(0.0, p_inlet_true - 0.45)
            else:
                p_inlet_true = 0.0

            inlet_id = bld["sensors"]["inlet_flow"]
            outlet_id = bld["sensors"]["outlet_flow"]
            level_id = bld["sensors"]["level"]
            pressure_id = bld["sensors"]["pressure"]

            inlet_reading = self._noisy_meter(item["true_b_meter"], cap=HARD_FLOW_CAP_LPM)
            outlet_reading = self._noisy_meter(item["true_outlet"], cap=HARD_FLOW_CAP_LPM)
            level_reading = round(item["true_level_pct"], 2)
            pressure_reading = self._noisy_pressure(p_inlet_true)
            outlet_pressure = round(max(0.0, pressure_reading * 0.72), 2)

            b_inlet_readings[inlet_id] = inlet_reading

            sensors_payload[inlet_id] = self._build_sensor_payload(
                inlet_id, ts, inlet_reading, pressure_reading, valve_state, battery=98
            )
            sensors_payload[outlet_id] = self._build_sensor_payload(
                outlet_id, ts, outlet_reading, outlet_pressure, valve_state, battery=98
            )
            sensors_payload[level_id] = self._build_sensor_payload(
                level_id, ts, level_reading, None, valve_state, battery=99
            )
            sensors_payload[pressure_id] = self._build_sensor_payload(
                pressure_id, ts, pressure_reading, pressure_reading, valve_state, battery=97
            )

            self._last_true_values[inlet_id] = inlet_reading
            self._last_true_values[outlet_id] = outlet_reading
            self._last_true_values[level_id] = level_reading
            self._last_true_values[pressure_id] = pressure_reading

            for sid, val in ((inlet_id, inlet_reading), (outlet_id, outlet_reading)):
                if val > self.max_building_flow:
                    self.max_building_flow = val
                if val > self.max_flow_by_sensor[sid]:
                    self.max_flow_by_sensor[sid] = val

            if level_reading < self.min_tank_pct:
                self.min_tank_pct = level_reading
            if level_reading > self.max_tank_pct:
                self.max_tank_pct = level_reading

            if pressure_reading < self.min_pressure_bar:
                self.min_pressure_bar = pressure_reading
            if pressure_reading > self.max_pressure_bar:
                self.max_pressure_bar = pressure_reading

        z1_val = self._noisy_meter(q_zone_a)
        z2_val = self._noisy_meter(q_zone_b)
        m0_val = self._noisy_meter(q_trunk)

        sensors_payload["M0"] = self._build_sensor_payload(
            "M0", ts, m0_val, self._noisy_pressure(p_pump), "OPEN", battery=100
        )
        sensors_payload["Z1"] = self._build_sensor_payload(
            "Z1", ts, z1_val, self._noisy_pressure(p_zone["A"]), self.valves["V-A"], battery=99
        )
        sensors_payload["Z2"] = self._build_sensor_payload(
            "Z2", ts, z2_val, self._noisy_pressure(p_zone["B"]), self.valves["V-B"], battery=99
        )

        self._last_true_values["M0"] = m0_val
        self._last_true_values["Z1"] = z1_val
        self._last_true_values["Z2"] = z2_val

        for sid, val in (("M0", m0_val), ("Z1", z1_val), ("Z2", z2_val)):
            if val > self.max_flow_by_sensor[sid]:
                self.max_flow_by_sensor[sid] = val

        self._check_conservation(
            ts,
            m0_val,
            z1_val,
            z2_val,
            b_inlet_readings,
            has_trunk_loss=t1_loss > 0.0,
            has_zone_a_loss=za_loss > 0.0,
            has_zone_b_loss=zb_loss > 0.0,
        )

        # Apply sensor-only faults last so hydraulic state & other sensors remain unaffected.
        for sid, mode in sensor_faults.items():
            self._apply_sensor_fault(sid, mode, sensors_payload[sid])

        frame = {
            "sim_time": ts,
            "speed": self.clock.speed,
            "sensors": sensors_payload,
            "valves": dict(self.valves),
            "pump": self.pump_state,
            "new_alerts": [],
            "new_actions": [],
        }

        self.clock.advance()
        return frame


def _format_tick_line(frame: dict[str, Any]) -> str:
    s = frame["sensors"]
    b_vals = " ".join(f"{sid}={s[sid]['value']:5.1f}" for sid in ("B1", "B2", "B3", "B4", "B5", "B6"))
    return (
        f"{frame['sim_time']} [{frame['speed']}x] "
        f"M0={s['M0']['value']:6.1f} Z1={s['Z1']['value']:5.1f} Z2={s['Z2']['value']:5.1f} | "
        f"{b_vals}"
    )


def run_live(sim: WaterNetworkSimulator, max_ticks: int | None = None) -> None:
    """Print ticks continuously at the configured clock speed."""
    count = 0
    try:
        while max_ticks is None or count < max_ticks:
            t0 = time.monotonic()
            if not sim.clock.paused:
                frame = sim.tick()
                print(_format_tick_line(frame), flush=True)
                count += 1
            elapsed = time.monotonic() - t0
            sleep_for = sim.clock.tick_interval_seconds - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        pass
    finally:
        print(
            f"\nMax building flow: {sim.max_building_flow:.2f} L/min "
            f"(cap {HARD_FLOW_CAP_LPM:.1f} L/min)"
        )
        print(
            f"Tank range: {sim.min_tank_pct:.2f}% .. {sim.max_tank_pct:.2f}% | "
            f"Worst trunk/zone imbalance: {sim.worst_imbalance_pct:.3f}%"
        )


def run_batch(sim: WaterNetworkSimulator, days: int) -> None:
    """Run N simulated days and print summary, tank bounds, pressure bounds, and imbalance."""
    ticks = days * (24 * 60 // TICK_MINUTES)
    weekday_hourly: dict[int, list[float]] = {h: [] for h in range(24)}
    weekend_hourly: dict[int, list[float]] = {h: [] for h in range(24)}

    for _ in range(ticks):
        frame = sim.tick()
        dt = datetime.fromisoformat(frame["sim_time"].replace("Z", "+00:00"))
        total_building = sum(frame["sensors"][f"B{i}"]["value"] for i in range(1, 7))
        bucket = weekend_hourly if dt.weekday() >= 5 else weekday_hourly
        bucket[dt.hour].append(total_building)

    print(f"Simulated {days} days ({ticks} ticks, seed={sim.seed}, debug={sim.debug})")
    print("Hour | Weekday avg (L/min) | Weekend avg (L/min)")
    for h in range(24):
        wd = sum(weekday_hourly[h]) / len(weekday_hourly[h]) if weekday_hourly[h] else 0.0
        we = sum(weekend_hourly[h]) / len(weekend_hourly[h]) if weekend_hourly[h] else 0.0
        bar = "#" * int(round(wd / 8.0))
        print(f"{h:02d}:00 | {wd:19.1f} | {we:19.1f} | {bar}")

    print(f"\nMax building node flow seen: {sim.max_building_flow:.2f} L/min (hard cap {HARD_FLOW_CAP_LPM:.1f})")
    per_sensor = ", ".join(
        f"{sid}:{sim.max_flow_by_sensor[sid]:.1f}"
        for sid in ("B1", "B2", "B3", "B4", "B5", "B6")
    )
    print(f"Building inlet peaks: {per_sensor}")
    print(
        f"Aggregate peaks: M0={sim.max_flow_by_sensor['M0']:.1f}, "
        f"Z1={sim.max_flow_by_sensor['Z1']:.1f}, Z2={sim.max_flow_by_sensor['Z2']:.1f}"
    )
    print(f"Tank level range: min={sim.min_tank_pct:.2f}%, max={sim.max_tank_pct:.2f}%")
    print(f"Building pressure range: min={sim.min_pressure_bar:.2f} bar, max={sim.max_pressure_bar:.2f} bar")
    print(f"Worst trunk/zone imbalance: {sim.worst_imbalance_pct:.3f}% ({sim.worst_imbalance_detail})")


def run_fault_demo() -> None:
    """Inject one of each fault type and print meter movement tables + ground-truth labels."""
    scenarios = [
        ("leak", "ZA", 20.0, 6, 10, ["M0", "Z1", "Z2", "B1", "B2", "B3"]),
        ("burst", "PIPE-2", 65.0, 4, 10, ["M0", "Z1", "B1", "B2", "B3", "PR2"]),
        ("overflow", "BLD-2", 44.0, 6, 10, ["B2", "C2", "L2", "Z1", "B1"]),
        ("tap_left_open", "BLD-2", 18.0, 6, 2, ["C2", "B2", "L2", "PR2", "C1"]),
        ("sensor_fault", "B3", "flatline", 6, 8, ["B3", "PR3", "C3", "Z1", "B1", "B2"]),
        ("supply_cut", "campus", 50.0, 4, 10, ["M0", "Z1", "Z2", "B1", "B3", "B6", "PR3"]),
    ]

    for fault_type, target, magnitude, duration, hour, meters in scenarios:
        sim_clean = WaterNetworkSimulator(seed=42)
        sim_fault = WaterNetworkSimulator(seed=42)

        warmup_ticks = hour * (60 // TICK_MINUTES)
        for _ in range(warmup_ticks):
            sim_clean.tick()
            sim_fault.tick()

        if fault_type == "overflow":
            sim_clean.tank_litres["BLD-2"] = 0.96 * float(sim_clean.buildings_by_id["BLD-2"]["tank_capacity_l"])
            sim_fault.tank_litres["BLD-2"] = 0.96 * float(sim_fault.buildings_by_id["BLD-2"]["tank_capacity_l"])

        label = sim_fault.inject(fault_type, target, magnitude, duration)
        advance_ticks = 3 if fault_type == "overflow" else 1
        for _ in range(advance_ticks):
            clean_frame = sim_clean.tick()
            fault_frame = sim_fault.tick()

        print(
            f"\n=== {label.type.upper()} target={label.target} mag={label.magnitude} "
            f"ticks=[{label.start_tick}, {label.end_tick}) ==="
        )
        print(f"{'Sensor':<8} {'Clean':>10} {'Faulted':>10} {'Delta':>10}  Status")
        for sid in meters:
            c_val = clean_frame["sensors"][sid]["value"]
            f_val = fault_frame["sensors"][sid]["value"]
            delta_str = "n/a" if (c_val is None or f_val is None) else f"{f_val - c_val:+10.2f}"
            moved = "MOVED" if (c_val is None or f_val is None or abs(f_val - c_val) > 1.0) else "flat"
            c_str = "null" if c_val is None else f"{c_val:10.2f}"
            f_str = "null" if f_val is None else f"{f_val:10.2f}"
            print(f"{sid:<8} {c_str} {f_str} {delta_str:>10}  {moved}")


def main() -> None:
    parser = argparse.ArgumentParser(description="AquaTwin water network simulator")
    parser.add_argument("--live", action="store_true", help="Stream ticks at clock speed")
    parser.add_argument("--days", type=int, default=30, help="Days for summary batch run")
    parser.add_argument("--ticks", type=int, default=None, help="Optional tick limit for --live")
    parser.add_argument("--speed", type=int, choices=VALID_SPEEDS, default=DEFAULT_SPEED)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--debug", action="store_true", help="Enable per-tick conservation assertions")
    parser.add_argument("--fault-demo", action="store_true", help="Run all 6 fault types and print meter tables")
    args = parser.parse_args()

    if args.fault_demo:
        run_fault_demo()
        return

    sim = WaterNetworkSimulator(seed=args.seed, speed=args.speed, debug=args.debug)
    if args.live:
        run_live(sim, max_ticks=args.ticks)
    else:
        run_batch(sim, days=args.days)


if __name__ == "__main__":
    main()
