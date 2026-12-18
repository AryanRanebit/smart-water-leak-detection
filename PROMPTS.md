# PROMPTS — AquaTwin (PS03)

Paste-ready prompts for Antigravity, one per work item, in the order to build them.

Built against **PRD v2.2**. If a prompt and the PRD disagree, the PRD wins and tell me.

Read this before you start:

- **Four tracks run in parallel.** A (simulator), B (brain + API), C (3D), D (dashboard). Each track's prompts are in order; tracks do not block each other once P0 is done.
- **P0 comes first and is not optional.** It is one hour of work that stops four people from building four different shapes of the same thing.
- **Every prompt ends with a check.** Run it before you move to the next prompt. A prompt that "looks done" and does not pass its check is not done.
- **Do not let the agent add libraries.** If a prompt needs a package that is not in the stack table, ask first. Every extra dependency on a Windows laptop at hour 6 is a risk.

**Stack, fixed:**

| Layer | Use | Do not use |
|---|---|---|
| Simulator, detectors, analytics | Python 3.11, standard library + numpy | pandas for the tick loop, scikit-learn |
| API | FastAPI + uvicorn, WebSocket | Flask, Django, MQTT broker |
| Store | SQLite via the stdlib `sqlite3` module, `data/water.db` | Neon as the default, any ORM |
| Frontend | React + Vite + TypeScript + Tailwind + shadcn/ui | Next.js, CRA |
| Charts | Recharts | Chart.js, D3 |
| 3D | `@react-three/fiber`, `@react-three/drei` | `@react-three/postprocessing`, Spline, Unity |

---

## P0 — Contract and fixture (hour 0-1, one person, everyone waits)

**PRD:** §11, §12, §13

**Why first:** C builds 3D from hour 1 but M3 does not exist until hour 14. Without a fixture, C guesses the shape for thirteen hours and rewires at 14, which is when there is no time left.

```
Create the project skeleton for a 4-person hackathon build. Do not write any feature code yet.

1. Repo layout:
   backend/  (Python: app.py, simulator.py, detectors.py, actions.py, analytics.py, seed.py, benchmark.py, network.json)
   frontend/ (Vite + React + TypeScript)
   data/     (water.db, gitignored)
   CONTRACT.md
   REVIEW.md

2. Write CONTRACT.md containing exactly these, copied from the PRD:
   - the sensor payload JSON with one filled example for each sensor type (flow, pressure, level)
   - the WebSocket /ws/live frame with a filled example, including sim_time, speed, sensors, valves, pump, new_alerts, new_actions
   - every REST endpoint from PRD §11: method, path, query params, and a filled example response
   - the alert object fields: id, type, severity, location, start, duration, litres_lost, rupees_lost, explanation, trigger_readings, action_taken, status
   - the database table list and column names

3. Write fixtures/live_frame.json and fixtures/alert.json containing realistic filled examples of the two shapes above. Frontend work builds against these files until the API is live.

4. backend/network.json: the network from PRD §7 as data, not code. Nodes, pipes, valves, sensor ids, and building type and occupancy. Six buildings, three on each zone, one canteen, one workshop.

5. python -c "import json; json.load(open('fixtures/live_frame.json'))" must pass, and the same for network.json.

Rules: no libraries beyond the Python standard library. No feature code. Commit the skeleton.
```

**Check:** `CONTRACT.md` and both fixtures exist and the JSON parses. Everyone has read `CONTRACT.md` before writing code.

---

## Track A — Simulator and analytics (Person A)

### A1 — Network and demand model

**PRD:** §7, §8.1 S1-S3, S6

**Done when:** the daily curve has morning and evening peaks and quiet weekends, and two runs with the same seed are byte-identical.

```
Build the simulation core in backend/simulator.py. Read backend/network.json and fixtures/live_frame.json first.

1. Tick = 5 simulated minutes. One tick function that advances the whole network by one step and returns the frame described in CONTRACT.md.
2. Demand per building = base(type) x time_slot_profile(hour, weekday/weekend) x occupancy x noise.
   - Hostels: morning peak 06:00-09:00, evening peak 18:00-22:00, low but never zero at night.
   - Canteen: sharp peaks at meal times, near zero otherwise.
   - Academic and workshop: working hours only, weekday only.
   - Weekend profile must be visibly different.
3. Meter noise plus or minus 1 percent, seeded. One seed for the whole run.
4. Hard cap: no node may exceed 60 L/min. Building inlets peak around 40-45. Print the max flow seen across the whole run.
5. Clock with speeds 1x, 12x and 60x ticks per real second, pause, and jump_to(hh:mm). Default speed is 12x.

Do not add pressure or tanks yet, that is A2. Do not touch detectors.
```

**Check:** `python simulator.py --live` prints ticks. A 7-day run plotted quickly shows peaks and quieter weekends. Two runs with the same seed produce identical output. Max flow printed is under 60 L/min.

### A2 — Tanks, pressure, water conservation

**PRD:** §7 water balance, §8.1 S4-S5

**Done when:** no tank goes over 100 percent or below 0, and water in equals water out at the trunk and zone levels.

```
Add tanks and pressure to backend/simulator.py.

1. Tank: level += inlet - consumption, in litres. Float valve closes the inlet at 95 percent and reopens at 80 percent. Level is clamped 0 to 100. A tank is sized so that one day of that building's use is about 1.5 times its capacity.
2. Pressure per pipe: P_node = P_upstream - k * Q squared. Pick k per pipe from its diameter so normal pressures land between 2.0 and 3.0 bar. A leak adds extra flow, which lowers downstream pressure.
3. Water conservation: at the trunk and zone levels, sum(in) minus sum(out) must stay within the 1 percent meter noise. Add an assertion that runs every tick in debug mode and prints the worst imbalance seen.
4. Do not use tank level to check conservation at building level. The level sensor's resolution makes that impossible per tick, and PRD D1b integrates over 6 hours instead.

Do not touch detectors or the API.
```

**Check:** a 30-day run finishes with no tank outside 0-100 and the worst trunk/zone imbalance under 1 percent. Print both numbers.

### A3 — Fault injection and labels

**PRD:** §8.1 S8-S9

**Done when:** each fault type visibly changes the right meters and nothing else.

```
Add fault injection to backend/simulator.py.

1. inject(type, target, magnitude, duration) for: leak(pipe, L/min), burst(pipe), overflow(tank, stuck float valve), tap_left_open(building), sensor_fault(sensor, flatline|spike|dropout), supply_cut(percent).
2. Every fault writes a ground-truth label row: type, target, start tick, end tick. This is what the benchmark scores against, so it must be exact.
3. A sensor_fault must make only that sensor wrong. The water itself keeps behaving normally, so a correct detector says "sensor fault" and not "leak".
4. A leak on Zone A must raise Z1 while B1, B2 and B3 stay flat. Print a small table after each injection showing which meters moved, so we can eyeball that the physics is right.
```

**Check:** run one of each fault type, print the table. Every fault moves the expected meters and no others. Labels match the injected window exactly.

### A4 — Seeding and the 30-day backfill

**PRD:** §8.1 S7, §9 N4

**Done when:** `python seed.py` fills the store in under 60 seconds from an empty file.

```
Write backend/seed.py.

1. Create data/water.db with the tables in CONTRACT.md, using the standard library sqlite3 module only.
2. Simulate 30 days at 5-minute ticks (8,640 ticks x 27 sensors, about 233,000 rows) and insert with executemany in batches of at least 5,000. Do not insert row by row.
3. Index readings on (sensor_id, ts) and on (ts).
4. Fixed seed, so a rebuild produces identical data.
5. Print the row count and the elapsed seconds at the end. It must be under 60.
6. Support DATABASE_URL for an optional Postgres target, but SQLite is the default and the demo runs on it.
```

**Check:** delete `data/water.db`, run `python seed.py`, confirm the printed time is under 60 s and the row count matches. Run it twice and confirm the data is identical.

---

## Track B — Brain and API (Person B)

### B1 — Detectors D1a, D2, D3, D4

**PRD:** §8.2

**Done when:** 30 clean days produce zero water alerts.

```
Write backend/detectors.py. It takes a tick's readings and returns a list of alerts in the CONTRACT.md shape.

Baseline rule: median of the same time slot over the last 4 days of the same type (weekday or weekend). Exclude any period that already has an active alert, so a long leak never becomes the new normal.

D1a Water balance, trunk and zone only: imbalance > max(3 percent of upstream, 5 L/min) for 3 consecutive ticks. Both sides are flow meters, no tank in between.
D1b Building balance, slow loss: rolling 6-hour window, sum(B#) - sum(C#) - deltaTank(6h) > max(5 percent of inflow, 200 L). Never evaluated per tick.
D2 Burst: flow > 2x baseline AND pressure drop > 0.5 bar within 1 tick.
D3 Night flow: between 02:00 and 04:00, building flow > its own learned night floor + max(25 percent, 5 L/min) for 6 ticks.
D4 Tank overflow: level >= 98 percent AND inlet flow > 0 for 2 ticks.

Every alert needs a location naming the pipe or building, and a one-line explanation in plain English.

Important: D1a and D1b must not double-report the same leak. If a trunk alert is active, suppress building alerts in that zone.
```

**Check:** run over 30 clean seeded days. The alert count must be 0. If it is not, tune the thresholds and print what triggered, do not widen the rules until the number looks good.

### B2 — Remaining detectors and automatic response

**PRD:** §8.2 D5-D7, §8.3

**Done when:** injecting a burst closes the right valve within one tick, and a flatlined sensor says "Sensor fault", not "Leak".

```
Add to backend/detectors.py and write backend/actions.py.

D5 Dry run: level <= 10 percent while the pump is running.
D6 Tap left open: daytime flow > 1.5x baseline for 24 ticks (2 h) with normal pressure.
D7 Sensor fault: flatline (same value 12 ticks while nearby sensors change), out of range, or no data for 3 ticks. Severity Info, and it must never be reported as a water alert.

Actions: R1 burst closes the valve immediately upstream of the burst. R2 overflow closes that building's inlet valve. R3 dry run stops the pump. R4 manual open/close from the API. Every action is logged with its trigger alert id and a timestamp.

The valve chosen must be the smallest one that stops the loss. A burst on a building inlet closes that building's valve, not the zone valve, because the zone valve cuts three buildings.
```

**Check:** inject a burst on Hostel B's inlet. The alert appears and V-2 closes within one tick. Flatline a meter and confirm the alert type is Sensor fault.

### B3 — FastAPI and the REST endpoints

**PRD:** §11 REST table, §9 N3

**Done when:** every endpoint returns the CONTRACT.md shape, checked with curl.

```
Write backend/app.py.

1. FastAPI app that runs the simulator and detectors in the same process. One command starts everything: uvicorn app:app.
2. Implement every REST endpoint in CONTRACT.md exactly. No extra fields, no missing fields.
3. POST /api/inject, /api/valves/{id}, /api/sim, /api/reset.
4. /api/reset must return to the clean seeded state without a restart.
5. Responses must match fixtures/ from P0 byte for byte in shape. If the fixture is wrong, change the fixture and say so, do not silently return something different.
```

**Check:** curl each endpoint, compare against the fixture. `/api/reset` twice in a row leaves a clean state.

### B4 — WebSocket at 10 Hz

**PRD:** §11 WebSocket note, §9 N1

**Done when:** the socket never exceeds 10 frames per second, at any sim speed.

```
Add WebSocket /ws/live to backend/app.py.

1. The simulator may run at 60 ticks per second. The socket must not. Keep the latest state on the server and push it on a fixed 100 ms timer, so at most 10 frames per second regardless of speed.
2. Each frame carries the full state from CONTRACT.md plus new_alerts and new_actions since the last frame. Do not resend old alerts.
3. Measure and print the actual frames per second every 5 seconds while running, so we can prove it.
4. Client-side, the frontend interpolates between frames. Do not try to make the network faster.

Reason: 60 frames per second carrying 27 sensors is about 225 KB/s and 60 React renders per second, which cannot hold 30 fps.
```

**Check:** run at 60x, watch the printed rate. It must read 10, not 60. Inject a fault and confirm the alert arrives in under 5 s.

### B5 — Benchmark

**PRD:** §8.5, §9 N7

**Done when:** `python benchmark.py` prints precision and recall and finishes in under 3 minutes.

```
Write backend/benchmark.py.

1. 100 seeded scenarios, each a 7-day in-memory window around one random fault. Generate with numpy. Never write to the database, never touch SQLite or Postgres.
2. For each: run the detectors, compare against the ground-truth labels, and score type, location and timing separately. A detection with the right type but the wrong location is not a pass.
3. Output a table: per fault type, precision, recall, F1, mean time to detect in minutes.
4. Also run a naive detector (flow > fixed threshold) over the same scenarios and print both tables side by side, so the improvement is visible.
5. Total wall time must be under 3 minutes. If it is slower, reduce the window before you reduce the scenario count.
```

**Check:** run it. Under 3 minutes, and the rule-based detector beats the naive one on every fault type. If it does not, that is a finding, report it rather than tuning until it does.

---

## Track C — 3D (Person C)

Build against `fixtures/live_frame.json` from P0 until M3 lands. Do not wait for the API, and do not invent a shape.

### C1 — R3F scaffold and the campus at placeholder level

**PRD:** §8.6 View 1, §8.7.1 style guide, §8.7.6 L0

**Done when:** a campus scene renders at 30 fps, reading from the fixture file.

```
Set up the 3D app in frontend/src/three/.

1. React Three Fiber canvas with drei helpers. No @react-three/postprocessing: bloom is the biggest fps cost and 30 fps matters more than a glow.
2. Build the campus from backend/network.json: six buildings as simple boxes, tanks on the roofs as cylinders, pipes as lines on the ground, the pump and valves as small labelled shapes. Place them from the node positions in the network file, not hardcoded.
3. Camera: perspective, drag to orbit, scroll to zoom, Q and E to rotate.
4. Load fixtures/live_frame.json and drive tank heights and pipe colours from it. Until the API is live this file is the data source.
5. Add a small fps counter in a corner, visible in development only.

Everything here is L0: a placeholder that sits in the right place and responds. No detail yet.
```

**Check:** the scene renders, the fps counter reads 30 or more, and editing a number in the fixture visibly changes the scene after reload.

### C2 — Bind the campus to live data

**PRD:** §8.6 View 1 rules, §11 WebSocket

**Done when:** injecting a fault in the backend turns a pipe red in the 3D view within one frame of the alert.

```
Replace the fixture with the live WebSocket /ws/live.

1. Subscribe once, keep the latest frame in a store. Do not re-render the whole scene per frame; animate only what changed.
2. The socket sends at most 10 frames per second. Interpolate flow speeds and tank heights between frames so movement looks smooth at 60 fps rendering.
3. Pipe colour: green normal, amber warning, pulsing red leak or burst. A water spray effect at the leak location.
4. Valves visibly rotate between open and closed.
5. Hover shows a label with live values. Clicking a sensor box opens the hardware view (C3).
6. If the socket drops, keep rendering the last frame and show a small "reconnecting" badge. Never go blank.
```

**Check:** inject a burst. The pipe turns red and the valve turns within one frame of the alert. Pull the backend down and confirm the scene keeps rendering with the badge.

### C3 — Hardware close-up

**PRD:** §8.6 View 2, §8.7.2, §8.7.3

**Done when:** a judge can point at any part and get a plain-English answer.

```
Build View 2, the hardware close-up, in the same R3F app.

1. One sensor box that opens: ESP32 DevKit, YF-B5 flow sensor, pressure transducer, JSN-SR04T level sensor, relay, 12 V solenoid valve, connected by wires.
2. Style from PRD §8.7.1: clean, slightly cartoon-like, warm cream background, soft shadows, orthographic tilted bird's-eye camera.
3. Animate from live data: the flow sensor turbine spins at the actual flow rate, the ultrasonic sensor emits rings, wires light up as signals pass.
4. Labelled callouts in plain English, two lines maximum each. No jargon without a plain word next to it.
5. A small screen on the box showing live readings, and a corner panel showing the JSON packet being sent.
6. Smooth camera move from the campus into this view.

Build every part from code. Do not copy models or assets from any other site.
```

**Check:** every part has a working callout, the turbine speed changes when flow changes, and the camera move between views is smooth at 30 fps.

### C4 — Data journey

**PRD:** §8.6 View 3, §8.7.4

**Done when:** a red command packet visibly travels back and closes the valve.

```
Build View 3, the data journey, in the same R3F app.

1. Packets travel Sensor -> Gateway (MQTT) -> Brain (detectors) -> Database -> Dashboard.
2. A normal packet is green and moves at a steady rate. When an alert fires, a red command packet travels back along the path to the valve, and the valve closes in the campus view.
3. Each hop is a labelled shape with a one-line explanation of what happens there.
4. Keep this view simple. It explains the system, it is not the show.
```

**Check:** inject a burst, watch the red packet travel back, confirm the valve closes in the campus view at the same moment.

---

## Track D — Dashboard, integration, demo (Person D)

### D1 — Dashboard shell on the fixture

**PRD:** §8.8 UI1-UI2, §8.7.1

**Done when:** the dashboard renders from `fixtures/live_frame.json` before the API exists.

```
Build the 2D dashboard in frontend/src/dashboard/.

1. React + Vite + TypeScript + Tailwind + shadcn/ui. Reuse only the shadcn components and the Tailwind setup from BlueMonitor. Do not reuse its water-quality logic, its Supabase code or its Leaflet map.
2. Status cards per building: flow, tank level, pressure, status. Read from fixtures/live_frame.json for now.
3. Live alert feed, newest first, colour-coded by severity, each row with a live rupee counter that ticks up while the alert is open.
4. Build the layout at 1440x900, the demo laptop's resolution. No horizontal scrolling at that size.
5. Restyle the shadcn defaults so this does not look like BlueMonitor with different text. Different accent colour, different card treatment, different type scale.

Look: filled and considered, icons and small motion, not a wall of white cards.
```

**Check:** the dashboard renders at 1440x900 with no scrollbars, and a judge who has seen BlueMonitor would not recognise the shell.

### D2 — Charts, alert detail, forecast, accuracy card

**PRD:** §8.8 UI3-UI4, UI6-UI7

**Done when:** clicking an alert opens a detail view that explains what happened and what the system did.

```
Add to the dashboard.

1. Alert detail: the triggering readings on a chart with the alert window shaded, the plain-English explanation, the automatic action taken, and the recommendation. This is the panel that answers "why did it fire".
2. Charts with Recharts: last 24 hours and last 30 days of flow and tank level, per building and campus-wide. Stay on Recharts 3.7.0 or newer, never downgrade, 3.6.0 crashes under React 19.
3. Forecast chart: actual vs predicted with the confidence band, and the MAPE shown next to it.
4. Accuracy card: precision, recall, mean time to detect, and the naive-detector comparison.
```

**Check:** click an alert, the detail panel shows the exact readings that fired it. Every chart renders with 30 days of data without dropping frames.

### D3 — Chaos panel

**PRD:** §8.8 UI5, §8.1 S2

**Done when:** every fault in S8 has a button, and none of them can leave the system stuck.

```
Add the chaos panel. This is the panel the judges will touch, so it has to be impossible to break.

1. One button per fault type: leak, burst, overflow, tap left open, sensor fault, supply cut. Each opens a small form for target and magnitude, with sane defaults filled in.
2. Speed control 1x, 12x, 60x with the default at 12x. Pause. A "Jump to 02:00" button, prominent, because the night-leak detector cannot fire in a daytime demo without it.
3. Reset button that returns to the clean seeded state.
4. Every button must be idempotent: pressing it twice must not double the fault or wedge the simulator.
5. Show the currently active faults as removable chips.
```

**Check:** press every button twice. Nothing breaks, nothing doubles, and Reset always returns to a clean state.

### D4 — Integration, README, rehearsal

**PRD:** §14, §9 N3, §13 hours 20-27

**Done when:** the full demo runs twice in a row with no manual fix.

```
Integrate everything and prepare the submission.

1. Wire the dashboard and the 3D views into one app with a way to switch between them.
2. README: two commands to start, one for the backend and one for the frontend. Then an architecture diagram, the detection method in plain words, and the measured accuracy numbers. No marketing language, no "AI powered".
3. Run the PRD §14 demo script end to end, twice in a row, on a timer. Fix whatever needs a manual step between runs. If it needs a manual step, it will fail on stage.
4. Record a backup video of a full clean run, screen and voice.
5. Screenshots of the normal state and of an alert state, for the submission form.
```

**Check:** two clean consecutive runs, under five minutes each, no manual fix between them. Backup video exists and plays.

---

## If you fall behind, cut in this order

1. View 3 (data journey). View 1 plus View 2 tells the story.
2. The fair-supply panel. It is a P1 and it is hard to explain in 30 seconds.
3. The 3D hardware detail above L0. A placeholder box with good callouts beats a half-built ESP32.
4. The Telegram bot. It is a nice moment, not a core claim.
5. Postprocessing, already cut. Do not add it back.

**Never cut:** the chaos panel, the accuracy card, or the alert detail view. Those three are the demo.
