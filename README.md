# AquaTwin — Smart Water Digital Twin and Leak Detection

Srujan 2026 Grand Finale · Problem Statement PS03 · Team Sticky Notes.

A software-only simulation of a campus water network: 6 buildings across 2 zones, rooftop tanks, 8 isolation valves, 1 booster pump, and 27 virtual sensors (`YF-B5` flow, `JSN-SR04T` ultrasonic level, and analog pressure transducers) with 30 days of seeded history running live at 5-minute ticks. No physical sensors are used.

## Quick Start

Start the backend and frontend in two terminals:

1. **Backend** (FastAPI + in-process simulator, detectors, and SQLite store):
```bash
uvicorn backend.app:app --reload
```

2. **Frontend** (React + Vite + TypeScript dashboard and 3D views):
```bash
npm run dev --prefix frontend
```

Open `http://localhost:5173`. To rebuild the 30-day SQLite database (`data/water.db`, `233,280` rows) from scratch:

```bash
python backend/seed.py
```

## Architecture

```
┌────────────────────────── backend (Python 3.13) ──────────────────────────┐
│  simulator.py  ──(5-min tick)──►  detectors.py  ──►  actions.py (R1-R5)   │
│       ▲                                │                                  │
│       │ inject / valves / clock        ▼                                  │
│  FastAPI (app.py: REST + 10 Hz /ws/live)  ◄──►  SQLite (data/water.db)    │
└────────────────────────────────────┬──────────────────────────────────────┘
                                     │ JSON (<= 10 frames/sec)
┌────────────────────────────────────▼──────────────────────────────────────┐
│  frontend (React + Vite + TypeScript + Tailwind + Recharts + R3F)         │
│  - 2D Dashboard (building cards, alert feed, why-it-fired chart, trends)  │
│  - 3D Views (Campus World, Hardware Close-up, Data Journey)               │
│  - Chaos Panel (6 fault injectors, 1x/12x/60x clock, Jump to 02:00, Reset)│
└───────────────────────────────────────────────────────────────────────────┘
```

## Detection Method

Each sensor maintains a clean baseline: the median of the same 5-minute time slot over the last 4 days of the same day type (weekday vs weekend), excluding periods with active alerts so a long leak never becomes the new normal.

- **Sensor fault separation (D7)**: checks 3-tick dropouts, out-of-range values, and 12-tick flatlines while nearby meters change. Faulted sensors are flagged as `info` and excluded from water rules so a broken sensor is never reported as a leak.
- **Trunk & zone water balance (D1a)**: checks `M0 - (Z1 + Z2)` and `Z# - sum(B#)` per tick (`> max(3% upstream, 5 L/min)` for 3 ticks) to locate leaks to `T1`, `ZA`, or `ZB`.
- **Building 6-hour balance (D1b)**: integrates `sum(B#) - sum(C#) - deltaTank(6h)` over a rolling 6-hour window (`> max(5% inflow, 200 L)`) so ultrasonic level noise never triggers per-tick false alarms.
- **Pipe burst (D2) + auto-close (R1)**: flags `flow > 2x baseline` with a sudden pressure drop (`> 0.70 bar` in 1 tick) and closes the smallest upstream valve (e.g. `V-2` on Hostel B inlet `PIPE-2`) within 1 tick.
- **Night flow (D3)**: between `02:00` and `04:00`, flags building consumption exceeding its learned night floor `+ max(25%, 5 L/min)` for 6 ticks.
- **Tank overflow (D4) & dry run (D5)**: flags `level >= 98%` with `inlet > 0` for 2 ticks (closing the building inlet valve) and `level <= 10%` while the pump is running (stopping pump `P1`).
- **Tap left open (D6)**: flags daytime flow `> 1.5x` baseline for 24 ticks (2 hours) with normal pressure.

## Measured Accuracy

Measured by running `python backend/benchmark.py` (`100` seeded 7-day in-memory scenarios, `69.93s` total, no database writes, scoring type + canonical location + window):

| Fault Type | Rule Precision | Rule Recall | Rule F1 | Rule TTD (min) | Naive F1 |
|---|---:|---:|---:|---:|---:|
| `leak` | 0.312 | 1.000 | 0.476 | 27.8 | 0.002 |
| `burst` | 0.944 | 0.850 | 0.895 | 0.0 | 0.756 |
| `overflow` | 1.000 | 0.900 | 0.947 | 5.3 | 0.000 |
| `tap_left_open` | 1.000 | 0.750 | 0.857 | 0.0 | 0.011 |
| `sensor_fault` | 0.432 | 0.950 | 0.594 | 10.5 | 0.000 |
| **Overall** | **0.560** | **0.890** | **0.687** | **9.6** | **0.007** |

All figures are measured on simulated data from `backend/simulator.py`.
