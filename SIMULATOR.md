# Simulator and detector

`python3 simulator.py` runs in under a second with no pip install. Pure standard library.

Outputs `readings.csv` and `alerts.json`, then prints the scored summary.

Units are **litres per hour (L/h)** everywhere. No other unit appears in this project.

## What it generates

30 days x 24 hours x 6 buildings = 4320 readings. Each building has its own occupancy and usage shape: two hostels, two academic blocks, a canteen and a workshop. Flow follows a diurnal curve with morning and evening peaks, plus a weekday/weekend factor. The tank fills overnight at a rate sized to the day's use, with a float valve that tops up a low tank, and is capped at 100%.

Planted into that data:

- **11 fault episodes** - 5 leaks (one 40 hours long), 3 bursts, 3 tank overflows
- **2 decoys** - a late canteen wash cycle and an exam week. Both are real extra use, not faults. The detector must stay silent on them, otherwise "zero false positives" means nothing.

## How the detector works

Two references per hour, and the stricter one wins:

1. **Adaptive norm** - median of the same hour on the same day type (weekday or weekend) over the previous 14 days. Matching day type matters: a Saturday is not a quiet Friday.
2. **Fixed commissioning baseline** - median flow per (day type, hour) over the first 7 clean days. A leak running for weeks slowly becomes part of the adaptive norm; this baseline does not drift, so it keeps a long leak visible.

No alert fires in the first 7 days, for any rule. That window is what the baseline is built from.

| Type | Rule |
|---|---|
| `BURST` | Flow more than 2x base demand above the reference, any hour. Checked first. |
| `LEAK` | 01:00-05:00, more than 25% of base demand above the reference, 3+ consecutive hours, excluding hours already inside a burst |
| `TANK_OVERFLOW` | Tank at 99%+ for 2+ consecutive hours |

Minimum night flow is the method real water utilities use: at night legitimate demand is near zero, so any sustained draw is water leaving the system.

## Current score

```
11/11 fault episodes caught
2/2 decoys correctly silent
0 false positives out of 14 alerts
```

That score line is the one to show judges. It is measured, not claimed.

## Wiring it into the app

`generate()` returns plain dicts, so seed them straight into SQLite. `detect()` returns alerts.

For the live demo, the inject endpoint appends a fault at the simulated clock's hour, re-runs `detect()` on the tail, writes the new alerts and returns them in its own response. The UI renders those immediately. A leak can only be detected between 01:00 and 05:00, so the dashboard also needs a **Jump to 02:00** control or the leak demo will not fire during a midday session.

## Honest limits

- The data is simulated. The detector is not tuned on real meter data.
- Hourly readings are coarse. A ten-minute burst or a tap left running for twenty minutes averages away.
- Flow alone cannot separate a leak from genuine extra use. Pressure data would.
- The two-reference design keeps a long leak visible, but a leak that grows over months would still slowly pollute the fixed baseline once the commissioning week is far behind.
- No seasonality beyond weekday and weekend.
