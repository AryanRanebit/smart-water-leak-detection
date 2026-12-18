"""
PS03 - Smart Water Management and Leakage Detection System
Simulator + detector. Pure standard library: python3 simulator.py

Writes readings.csv and alerts.json, prints a scored summary.

How detection works: for every hour, compare the meter reading with the median
of the SAME hour on each of the previous 7 days. That removes the daily and
weekly rhythm, so what is left is genuinely unusual. Leaks are then found in the
quiet overnight window, bursts as large positive residuals, and overflow from
the tank level itself.
"""

import csv, json, math, random, statistics
from datetime import datetime, timedelta

random.seed(7)

DAYS = 30
WARMUP_H = 24 * 7
START = datetime(2026, 11, 18, 0, 0, 0)

BUILDINGS = [
    {"id": "BLD-A", "name": "Hostel Block A", "occupancy": 120, "tank_l": 5000, "kind": "residential"},
    {"id": "BLD-B", "name": "Hostel Block B", "occupancy": 95,  "tank_l": 5000, "kind": "residential"},
    {"id": "BLD-C", "name": "Academic Block", "occupancy": 300, "tank_l": 8000, "kind": "academic"},
    {"id": "BLD-D", "name": "Admin Block",    "occupancy": 60,  "tank_l": 3000, "kind": "academic"},
    {"id": "BLD-E", "name": "Canteen",        "occupancy": 150, "tank_l": 4000, "kind": "canteen"},
    {"id": "BLD-F", "name": "Workshop",       "occupancy": 40,  "tank_l": 2500, "kind": "workshop"},
]

# building, day, start hour, duration (h), type
PLANTED = [
    ("BLD-C", 12,  2, 36, "leak"),
    ("BLD-E", 20, 19,  3, "burst"),
    ("BLD-B", 25,  1,  8, "leak"),
    ("BLD-D",  8,  3,  3, "overflow"),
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


def generate():
    rows = []
    planted_at = {bid: (day * 24 + hour, dur, atype) for bid, day, hour, dur, atype in PLANTED}

    for b in BUILDINGS:
        base = b["occupancy"] * 0.9
        tank = b["tank_l"] * 0.75
        p = planted_at.get(b["id"])

        for h in range(DAYS * 24):
            t = START + timedelta(hours=h)
            weekday = t.weekday() < 5
            wk = 1.0 if weekday else (0.30 if b["kind"] == "academic" else 1.15)

            demand = base * diurnal(t.hour, b["kind"]) * wk
            flow = max(0.0, random.gauss(demand, demand * 0.05 + 0.3))
            stuck = False
            anomaly = ""

            if p and p[0] <= h < p[0] + p[1]:
                _, dur, atype = p
                anomaly = atype
                if atype == "leak":
                    flow += base * 0.35
                elif atype == "burst":
                    flow += base * 5.0
                elif atype == "overflow":
                    stuck = True

            inflow = base * 2.4 if 3 <= t.hour <= 5 else 0.0
            if stuck:
                inflow = b["tank_l"] * 0.6
            tank = min(b["tank_l"], max(0.0, tank + inflow - flow))

            rows.append({
                "timestamp": t.isoformat(),
                "building_id": b["id"],
                "building_name": b["name"],
                "flow_lph": round(flow, 2),
                "tank_level_pct": round(100.0 * tank / b["tank_l"], 2),
                "hour": t.hour,
                "weekday": int(weekday),
                "planted_anomaly": anomaly,
            })
    return rows


# ------------------------------------------------------------------ detector

def same_hour_norm(series, i):
    vals = [series[i - k * 24]["flow_lph"] for k in range(1, 8) if i - k * 24 >= 0]
    return statistics.median(vals) if vals else None


def detect(rows):
    alerts = []
    by_building = {}
    for r in rows:
        by_building.setdefault(r["building_id"], []).append(r)
    base_of = {b["id"]: b["occupancy"] * 0.9 for b in BUILDINGS}

    for bid, series in by_building.items():
        base = base_of[bid]
        norm = [same_hour_norm(series, i) for i in range(len(series))]
        resid = [None if norm[i] is None else series[i]["flow_lph"] - norm[i] for i in range(len(series))]

        # ---- LEAK: unexplained draw overnight
        i = WARMUP_H
        while i < len(series):
            if resid[i] is None or not (1 <= series[i]["hour"] <= 5) or resid[i] <= 0.25 * base:
                i += 1
                continue
            j = i
            while j < len(series) and resid[j] is not None and 1 <= series[j]["hour"] <= 5 and resid[j] > 0.25 * base:
                j += 1
            if j - i >= 3:
                seg = series[i:j]
                excess = statistics.mean([resid[k] for k in range(i, j)])
                alerts.append({
                    "building_id": bid, "building_name": seg[0]["building_name"],
                    "start": seg[0]["timestamp"], "hours": j - i,
                    "type": "LEAK", "severity": "high",
                    "detail": f"Overnight draw {excess:.0f} L/h above the 7-day norm for {j-i}h "
                              f"- water leaving the system while nobody uses it",
                })
            i = j

        # ---- BURST: large positive residual at any hour
        i = WARMUP_H
        while i < len(series):
            if resid[i] is None or resid[i] <= 2.0 * base:
                i += 1
                continue
            j = i
            while j < len(series) and resid[j] is not None and resid[j] > 2.0 * base:
                j += 1
            seg = series[i:j]
            peak = max(s["flow_lph"] for s in seg)
            alerts.append({
                "building_id": bid, "building_name": seg[0]["building_name"],
                "start": seg[0]["timestamp"], "hours": j - i,
                "type": "BURST", "severity": "critical",
                "detail": f"Flow peaked at {peak:.0f} L/h, {peak / max(norm[i], 1e-6):.1f}x the same-hour norm "
                          f"for {j-i}h - suspected pipe burst",
            })
            i = j

        # ---- TANK OVERFLOW
        run = 0
        for r in series:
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
        w.writeheader(); w.writerows(rows)
    with open("alerts.json", "w") as f:
        json.dump(alerts, f, indent=2)

    planted = {}
    for r in rows:
        if r["planted_anomaly"]:
            planted.setdefault((r["building_id"], r["planted_anomaly"]), []).append(r)

    print(f"rows={len(rows)}  alerts={len(alerts)}\n")
    print("planted anomaly -> caught?")
    want = {"leak": {"LEAK"}, "burst": {"BURST"}, "overflow": {"TANK_OVERFLOW"}}
    for (bid, atype), rs in sorted(planted.items()):
        hit = [a for a in alerts if a["building_id"] == bid and a["type"] in want[atype]]
        print(f"  {bid} {atype:9s} {len(rs):3d}h planted -> {len(hit)} alert(s)  {'CAUGHT' if hit else 'MISSED'}")
        for a in hit[:2]:
            print(f"        {a['start']}  {a['detail'][:90]}")

    clean = {b['id'] for b in BUILDINGS} - {p[0] for p in PLANTED}
    fp = [a for a in alerts if a["building_id"] in clean]
    print(f"\nfalse positives on the clean buildings: {len(fp)}")
    for a in fp[:5]:
        print(f"        {a['building_id']} {a['type']} {a['start']} ({a['hours']}h)")

    print("\nforecast, next 7 days, BLD-C:")
    for row in forecast(rows, "BLD-C"):
        print(f"  {row['date']}  {row['forecast_litres']:,.0f} L")


if __name__ == "__main__":
    main()
