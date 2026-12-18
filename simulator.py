"""
PS03 - Smart Water Management and Leakage Detection System
Simulator + detector. Pure standard library: python3 simulator.py

Two references, on purpose:
  1. adaptive norm - median of the same hour on the same day type (weekday or
     weekend) over recent matching days. Removes the daily and weekly rhythm.
  2. fixed commissioning baseline - the first seven clean days. A leak running
     for weeks slowly becomes part of the adaptive norm; this catches it.

Units are litres per hour (L/h) everywhere. No other unit appears in this project.
"""

import csv, json, math, random, statistics
from datetime import datetime, timedelta

random.seed(7)

DAYS = 30
CLEAN_DAYS = 7
START = datetime(2026, 11, 18, 0, 0, 0)

BUILDINGS = [
    {"id": "BLD-A", "name": "Hostel Block A", "occupancy": 120, "tank_l": 5000, "kind": "residential"},
    {"id": "BLD-B", "name": "Hostel Block B", "occupancy": 95,  "tank_l": 5000, "kind": "residential"},
    {"id": "BLD-C", "name": "Academic Block", "occupancy": 300, "tank_l": 8000, "kind": "academic"},
    {"id": "BLD-D", "name": "Admin Block",    "occupancy": 60,  "tank_l": 3000, "kind": "academic"},
    {"id": "BLD-E", "name": "Canteen",        "occupancy": 150, "tank_l": 4000, "kind": "canteen"},
    {"id": "BLD-F", "name": "Workshop",       "occupancy": 40,  "tank_l": 2500, "kind": "workshop"},
]

FAULTS = [
    ("BLD-C", 10,  2, 36, "leak"),
    ("BLD-C", 22,  2, 30, "leak"),
    ("BLD-B", 25,  1,  8, "leak"),
    ("BLD-F", 16,  3, 20, "leak"),
    ("BLD-A", 28,  2, 40, "leak_slow"),
    ("BLD-E", 20, 19,  3, "burst"),
    ("BLD-A", 13, 18,  2, "burst"),
    ("BLD-D", 24, 12,  2, "burst"),
    ("BLD-D",  8,  3,  5, "overflow"),
    ("BLD-B", 19,  3,  5, "overflow"),
    ("BLD-F", 27,  3,  5, "overflow"),
]

DECOYS = [
    ("BLD-E", 15, 22, 2, "wash_cycle"),
    ("BLD-C", 18, 10, 4, "exam_week"),
]

PEAKS = {
    "residential": [(7, 3.0), (13, 2.0), (20, 3.4)],
    "academic":    [(10, 3.2), (14, 2.8), (16, 2.0)],
    "canteen":     [(8, 2.0), (13, 4.0), (20, 3.0)],
    "workshop":    [(9, 2.4), (15, 2.2), (18, 1.6)],
}


def diurnal(hour, kind):
    v = 0.08
    for centre, height in PEAKS[kind]:
        v += height * math.exp(-((hour - centre) ** 2) / 3.0)
    return v


def base_demand(b):
    return b["occupancy"] * 0.9


def generate():
    rows = []
    index = {}
    for bid, day, hour, dur, atype in FAULTS + DECOYS:
        index.setdefault(bid, []).append((day * 24 + hour, dur, atype))

    for b in BUILDINGS:
        base = base_demand(b)
        tank = b["tank_l"] * 0.75
        events = index.get(b["id"], [])

        for h in range(DAYS * 24):
            t = START + timedelta(hours=h)
            weekday = t.weekday() < 5
            wk = 1.0 if weekday else (0.30 if b["kind"] == "academic" else 1.15)

            demand = base * diurnal(t.hour, b["kind"]) * wk
            flow = max(0.0, random.gauss(demand, demand * 0.05 + 0.3))
            stuck = False
            label = ""

            for start, dur, atype in events:
                if not (start <= h < start + dur):
                    continue
                label = atype
                if atype == "leak":
                    flow += base * 0.35
                elif atype == "leak_slow":
                    flow += base * 0.30
                elif atype == "burst":
                    flow += base * 5.0
                elif atype == "overflow":
                    stuck = True
                elif atype == "wash_cycle":
                    flow += base * 0.9
                elif atype == "exam_week":
                    flow += base * 0.45
                break

            if stuck:
                inflow = b["tank_l"] * 0.6          # inlet stuck open
            elif 2 <= t.hour <= 5:
                inflow = base * 3.2                 # nightly fill, sized to the day's use
            elif tank < 0.12 * b["tank_l"]:
                inflow = base * 2.0                 # float valve tops up a low tank
            else:
                inflow = 0.0
            tank = min(b["tank_l"], max(0.0, tank + inflow - flow))

            rows.append({
                "timestamp": t.isoformat(),
                "building_id": b["id"],
                "building_name": b["name"],
                "flow_lph": round(flow, 2),
                "tank_level_pct": round(100.0 * tank / b["tank_l"], 2),
                "hour": t.hour,
                "weekday": int(weekday),
                "planted_anomaly": label,
            })
    return rows


def adaptive_norm(series, i, lookback_days=14, samples=4):
    vals, k = [], 1
    while k <= lookback_days and len(vals) < samples:
        j = i - k * 24
        if j < 0:
            break
        if series[j]["weekday"] == series[i]["weekday"]:
            vals.append(series[j]["flow_lph"])
        k += 1
    return statistics.median(vals) if vals else None


def commissioning_baseline(series):
    buckets = {}
    for r in series[: CLEAN_DAYS * 24]:
        buckets.setdefault((r["weekday"], r["hour"]), []).append(r["flow_lph"])
    return {k: statistics.median(v) for k, v in buckets.items()}


def detect(rows):
    alerts = []
    by_building = {}
    for r in rows:
        by_building.setdefault(r["building_id"], []).append(r)
    base_of = {b["id"]: base_demand(b) for b in BUILDINGS}

    for bid, series in by_building.items():
        base = base_of[bid]
        fixed = commissioning_baseline(series)
        norm = [adaptive_norm(series, i) for i in range(len(series))]

        exp = []
        for i, r in enumerate(series):
            a, f = norm[i], fixed.get((r["weekday"], r["hour"]))
            if a is None:
                exp.append(f)
            elif f is None:
                exp.append(a)
            else:
                exp.append(min(a, f))
        start = CLEAN_DAYS * 24

        i = start
        burst_runs = set()
        while i < len(series):
            if exp[i] is None or series[i]["flow_lph"] <= exp[i] + 2.0 * base:
                i += 1
                continue
            j = i
            while j < len(series) and exp[j] is not None and series[j]["flow_lph"] > exp[j] + 2.0 * base:
                j += 1
            peak = max(s["flow_lph"] for s in series[i:j])
            alerts.append({
                "building_id": bid, "building_name": series[i]["building_name"],
                "start": series[i]["timestamp"], "hours": j - i,
                "type": "BURST", "severity": "critical",
                "detail": f"Flow peaked at {peak:.0f} L/h, {peak / max(exp[i], 1e-6):.1f}x the same-hour norm "
                          f"for {j-i}h - suspected pipe burst",
            })
            burst_runs.update(range(i, j))
            i = j

        i = start
        while i < len(series):
            if i in burst_runs or exp[i] is None or not (1 <= series[i]["hour"] <= 5) \
                    or series[i]["flow_lph"] <= exp[i] + 0.25 * base:
                i += 1
                continue
            j = i
            while j < len(series) and j not in burst_runs and exp[j] is not None \
                    and 1 <= series[j]["hour"] <= 5 and series[j]["flow_lph"] > exp[j] + 0.25 * base:
                j += 1
            if j - i >= 3:
                excess = statistics.mean([series[k]["flow_lph"] - exp[k] for k in range(i, j)])
                alerts.append({
                    "building_id": bid, "building_name": series[i]["building_name"],
                    "start": series[i]["timestamp"], "hours": j - i,
                    "type": "LEAK", "severity": "high",
                    "detail": f"Overnight draw {excess:.0f} L/h above the norm for {j-i}h "
                              f"- water leaving the system while nobody uses it",
                })
            i = j

        run = 0
        for idx, r in enumerate(series):
            if idx < start:            # same warm-up as the flow rules
                run = 0
                continue
            if r["tank_level_pct"] >= 99.0:
                run += 1
                if run == 2:
                    alerts.append({
                        "building_id": bid, "building_name": r["building_name"],
                        "start": r["timestamp"], "hours": 1,
                        "type": "TANK_OVERFLOW", "severity": "medium",
                        "detail": "Tank at capacity with the inlet still open - water going straight to waste",
                    })
            else:
                run = 0
    return alerts


def forecast(rows, building_id, days_ahead=7):
    series = [r for r in rows if r["building_id"] == building_id]
    prof = {}
    for r in series:
        prof.setdefault((r["weekday"], r["hour"]), []).append(r["flow_lph"])
    out, last = [], datetime.fromisoformat(series[-1]["timestamp"])
    for d in range(1, days_ahead + 1):
        t = last + timedelta(days=d)
        total = sum(statistics.mean(prof.get((int(t.weekday() < 5), h), [0.0])) for h in range(24))
        out.append({"date": t.date().isoformat(), "forecast_litres": round(total, 1)})
    return out


def main():
    rows = generate()
    alerts = detect(rows)

    with open("readings.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open("alerts.json", "w") as f:
        json.dump(alerts, f, indent=2)

    faults = {}
    for r in rows:
        if r["planted_anomaly"] in ("leak", "leak_slow", "burst", "overflow"):
            faults.setdefault((r["building_id"], r["planted_anomaly"], r["timestamp"]), []).append(r)

    # group consecutive hours of the same fault together
    grouped = {}
    for (bid, atype, ts), rs in faults.items():
        grouped.setdefault((bid, atype), []).append(rs)
    episodes = []
    for (bid, atype), runs in grouped.items():
        runs.sort(key=lambda rs: rs[0]["timestamp"])
        cur = []
        for rs in runs:
            if cur and (datetime.fromisoformat(rs[0]["timestamp"]) -
                        datetime.fromisoformat(cur[-1][-1]["timestamp"])).total_seconds() > 3600:
                episodes.append((bid, atype, cur))
                cur = []
            cur.append(rs)
        if cur:
            episodes.append((bid, atype, cur))

    want = {"leak": {"LEAK"}, "leak_slow": {"LEAK"}, "burst": {"BURST"}, "overflow": {"TANK_OVERFLOW"}}
    print(f"rows={len(rows)}  alerts={len(alerts)}\n")
    print(f"PLANTED FAULTS ({len(episodes)} episodes)")
    caught = 0
    for bid, atype, runs in sorted(episodes, key=lambda e: e[2][0][0]["timestamp"]):
        first = runs[0][0]
        hours = sum(len(r) for r in runs)
        hit = [a for a in alerts if a["building_id"] == bid and a["type"] in want[atype]
               and abs((datetime.fromisoformat(a["start"]) -
                        datetime.fromisoformat(first["timestamp"])).total_seconds()) < 40 * 3600]
        if hit:
            caught += 1
        print(f"  {bid} {atype:9s} {first['timestamp'][:16]} {hours:3d}h -> "
              f"{'CAUGHT' if hit else 'MISSED'}" + (f" ({hit[0]['type']}, {hit[0]['hours']}h)" if hit else ""))
    print(f"  score: {caught}/{len(episodes)} caught\n")

    silent = 0
    for bid, day, hour, dur, atype in DECOYS:
        t = START + timedelta(days=day, hours=hour)
        window = [a for a in alerts if a["building_id"] == bid
                  and abs((datetime.fromisoformat(a["start"]) - t).total_seconds()) < dur * 3600]
        if window:
            print(f"  decoy {bid} {atype:11s} {t.isoformat()[:16]} -> ALERTED as {window[0]['type']} (false positive)")
        else:
            silent += 1
            print(f"  decoy {bid} {atype:11s} {t.isoformat()[:16]} -> correctly silent")
    print(f"  decoys: {silent}/{len(DECOYS)} correctly silent\n")

    matched = 0
    for a in alerts:
        t = datetime.fromisoformat(a["start"])
        if any(a["building_id"] == bid and a["type"] in want[atype]
               and any(abs((t - datetime.fromisoformat(rs[0]["timestamp"])).total_seconds()) < 40 * 3600
                       for rs in runs)
               for bid, atype, runs in episodes):
            matched += 1
    print(f"  false positives (alerts not on a planted fault): {len(alerts) - matched} of {len(alerts)}")

    print("\nforecast, next 7 days, BLD-C:")
    for row in forecast(rows, "BLD-C"):
        print(f"  {row['date']}  {row['forecast_litres']:,.0f} L")


if __name__ == "__main__":
    main()
