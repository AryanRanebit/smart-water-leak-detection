---
name: ps03-water-network
description: Build conventions for AquaTwin, the simulated campus water network for Srujan PS03. Use for any work on the Python simulator, detectors, FastAPI service, WebSocket stream, React dashboard or React Three Fiber views in this repository.
---

# AquaTwin build conventions

The product requirements are `docs/PRD.md` (v2.2). **If this file and the PRD disagree, the PRD wins.**

## What this project is

A software-only simulation of a campus water network: six buildings, tanks, valves, 27 sensors, 30 days of history, running live. It locates leaks to a specific pipe, catches bursts and overflows, closes valves automatically, forecasts demand and recommends fixes.

No physical sensors. No real utility connection. Everything is simulated, and the code should never imply otherwise.

## Stack, fixed

| Layer | Use | Never |
|---|---|---|
| Simulator, detectors, analytics | Python 3.11, standard library + numpy | pandas in the tick loop, scikit-learn, any ORM |
| API | FastAPI + uvicorn, REST + one WebSocket | Flask, Django, a real MQTT broker |
| Store | SQLite through the standard library `sqlite3` module, `data/water.db` | Postgres as the default, SQLAlchemy, an ORM |
| Frontend | React + Vite + TypeScript + Tailwind + shadcn/ui | Next.js, CRA, plain JS |
| Charts | Recharts 3.7.0 or newer | Chart.js, D3, downgrading Recharts |
| 3D | `@react-three/fiber`, `@react-three/drei` | `@react-three/postprocessing`, Spline, Unity, three-stdlib |

Ask before adding any dependency that is not in this table.

## Layout

```
backend/    app.py simulator.py detectors.py actions.py analytics.py seed.py benchmark.py network.json
frontend/   src/dashboard/ src/three/
fixtures/   live_frame.json alert.json
data/       water.db  (gitignored)
CONTRACT.md
REVIEW.md
```

`CONTRACT.md` and the fixtures are written in prompt P0 and are the interface between all four people. Nobody changes a payload shape without updating `CONTRACT.md`, the fixtures and the code together.

## Six rules that must not be broken

Each one exists because the obvious version fails. Do not "improve" them back.

**1. The WebSocket pushes at most 10 frames per second, whatever the simulation speed.**
The simulator may run 60 ticks per second. The socket keeps the latest state and pushes it on a 100 ms timer. At 60 frames per second, 27 sensors is roughly 225 KB/s and 60 React renders per second, which cannot hold 30 fps.

**2. Building-level water balance is integrated over 6 hours, never per tick.**
The level sensor is 1 cm accurate. On a 5000 L tank 2 m tall that is 25 L per cm, while one 5-minute tick at 40 L/min moves 200 L, so the sensor's own error is about 12 percent of a tick. A per-tick building balance measures its own noise. Trunk and zone balances use flow meters on both sides, so those are per tick.

**3. No node may exceed 60 L/min, and the flow sensor is a YF-B5.**
The YF-S201 is rated 1-30 L/min. Building inlets peak at 40-45, so the YF-S201 is the wrong part. Print the max flow seen in a run.

**4. The benchmark is in memory, on 7-day windows, and never touches the database.**
100 scenarios x 30 days x 27 sensors is 23.3 million rows. It will not finish. Generate with numpy, score in memory, write only the summary to the store, and keep the whole run under 3 minutes.

**5. SQLite is the default store. Postgres is optional behind `DATABASE_URL`.**
The demo runs on SQLite. A cloud database that suspends on idle is one more thing between a judge's question and the answer.

**6. Detectors report the smallest correct location, and never double-report.**
A burst on a building inlet closes that building's valve, not the zone valve, because the zone valve cuts three buildings. If a trunk alert is active, suppress building alerts in that zone. A flatlined sensor is a sensor fault, never a leak.

## Tick and clock

- One tick is 5 simulated minutes. 288 ticks per day.
- Speeds: 1x, 12x and 60x ticks per real second. **Default is 12x.**
- Pause, and a `jump_to(hh:mm)` control. The night-leak detector can only fire between 02:00 and 04:00, so the demo needs a way to get there instantly.
- One seed for the whole run. Same seed, same data, byte for byte.

## Python conventions

- Standard library and numpy only. No pandas in the tick loop; it is 100x slower per tick and it is not needed.
- Type hints on public functions. Dataclasses for the frame and alert shapes.
- The simulator, detectors and actions are pure functions over the frame where possible. The API layer does the I/O.
- Every assertion that matters runs in a `--debug` mode and prints the worst value seen, not just pass or fail. "Worst imbalance 0.4 percent" is useful; "OK" is not.
- Timestamps in the store are ISO 8601 UTC. Convert at the edge only.

## TypeScript conventions

- TypeScript strict. No `any` in new code.
- One WebSocket connection, held in a store. Components subscribe to slices. Never open a socket inside a component.
- Interpolate between 10 Hz frames for anything that moves. Do not animate from the raw frames; it will stutter.
- If the socket drops, keep rendering the last frame and show a small reconnecting badge. Never go blank during a demo.
- Charts must survive 30 days of data. Downsample on the server for the 30-day view; do not send 8,640 points to the browser.

## Look and feel

Filled and considered, not a wall of white cards. Icons, small motion, a coherent type scale. The dashboard must not look like BlueMonitor with different words: different accent, different card treatment. If it looks AI-generated, it is not done.

Plain language in every user-facing string. No "AI powered", no "seamless", no "revolutionary". A facility manager should understand every alert in one read.

## Before you say a task is done

1. Run the check in the prompt. Not a similar check, that one.
2. If the check fails, say it failed and show the number. Never widen a threshold until a number looks good.
3. Do not change files outside the prompt's scope. If a fix needs one, say so and wait.
4. Do not add a dependency without asking.
5. Do not mark something done because it looks right. It is done when the check passes.

## Honest claims

Every number in the UI and the README comes from a run of this code. No invented accuracy, no "up to 95 percent", no benchmark figure that was not printed by `benchmark.py`. The data is simulated, and any accuracy claim is about simulated data.
