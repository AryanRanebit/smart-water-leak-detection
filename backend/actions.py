"""AquaTwin automatic response and manual control actions (B2: R1-R5).

Executes automatic valve/pump responses when alerts fire (R1 burst -> smallest
upstream valve, R2 overflow -> building inlet valve, R3 dry run -> stop pump),
supports R4 manual overrides, and tracks R5 litres saved.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

try:
    from backend.detectors import WaterDetectorEngine
    from backend.simulator import DEFAULT_NETWORK_PATH, TICK_MINUTES, WaterNetworkSimulator, format_ts
except ImportError:  # Allow direct execution inside backend/
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from detectors import WaterDetectorEngine
    from simulator import DEFAULT_NETWORK_PATH, TICK_MINUTES, WaterNetworkSimulator, format_ts


@dataclass
class ActionRecord:
    """Logged action matching CONTRACT.md /ws/live new_actions and actions table."""

    id: str
    alert_id: str | None
    ts: str
    action_type: str
    target: str
    new_state: str
    reason: str
    litres_saved: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ActionController:
    """Maps detector alerts to minimal-scope valve/pump responses and logs actions."""

    def __init__(self, network_path: Path | str | None = None) -> None:
        path = Path(network_path) if network_path is not None else DEFAULT_NETWORK_PATH
        with path.open("r", encoding="utf-8") as fh:
            network: dict[str, Any] = json.load(fh)

        self.pipe_to_valve: dict[str, str | None] = {
            p["id"]: p.get("valve_id") for p in network["pipes"]
        }
        self.building_to_valve: dict[str, str] = {
            b["id"]: b["valve_id"] for b in network["buildings"]
        }
        self._action_seq = 0
        self.actions: list[ActionRecord] = []

    def _record(
        self,
        alert_id: str | None,
        ts: str,
        action_type: str,
        target: str,
        new_state: str,
        reason: str,
        litres_saved: float = 0.0,
    ) -> dict[str, Any]:
        self._action_seq += 1
        rec = ActionRecord(
            id=f"ACT-{self._action_seq:04d}",
            alert_id=alert_id,
            ts=ts,
            action_type=action_type,
            target=target,
            new_state=new_state,
            reason=reason,
            litres_saved=round(max(0.0, litres_saved), 1),
        )
        self.actions.append(rec)
        return rec.to_dict()

    def manual_valve(
        self,
        sim: WaterNetworkSimulator,
        valve_id: str,
        state: str,
        reason: str = "Manual operator override via UI",
    ) -> dict[str, Any]:
        """R4: Manually set a valve to OPEN or CLOSED and log the action."""
        if valve_id not in sim.valves:
            raise ValueError(f"Unknown valve {valve_id!r}")
        norm = state.strip().upper()
        if norm not in ("OPEN", "CLOSED"):
            raise ValueError(f"Valve state must be OPEN or CLOSED, got {state!r}")

        sim.valves[valve_id] = norm
        ts = format_ts(sim.clock.sim_time)
        return self._record(
            alert_id=None,
            ts=ts,
            action_type="manual_valve",
            target=valve_id,
            new_state=norm,
            reason=reason,
            litres_saved=0.0,
        )

    def manual_pump(
        self,
        sim: WaterNetworkSimulator,
        state: str,
        reason: str = "Manual pump override",
    ) -> dict[str, Any]:
        """Manually set pump P1 ON or OFF and log the action."""
        norm = state.strip().upper()
        if norm not in ("ON", "OFF"):
            raise ValueError(f"Pump state must be ON or OFF, got {state!r}")

        sim.pump_state = norm
        ts = format_ts(sim.clock.sim_time)
        return self._record(
            alert_id=None,
            ts=ts,
            action_type="manual_pump",
            target="P1",
            new_state=norm,
            reason=reason,
            litres_saved=0.0,
        )

    def handle_alerts(
        self,
        sim: WaterNetworkSimulator,
        alerts: list[dict[str, Any]],
        detectors: WaterDetectorEngine | None = None,
        ts: str | None = None,
    ) -> list[dict[str, Any]]:
        """Execute R1-R3 automatic responses for newly emitted alerts."""
        action_ts = ts or format_ts(sim.clock.sim_time)
        new_actions: list[dict[str, Any]] = []

        for alert in alerts:
            atype = alert["type"]
            loc = alert["location"]
            alert_id = alert["id"]
            # R5: estimate litres saved by stopping the loss over an assumed 30-min response window
            est_loss_rate = float(alert.get("litres_lost", 0.0)) / max(1, int(alert.get("duration", TICK_MINUTES)))
            est_saved = round(est_loss_rate * 30.0, 1)

            if atype == "burst":
                # R1: close the smallest valve immediately upstream of the burst
                valve_id = self.pipe_to_valve.get(loc)
                if valve_id is not None and sim.valves.get(valve_id) != "CLOSED":
                    sim.valves[valve_id] = "CLOSED"
                    act = self._record(
                        alert_id=alert_id,
                        ts=action_ts,
                        action_type="close_valve",
                        target=valve_id,
                        new_state="CLOSED",
                        reason=f"Auto-response R1: burst detected on {loc}",
                        litres_saved=est_saved,
                    )
                    new_actions.append(act)
                    desc = f"Closed valve {valve_id} automatically"
                    alert["action_taken"] = desc
                    alert["status"] = "mitigated"
                    if detectors is not None:
                        detectors.mark_mitigated(alert_id, desc)
                elif loc == "T1" and sim.pump_state != "OFF":
                    sim.pump_state = "OFF"
                    act = self._record(
                        alert_id=alert_id,
                        ts=action_ts,
                        action_type="stop_pump",
                        target="P1",
                        new_state="OFF",
                        reason="Auto-response R1: trunk burst detected on T1",
                        litres_saved=est_saved,
                    )
                    new_actions.append(act)
                    desc = "Stopped pump P1 automatically"
                    alert["action_taken"] = desc
                    alert["status"] = "mitigated"
                    if detectors is not None:
                        detectors.mark_mitigated(alert_id, desc)

            elif atype == "overflow":
                # R2: close that building's inlet valve
                valve_id = self.building_to_valve.get(loc)
                if valve_id is not None and sim.valves.get(valve_id) != "CLOSED":
                    sim.valves[valve_id] = "CLOSED"
                    act = self._record(
                        alert_id=alert_id,
                        ts=action_ts,
                        action_type="close_valve",
                        target=valve_id,
                        new_state="CLOSED",
                        reason=f"Auto-response R2: tank overflow detected at {loc}",
                        litres_saved=est_saved,
                    )
                    new_actions.append(act)
                    desc = f"Closed valve {valve_id} automatically"
                    alert["action_taken"] = desc
                    alert["status"] = "mitigated"
                    if detectors is not None:
                        detectors.mark_mitigated(alert_id, desc)

            elif atype == "dry_run":
                # R3: stop pump P1
                if sim.pump_state != "OFF":
                    sim.pump_state = "OFF"
                    act = self._record(
                        alert_id=alert_id,
                        ts=action_ts,
                        action_type="stop_pump",
                        target="P1",
                        new_state="OFF",
                        reason=f"Auto-response R3: dry run risk at {loc}",
                        litres_saved=0.0,
                    )
                    new_actions.append(act)
                    desc = "Stopped pump P1 automatically"
                    alert["action_taken"] = desc
                    alert["status"] = "mitigated"
                    if detectors is not None:
                        detectors.mark_mitigated(alert_id, desc)

        return new_actions
