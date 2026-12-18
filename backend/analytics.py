"""AquaTwin demand forecast, recommendations, tariff and fair-supply analytics (M4).

Everything here is computed from real rows. No number in this module is a
constant dressed up as a measurement: where a figure cannot be derived from the
data, the function says so and returns 0.0 rather than inventing one.

Pure functions over plain inputs, so the whole module is testable without a
database, a simulator or FastAPI. app.py does the I/O.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Sequence

DEFAULT_TARIFF_INR_PER_KL = 25.0
TICK_MINUTES = 5
TICKS_PER_DAY = 24 * 60 // TICK_MINUTES  # 288

# How much history the forecast needs before it trusts a day-of-week profile.
MIN_DAYS_FOR_PROFILE = 14
TREND_DAYS = 14
BACKTEST_DAYS = 7
BAND_FLOOR_PCT = 8.0
BAND_CEIL_PCT = 25.0


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #


def rupees(litres: float, tariff_inr_per_kl: float = DEFAULT_TARIFF_INR_PER_KL) -> float:
    """Convert litres to rupees at the given tariff."""
    return round(litres / 1000.0 * tariff_inr_per_kl, 2)


def _linear_slope(values: Sequence[float]) -> float:
    """Least-squares slope per step. Returns 0.0 for fewer than two points."""
    n = len(values)
    if n < 2:
        return 0.0
    mean_x = (n - 1) / 2.0
    mean_y = sum(values) / n
    num = sum((i - mean_x) * (v - mean_y) for i, v in enumerate(values))
    den = sum((i - mean_x) ** 2 for i in range(n))
    return num / den if den else 0.0


# --------------------------------------------------------------------------- #
# A1 / A2: forecast and its accuracy
# --------------------------------------------------------------------------- #


@dataclass
class DailyPoint:
    day: str
    litres: float


@dataclass
class ForecastPoint:
    day: str
    predicted_litres: float
    lower_litres: float
    upper_litres: float
    predicted_rupees: float


@dataclass
class ForecastResult:
    points: list[ForecastPoint]
    mape_pct: float
    method: str
    basis_days: int
    notes: list[str] = field(default_factory=list)


def _weekday_profile(history: Sequence[DailyPoint]) -> dict[int, float]:
    """Multiplier per weekday (0=Mon) relative to the overall daily mean.

    Returns an empty dict when there is not enough history for the profile to
    mean anything, so the caller can fall back honestly.
    """
    if len(history) < MIN_DAYS_FOR_PROFILE:
        return {}
    overall = statistics.fmean(p.litres for p in history)
    if overall <= 0:
        return {}
    buckets: dict[int, list[float]] = {}
    for p in history:
        wd = datetime.fromisoformat(p.day).weekday()
        buckets.setdefault(wd, []).append(p.litres)
    # A weekday seen once is noise, not a pattern.
    if any(len(v) < 2 for v in buckets.values()):
        return {}
    return {wd: statistics.fmean(v) / overall for wd, v in buckets.items()}


def _deseasonalised(history: Sequence[DailyPoint], profile: dict[int, float]) -> list[float]:
    """Daily totals with the day-of-week factor divided out.

    Fitting a straight line to a series with a strong 7-day cycle produces a
    slope that is an artefact of where the window starts. Dividing the weekday
    factor out first leaves a series whose slope means something.
    """
    if not profile:
        return [p.litres for p in history]
    out: list[float] = []
    for p in history:
        f = profile.get(datetime.fromisoformat(p.day).weekday(), 1.0) or 1.0
        out.append(p.litres / f)
    return out


def forecast_daily(
    history: Sequence[DailyPoint],
    horizon: int = 7,
    tariff_inr_per_kl: float = DEFAULT_TARIFF_INR_PER_KL,
) -> ForecastResult:
    """Forecast the next `horizon` days from daily totals.

    Model: day-of-week profile x trend, where the trend is fitted on the
    deseasonalised series so the weekly cycle cannot fake one. Band comes from
    the backtest residual spread. Falls back to a flat mean, and says so, when
    there is too little history to do better.
    """
    notes: list[str] = []
    if not history:
        return ForecastResult(points=[], mape_pct=0.0, method="none", basis_days=0,
                              notes=["no history"])

    ordered = sorted(history, key=lambda p: p.day)
    profile = _weekday_profile(ordered)
    if not profile:
        notes.append(
            f"flat mean: fewer than {MIN_DAYS_FOR_PROFILE} days with 2+ samples per weekday"
        )

    recent = ordered[-TREND_DAYS:]
    deseason = _deseasonalised(recent, profile)
    level = statistics.fmean(deseason)
    slope = _linear_slope(deseason)

    if level > 0:
        max_shift = 0.10 * level
        total_steps = len(recent) + horizon
        projected = slope * total_steps
        if abs(projected) > max_shift:
            slope = max_shift / total_steps if projected > 0 else -max_shift / total_steps
            notes.append("trend damped to a 10% maximum move across the horizon")

    mape = backtest_mape(ordered, tariff_inr_per_kl=tariff_inr_per_kl)
    spread = _residual_spread(ordered)
    band_pct = min(max(spread, BAND_FLOOR_PCT), BAND_CEIL_PCT) if spread else BAND_FLOOR_PCT

    last_day = datetime.fromisoformat(ordered[-1].day).date()
    points: list[ForecastPoint] = []
    for i in range(1, horizon + 1):
        d: date = last_day + timedelta(days=i)
        trended = level + slope * (len(recent) + i - 1)
        factor = profile.get(d.weekday(), 1.0)
        pred = max(0.0, trended * factor)
        points.append(
            ForecastPoint(
                day=d.isoformat(),
                predicted_litres=round(pred, 1),
                lower_litres=round(pred * (1 - band_pct / 100.0), 1),
                upper_litres=round(pred * (1 + band_pct / 100.0), 1),
                predicted_rupees=rupees(pred, tariff_inr_per_kl),
            )
        )

    method = "dow_profile_x_deseasonalised_trend" if profile else "flat_mean"
    return ForecastResult(
        points=points,
        mape_pct=mape,
        method=method,
        basis_days=len(ordered),
        notes=notes,
    )


def _predict_one(history: Sequence[DailyPoint], target: date) -> float | None:
    """Predict a single day using only history strictly before it."""
    if not history:
        return None
    profile = _weekday_profile(history)
    recent = history[-TREND_DAYS:]
    deseason = _deseasonalised(recent, profile)
    level = statistics.fmean(deseason)
    slope = _linear_slope(deseason)
    if level > 0:
        max_shift = 0.10 * level
        total_steps = len(recent) + 1
        projected = slope * total_steps
        if abs(projected) > max_shift:
            slope = max_shift / total_steps if projected > 0 else -max_shift / total_steps
    factor = profile.get(target.weekday(), 1.0)
    return max(0.0, (level + slope * len(recent)) * factor)


def backtest_mape(
    history: Sequence[DailyPoint],
    tariff_inr_per_kl: float = DEFAULT_TARIFF_INR_PER_KL,
) -> float:
    """Mean absolute percentage error over the last BACKTEST_DAYS.

    Each day is predicted from the history before it only, so the score is a
    real out-of-sample number and not a fit to the same days it scores.
    """
    if len(history) < MIN_DAYS_FOR_PROFILE + BACKTEST_DAYS:
        return 0.0
    ordered = sorted(history, key=lambda p: p.day)
    errors: list[float] = []
    for i in range(len(ordered) - BACKTEST_DAYS, len(ordered)):
        actual = ordered[i].litres
        pred = _predict_one(ordered[:i], datetime.fromisoformat(ordered[i].day).date())
        if pred is None or actual <= 0:
            continue
        errors.append(abs(pred - actual) / actual * 100.0)
    if not errors:
        return 0.0
    return round(statistics.fmean(errors), 1)


def _residual_spread(history: Sequence[DailyPoint]) -> float:
    """Mean absolute percentage residual over the backtest window, as a band."""
    if len(history) < MIN_DAYS_FOR_PROFILE + BACKTEST_DAYS:
        return 0.0
    ordered = sorted(history, key=lambda p: p.day)
    errs: list[float] = []
    for i in range(len(ordered) - BACKTEST_DAYS, len(ordered)):
        actual = ordered[i].litres
        pred = _predict_one(ordered[:i], datetime.fromisoformat(ordered[i].day).date())
        if pred is None or actual <= 0:
            continue
        errs.append(abs(pred - actual) / actual * 100.0)
    return round(statistics.fmean(errs), 1) if errs else 0.0


# --------------------------------------------------------------------------- #
# A3: recommendations, generated from the data
# --------------------------------------------------------------------------- #


@dataclass
class Recommendation:
    id: str
    category: str
    building_id: str
    title: str
    detail: str
    estimated_litres_saved_per_day: float
    estimated_rupees_saved_per_month: float
    priority: str


def night_use_recommendations(
    night_litres_per_building: dict[str, float],
    names: dict[str, str],
    occupancy: dict[str, int],
    types: dict[str, str] | None = None,
    tariff_inr_per_kl: float = DEFAULT_TARIFF_INR_PER_KL,
    threshold_pct: float = 25.0,
) -> list[Recommendation]:
    """Flag buildings whose night use per person is well above their peer group.

    Night use is the signal real utilities use: at 02:00-05:00 legitimate demand
    is near zero, so a sustained draw is water leaving the system.

    The comparison is made **within a building type**, not across the campus. A
    hostel legitimately draws water at 03:00 and an academic block legitimately
    does not, so a campus-wide average would flag every hostel every night and
    the recommendation would be noise. Peer groups are what make this signal
    usable.
    """
    if not night_litres_per_building:
        return []
    types = types or {}

    per_person = {
        bid: litres / max(occupancy.get(bid, 1), 1)
        for bid, litres in night_litres_per_building.items()
    }

    groups: dict[str, list[str]] = {}
    for bid in per_person:
        groups.setdefault(types.get(bid, "unknown"), []).append(bid)

    out: list[Recommendation] = []
    for group, members in groups.items():
        if len(members) < 2:
            continue
        group_mean = statistics.fmean(per_person[b] for b in members)
        if group_mean <= 0:
            continue
        for bid in members:
            pp = per_person[bid]
            excess_pct = (pp - group_mean) / group_mean * 100.0
            if excess_pct < threshold_pct:
                continue
            excess_litres = max(0.0, (pp - group_mean) * max(occupancy.get(bid, 1), 1))
            out.append(
                Recommendation(
                    id=f"REC-NIGHT-{bid}",
                    category="night_use",
                    building_id=bid,
                    title=f"Check flush valves in {names.get(bid, bid)}",
                    detail=(
                        f"{names.get(bid, bid)}'s night use is {excess_pct:.0f}% above the "
                        f"other {group} buildings. Night flow that high usually means a "
                        f"running flush valve or a tap left open."
                    ),
                    estimated_litres_saved_per_day=round(excess_litres, 1),
                    estimated_rupees_saved_per_month=rupees(excess_litres * 30, tariff_inr_per_kl),
                    priority="high" if excess_pct >= 50 else "medium",
                )
            )
    return out


def tank_schedule_recommendation(
    hourly_litres: dict[int, float],
    tariff_inr_per_kl: float = DEFAULT_TARIFF_INR_PER_KL,
) -> Recommendation | None:
    """Recommend shifting refill out of the peak hours, with the real peak share."""
    total = sum(hourly_litres.values())
    if total <= 0:
        return None
    peak_hours = (7, 8, 9, 10, 18, 19, 20)
    peak = sum(hourly_litres.get(h, 0.0) for h in peak_hours)
    peak_share = peak / total * 100.0
    if peak_share < 35.0:
        return None
    return Recommendation(
        id="REC-TANK-SCHEDULE",
        category="tank_schedule",
        building_id="campus",
        title="Shift tank refill to off-peak hours",
        detail=(
            f"{peak_share:.0f}% of daily demand falls in the morning and evening peaks. "
            f"Filling tanks between 23:00 and 05:00 moves pump load off the peak without "
            f"using any less water."
        ),
        estimated_litres_saved_per_day=0.0,
        estimated_rupees_saved_per_month=0.0,
        priority="medium",
    )


def top_consumer_recommendation(
    daily_litres_per_building: dict[str, float],
    names: dict[str, str],
    occupancy: dict[str, int],
    types: dict[str, str] | None = None,
    tariff_inr_per_kl: float = DEFAULT_TARIFF_INR_PER_KL,
    threshold_pct: float = 30.0,
) -> Recommendation | None:
    """Flag a building using well above its peers per person, by day.

    Compared within type, for the same reason as the night rule: a canteen
    serving meals is not over-using water relative to a hostel.
    """
    if not daily_litres_per_building:
        return None
    types = types or {}
    per_person = {
        bid: litres / max(occupancy.get(bid, 1), 1)
        for bid, litres in daily_litres_per_building.items()
    }

    groups: dict[str, list[str]] = {}
    for bid in per_person:
        groups.setdefault(types.get(bid, "unknown"), []).append(bid)

    best: tuple[float, str, float] | None = None
    for group, members in groups.items():
        if len(members) < 2:
            continue
        norm = statistics.fmean(per_person[b] for b in members)
        if norm <= 0:
            continue
        for bid in members:
            excess_pct = (per_person[bid] - norm) / norm * 100.0
            if excess_pct < threshold_pct:
                continue
            if best is None or excess_pct > best[0]:
                best = (excess_pct, bid, norm)

    if best is None:
        return None
    excess_pct, bid, norm = best
    excess_litres = max(0.0, (per_person[bid] - norm) * max(occupancy.get(bid, 1), 1))
    group = types.get(bid, "unknown")
    return Recommendation(
        id=f"REC-CONSUMER-{bid}",
        category="high_consumption",
        building_id=bid,
        title=f"{names.get(bid, bid)} uses the most water per person",
        detail=(
            f"{names.get(bid, bid)} uses {excess_pct:.0f}% more per person than the other "
            f"{group} buildings. Worth checking for a leak on its branch before assuming "
            f"it is habit."
        ),
        estimated_litres_saved_per_day=round(excess_litres, 1),
        estimated_rupees_saved_per_month=rupees(excess_litres * 30, tariff_inr_per_kl),
        priority="high" if excess_pct >= 60 else "medium",
    )


def alert_recommendation(
    open_alerts: Iterable[dict[str, Any]],
    names: dict[str, str],
) -> Recommendation | None:
    """Turn the largest open water alert into a fix-first recommendation."""
    water = [
        a for a in open_alerts
        if a.get("type") not in ("sensor_fault",) and a.get("status") != "resolved"
    ]
    if not water:
        return None
    worst = max(water, key=lambda a: float(a.get("litres_lost") or 0.0))
    litres = float(worst.get("litres_lost") or 0.0)
    loc = str(worst.get("location") or "unknown")
    category = "waste" if worst.get("type") == "tap_left_open" else "active_leak"
    return Recommendation(
        id=f"REC-ALERT-{worst.get('id', 'open')}",
        category=category,
        building_id=loc,
        title=f"Fix the {worst.get('type', 'leak')} at {loc} first",
        detail=(
            f"This is the largest open loss right now: {litres:.0f} L so far. "
            f"Every other recommendation is worth less until this one is closed."
        ),
        estimated_litres_saved_per_day=round(litres, 1),
        estimated_rupees_saved_per_month=rupees(litres * 30),
        priority="high",
    )


def build_recommendations(
    *,
    night_litres_per_building: dict[str, float] | None = None,
    daily_litres_per_building: dict[str, float] | None = None,
    hourly_litres: dict[int, float] | None = None,
    open_alerts: Iterable[dict[str, Any]] | None = None,
    supply_allocation: dict[str, dict[str, float]] | None = None,
    names: dict[str, str] | None = None,
    occupancy: dict[str, int] | None = None,
    types: dict[str, str] | None = None,
    tariff_inr_per_kl: float = DEFAULT_TARIFF_INR_PER_KL,
    limit: int = 6,
) -> list[Recommendation]:
    """Assemble the recommendation list from whatever data is available."""
    names = names or {}
    occupancy = occupancy or {}
    out: list[Recommendation] = []

    active = alert_recommendation(open_alerts or [], names)
    if active:
        out.append(active)
    if night_litres_per_building:
        out.extend(
            night_use_recommendations(
                night_litres_per_building, names, occupancy, types, tariff_inr_per_kl
            )
        )
    if daily_litres_per_building:
        top = top_consumer_recommendation(
            daily_litres_per_building, names, occupancy, types, tariff_inr_per_kl
        )
        if top:
            out.append(top)
    if hourly_litres:
        sched = tank_schedule_recommendation(hourly_litres, tariff_inr_per_kl)
        if sched:
            out.append(sched)
    if supply_allocation:
        fair = fair_supply_recommendation(supply_allocation, names)
        if fair:
            out.append(fair)

    order = {"high": 0, "medium": 1, "low": 2}
    out.sort(key=lambda r: (order.get(r.priority, 3), -r.estimated_litres_saved_per_day))
    return out[:limit]


def fair_supply_recommendation(
    allocation: dict[str, dict[str, float]],
    names: dict[str, str],
    threshold: float = 0.8,
) -> Recommendation | None:
    """Recommend switching to fair mode when a tail-end building is being starved."""
    starved = [
        (bid, row["tail_end_index"])
        for bid, row in allocation.items()
        if row.get("tail_end_index", 1.0) < threshold
    ]
    if not starved:
        return None
    starved.sort(key=lambda kv: kv[1])
    worst_bid, worst_idx = starved[0]
    return Recommendation(
        id="REC-FAIR-SUPPLY",
        category="fair_supply",
        building_id=worst_bid,
        title=f"{names.get(worst_bid, worst_bid)} is at the end of the line",
        detail=(
            f"{names.get(worst_bid, worst_bid)} received {worst_idx * 100:.0f}% of what it "
            f"needed while buildings upstream were served in full. Sharing the available "
            f"supply per person evens this out without using more water."
        ),
        estimated_litres_saved_per_day=0.0,
        estimated_rupees_saved_per_month=0.0,
        priority="high",
    )


# --------------------------------------------------------------------------- #
# A6: water saving score
# --------------------------------------------------------------------------- #


def saving_score(
    *,
    litres_lost_today: float,
    daily_demand_litres: float,
    night_use_excess_litres: float,
) -> dict[str, float]:
    """A 0-100 score for one building or the campus.

    Two deductions, both from measured numbers:
      - loss as a share of demand (a leak is pure waste)
      - night excess as a share of night use (habit waste)
    """
    if daily_demand_litres <= 0:
        return {"score": 100.0, "loss_component": 0.0, "habit_component": 0.0}
    loss_pct = min(100.0, litres_lost_today / daily_demand_litres * 100.0)
    habit_pct = min(
        100.0, night_use_excess_litres / max(daily_demand_litres * 0.1, 1.0) * 100.0
    )
    loss_component = loss_pct * 0.7
    habit_component = habit_pct * 0.3
    score = max(0.0, 100.0 - loss_component - habit_component)
    return {
        "score": round(score, 1),
        "loss_component": round(loss_component, 1),
        "habit_component": round(habit_component, 1),
    }


# --------------------------------------------------------------------------- #
# A5: fair supply
# --------------------------------------------------------------------------- #


def fair_supply(
    needs_lpm: dict[str, float],
    occupancy: dict[str, int],
    available_lpm: float,
    fair: bool = True,
) -> dict[str, dict[str, float]]:
    """Split a limited supply across buildings.

    Fair mode gives every person the same share, so a building gets supply in
    proportion to its occupancy, and the tail-end index is the fraction of what
    it needed that it actually received. Unfair mode is first-come-first-served
    by zone order, which is what an unmanaged network does and what starves the
    buildings at the end of the line.
    """
    ids = list(needs_lpm.keys())
    total_need = sum(max(v, 0.0) for v in needs_lpm.values())
    if total_need <= 0:
        return {bid: {"needed_lpm": 0.0, "delivered_lpm": 0.0, "tail_end_index": 1.0} for bid in ids}

    out: dict[str, dict[str, float]] = {}
    if available_lpm >= total_need:
        for bid in ids:
            need = max(needs_lpm[bid], 0.0)
            out[bid] = {"needed_lpm": round(need, 2), "delivered_lpm": round(need, 2),
                        "tail_end_index": 1.0}
        return out

    if fair:
        total_people = sum(max(occupancy.get(bid, 1), 1) for bid in ids)
        per_person = available_lpm / max(total_people, 1)
        for bid in ids:
            need = max(needs_lpm[bid], 0.0)
            share = per_person * max(occupancy.get(bid, 1), 1)
            delivered = min(need, share)
            out[bid] = {
                "needed_lpm": round(need, 2),
                "delivered_lpm": round(delivered, 2),
                "tail_end_index": round(delivered / need, 3) if need > 0 else 1.0,
            }
        return out

    remaining = available_lpm
    for bid in ids:
        need = max(needs_lpm[bid], 0.0)
        delivered = min(need, remaining)
        remaining = max(0.0, remaining - delivered)
        out[bid] = {
            "needed_lpm": round(need, 2),
            "delivered_lpm": round(delivered, 2),
            "tail_end_index": round(delivered / need, 3) if need > 0 else 1.0,
        }
    return out
