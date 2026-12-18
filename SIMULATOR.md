# PS03 - water simulator + leak detector

`python3 simulator.py` - no pip install, pure standard library. Runs in under a second.

Outputs:
- `readings.csv` - 30 days x 24 h x 6 buildings = 4320 rows. Columns: timestamp, building_id, building_name, flow_lph, tank_level_pct, hour, weekday, planted_anomaly (truth label, drop this before feeding the detector in production).
- `alerts.json` - what the detector found.

## How the detector works

For every hour it compares the meter reading with the **median of the same hour on each of the previous 7 days**. That removes the daily rhythm (morning and evening peaks) and the weekly rhythm (weekends), so what is left is genuinely unusual.

Then three rules:

| Signal | Rule | Why it is defensible |
|---|---|---|
| **LEAK** | Between 01:00 and 05:00 the flow sits more than 25% of the building's base demand above its 7-day norm, for 3+ consecutive hours | Minimum night flow is the method real water utilities use: at night legitimate demand is near zero, so any sustained draw is water leaving the system |
| **BURST** | Flow more than 2x base demand above the 7-day norm, any hour | A burst is a step change, not a drift |
| **TANK_OVERFLOW** | Tank level at 99%+ for 2+ hours | Inlet still open while full |

Run it and you should see 4 planted anomalies caught and 0 false positives on the four clean buildings. That score line at the end of the output is worth showing judges - it says the detector was measured, not just claimed.

## Wiring it into the API

`generate()` returns plain dicts, so seed them straight into SQLite:

```python
from simulator import generate, detect
rows = generate()
alerts = detect(rows)
```

For the live demo, add an endpoint that appends an anomaly to the last N hours and re-runs `detect()` on the tail, so the dashboard shows a new alert within seconds of the button press. That live injection is the moment that wins the room - not a slide.

## Honest limits to say out loud if a judge asks

- The data is simulated. The detector is not tuned on real meter data.
- 7-day norm means a leak that starts slowly and builds over weeks can hide inside the baseline. A real deployment would keep a longer reference period.
- Pressure data would separate a leak from genuine extra use; we only have flow.
- No seasonality beyond weekday/weekend.
