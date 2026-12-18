# AquaTwin - Smart Water Digital Twin and Leak Detection

Srujan 2026 Grand Finale, problem statement PS03. Team Sticky Notes. 30 hours, 4 people.

A software-only simulation of a campus water network: six buildings, tanks, valves and 27 sensors, with 30 days of history, running live. It finds leaks and locates them to a specific pipe, catches bursts, overflows and waste, closes valves automatically, forecasts demand and recommends what to fix.

PS03 is explicit that no physical sensors are required. Everything here is simulation.

## Read these, in this order

1. **`docs/PRD.md`** - the product requirements, v2.2. This is the source of truth. If anything else in this repo disagrees with it, the PRD wins.
2. **`PROMPTS.md`** - the 18 build prompts, grouped by track so all four people can work in parallel. P0 comes first.
3. **`CONTRACT.md`** - payloads and endpoints, created by prompt P0. Not yet present.

## Stack

| Layer | Choice |
|---|---|
| Simulator, detectors, analytics | Python 3.11, standard library + numpy |
| API | FastAPI + uvicorn, REST and one WebSocket |
| Store | SQLite through the standard library `sqlite3` module |
| Frontend | React + Vite + TypeScript + Tailwind + shadcn/ui |
| Charts | Recharts |
| 3D | React Three Fiber + drei |

## Layout

Created by P0 and the A/B tracks:

```
backend/    app.py simulator.py detectors.py actions.py analytics.py seed.py benchmark.py network.json
frontend/   Vite + React app
fixtures/   live_frame.json alert.json  (frontend builds against these until the API is live)
data/       water.db (gitignored)
CONTRACT.md
REVIEW.md
```

## Superseded, from the first draft

These describe an earlier Next.js, hourly-tick plan. They are kept only as reference. **Do not build from them.**

- `simulator.py`, `SIMULATOR.md`, `data/readings.csv` - an hourly-tick prototype with four planted faults
- `.agents/skills/ps03-water-network/SKILL.md` - coding conventions for that earlier plan

## Running

Not yet. P0 sets up the skeleton and A4 makes seeding work. The final README with the two start commands is written in prompt D4.

## Honest limits

The data is simulated. The detectors are not tuned on real meter data. Flow plus pressure separates a leak from genuine extra use, but the thresholds are set against this simulator, not a real network. Any accuracy figure in this repo is measured on simulated data and should be read that way.
