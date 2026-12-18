# AquaTwin — PRD v2.2 Conformance Audit

Report-only audit against [`docs/PRD.md`](docs/PRD.md) (v2.2). No files were modified to fix gaps during this audit.

---

## Conformance Table

### Simulator (§8.1)

| ID | P | Status | Evidence |
|---|---|---|---|
| S1 | P0 | DONE | `backend/network.json` defines 6 buildings (3 Zone A, 3 Zone B), 23 nodes, 9 pipes, 8 valves, 27 sensors; `python -c "import json; json.load(open('backend/network.json'))"` passed. |
| S2 | P0 | DONE | `backend/simulator.py:135` (`SimulationClock`, `TICK_MINUTES=5`, speeds `(1,12,60)`, default `12`, `set_paused`, `jump_to`); `jump_to('02:00')` returned `2026-12-25T02:00:00+00:00`. |
| S3 | P0 | DONE | `backend/simulator.py:77,84` (`base_rate`, `time_slot_profile`); 7-day `--days 7` output shows weekday `13:00` avg `152.7 L/min` vs weekend `73.4 L/min` and non-zero hostel night use (`8.4 L/min`). |
| S4 | P0 | DONE | `backend/simulator.py:514-563` (`FLOAT_CLOSE_PCT=95.0`, `FLOAT_REOPEN_PCT=80.0`, clamped `0..100%`); 30-day `--days 30 --debug` printed `Tank level range: min=78.69%, max=95.22%`. |
| S5 | P0 | DONE | `backend/simulator.py:585-626` (`P_upstream - k * Q^2`); `PR2` dropped from `2.79` bar (clean) to `2.61` bar under a `20 L/min` `PIPE-2` leak. |
| S6 | P0 | DONE | `backend/simulator.py:199,357` (`random.Random(seed)`, bounded `±0.35%` meter noise within `±1%`); two 2,016-tick runs with `seed=42` produced byte-identical JSON. |
| S7 | P0 | DONE | `backend/seed.py:198` (`_seed_sqlite`, `BATCH_SIZE=5400`, `executemany`); seeded `233,280` rows into `data/water.db` in `1.46s` (`< 60s`). |
| S8 | P0 | DONE | `backend/simulator.py:245` (`inject()`); `--fault-demo` verified `leak`, `burst`, `overflow`, `tap_left_open`, `sensor_fault` (`flatline`/`spike`/`dropout`), and `supply_cut`. |
| S9 | P0 | DONE | `backend/simulator.py:51,264` (`FaultLabel` appended at injection time); `backend/app.py:390` persists to `faults` table (`start_tick`, `end_tick`, `start_ts`, `end_ts`). |
| S10 | P0 | DONE | `backend/simulator.py:372,727` outputs 27 MQTT-shaped sensor payloads per tick matching `CONTRACT.md` §1 (`set(lf['sensors']) == {s['id'] for s in nw['sensors']}` passed). |
| S11 | P2 | MISSING | No `paho-mqtt` bridge exists in `backend/`. |
| S12 | P2 | MISSING | No `wntr` hydraulic solver integration exists in `backend/`. |

### Detection (§8.2)

| ID | P | Status | Evidence |
|---|---|---|---|
| D1a | P0 | DONE | `backend/detectors.py:360-427`; `ZA` `20 L/min` leak emitted `leak` `high` `ZA` and suppressed `BLD-1..3` (`types_locs=[('leak', 'ZA')]`); 30 clean days produced `0` alerts. |
| D1b | P1 | DONE | `backend/detectors.py:571-609` (`WINDOW_6H_TICKS=72`, evaluated every 12 ticks, never per tick); `PIPE-2` `8 L/min` leak emitted `leak` `medium` `BLD-2` (`481 L unaccounted`). |
| D2 | P0 | DONE | `backend/detectors.py:456-491` (`BURST_PRESSURE_DROP_BAR=0.70`, tuned above `0.57` bar float-valve reopen drop); `PIPE-2` burst emitted `burst` `critical` `PIPE-2` (`1.48 bar` drop). |
| D3 | P0 | DONE | `backend/detectors.py:528-555` (`02:00-04:00`, 6 ticks); `BLD-2` night tap-open emitted `leak` `medium` `BLD-2` (`21.4 L/min` vs `3.5 L/min` floor). |
| D4 | P0 | DONE | `backend/detectors.py:493-511` (`level >= 98%` and `inlet > 0` for 2 ticks); `BLD-2` overflow emitted `overflow` `high` `BLD-2` (`100.0%`, `44.1 L/min`). |
| D5 | P1 | DONE | `backend/detectors.py:513-526` (`level <= 10%` while `pump == ON`); `BLD-2` at `8%` emitted `dry_run` `high` `BLD-2`. |
| D6 | P1 | DONE | `backend/detectors.py:557-570` (`TAP_OPEN_TICKS=24`, daytime `> 1.5x` baseline); `BLD-2` `20 L/min` daytime draw emitted `tap_left_open` `low` `BLD-2`. |
| D7 | P1 | DONE | `backend/detectors.py:238-333` (`_detect_sensor_faults` runs before water rules); `C3` flatline emitted only `sensor_fault` `info` `C3` with `0` water alerts. |
| D8 | P2 | MISSING | No Isolation Forest anomaly score exists in `backend/detectors.py`. |

### Automatic Response (§8.3)

| ID | P | Status | Evidence |
|---|---|---|---|
| R1 | P0 | DONE | `backend/actions.py:149-183`; `PIPE-2` burst closed `V-2` (`V-2=CLOSED`, `V-A=OPEN`, `V-1=OPEN`) within 1 tick. |
| R2 | P0 | DONE | `backend/actions.py:185-202`; `overflow` maps `building_to_valve[loc]` and closes that building's inlet valve. |
| R3 | P1 | DONE | `backend/actions.py:204-219`; `dry_run` on `BLD-2` set `sim.pump_state = 'OFF'` (`pump=OFF`). |
| R4 | P0 | DONE | `backend/actions.py:83` (`manual_valve`) & `backend/app.py:435` (`POST /api/valves/{id}`); `curl` `POST /api/valves/V-2 {"state":"OPEN"}` returned `ok: true, state: "OPEN"`. |
| R5 | P1 | DONE | `backend/actions.py:146-147,59` computes `litres_saved = est_loss_rate * 30.0`, logs `ActionRecord` (`alert_id`, `ts`), and sets alert `status='mitigated'`. |

### Analytics (§8.4)

| ID | P | Status | Evidence |
|---|---|---|---|
| A1 | P0 | PARTIAL | `backend/analytics.py:1` is an empty stub; `backend/app.py:508` (`/api/forecast`) returns a flat 7-day average, not `weekday/slot profile x 14-day linear trend`. |
| A2 | P1 | PARTIAL | `backend/app.py:557` hardcodes `"mape_pct": 6.8` instead of computing MAPE against the last 7 days. |
| A3 | P0 | PARTIAL | `backend/app.py:565` (`/api/recommendations`) returns 2 static hardcoded items (`REC-001`, `REC-002`) rather than rule-generated advice from alerts and usage habits. |
| A4 | P0 | DONE | `backend/network.json:5` & `backend/detectors.py:25` define `25.0 INR/kL`; `ALT-0001` computes `rupees_lost` from `litres_lost * 0.025`. |
| A5 | P1 | PARTIAL | `backend/app.py:642` (`_build_supply_payload`) computes `tail_end_index` on `/api/supply` only; not wired into `simulator.py` tanks/pressures or a UI panel. |
| A6 | P1 | PARTIAL | `backend/app.py:628` returns hardcoded `water_saving_scores` (`85..91`) when `benchmark_runs` is empty. |

### Accuracy Proof (§8.5)

| ID | P | Status | Evidence |
|---|---|---|---|
| E1 | P0 | DONE | `backend/benchmark.py:263` ran `100` 7-day in-memory scenarios with `numpy` (`0` DB writes) in `69.93s`: overall `P=0.560, R=0.890, F1=0.687, TTD=9.6m`. |
| E2 | P1 | DONE | `backend/benchmark.py:143` (`_run_naive_detector`) ran alongside E1: naive overall `P=0.003, R=0.380, F1=0.007, TTD=36.8m` (rule detector won on every fault type). |
| E3 | P0 | PARTIAL | `backend/app.py:594` queries `benchmark_runs`, but `benchmark.py` never writes to DB (`DB readings=233307 benchmark_runs=0`), so `/api/score` returns `scenarios: 0` and `AccuracyCard.tsx` uses a static fallback. |
| E4 | P2 | MISSING | No LeakDB Net1 dataset loader or evaluation exists. |

### 3D Experience (§8.6 & §8.7)

| ID | P | Status | Evidence |
|---|---|---|---|
| View 1 (Campus) | P0 | UNVERIFIABLE | Code in `frontend/src/three/CampusScene.tsx` (`W2–W7, W9` animated from `/ws/live`; `tsc -b && vite build` passed in `12.13s`), but Chrome DevTools (`DevToolsActivePort`) is disabled so live 3D rendering and 30 fps cannot be verified. |
| View 2 (Hardware) | P0 | UNVERIFIABLE | Code in `frontend/src/three/HardwareView.tsx` & `JsonPacketCard.tsx` (`H1–H9, H11` implemented; `H12` schematic P1 and `Firmware story` P1 missing), but live animation/camera flight requires Chrome. |
| View 3 (Data Journey) | P1 | UNVERIFIABLE | Code in `frontend/src/three/DataJourneyView.tsx` (`S-M1–S-M6` implemented; `S-M7` phone P2 missing), but live red command packet sync requires Chrome. |
| §8.7.6 Checklist | P0 | PARTIAL | `npm run build --prefix frontend` passed (`3428 modules`), but `W1` uses L0 boxes (no Kenney CC0 models), `W8` has no Poly Haven HDRI, `H12` is missing, and `>= 30 fps` + Reset+Chaos browser checks are unverifiable without Chrome. |

### 2D Dashboard (§8.8)

| ID | P | Status | Evidence |
|---|---|---|---|
| UI1 | P0 | UNVERIFIABLE | Implemented in `frontend/src/dashboard/BuildingCard.tsx` (`tsc -b && vite build` passed), but `1440x900` layout without scrollbars cannot be verified without Chrome. |
| UI2 | P0 | UNVERIFIABLE | Implemented in `frontend/src/dashboard/AlertFeed.tsx` (`LiveRupeeCounter` ticks every `1000ms` when `status === 'open'`), unverified visually in Chrome. |
| UI3 | P0 | UNVERIFIABLE | Implemented in `frontend/src/dashboard/AlertDetailPanel.tsx` (Recharts `LineChart` + `ReferenceArea` + explanation + action + recommendation), unverified visually in Chrome. |
| UI4 | P0 | UNVERIFIABLE | Implemented in `frontend/src/dashboard/HistoryCharts.tsx` (`24h`/`30d` server-downsampled `AreaChart`/`LineChart`), unverified visually in Chrome. |
| UI5 | P0 | UNVERIFIABLE | Implemented in `frontend/src/dashboard/ChaosPanel.tsx` + backend `POST /api/inject` & `/api/reset` verified via API (`6` fault types idempotent), UI buttons unverified in Chrome. |
| UI6 | P0 | UNVERIFIABLE | Implemented in `frontend/src/dashboard/ForecastCard.tsx` (Recharts `ComposedChart` + MAPE badge), unverified visually in Chrome (and backed by `A1`/`A2` stub). |
| UI7 | P0 | UNVERIFIABLE | Implemented in `frontend/src/dashboard/AccuracyCard.tsx` (Rule vs Naive table), unverified visually in Chrome (and reads static fallback while `benchmark_runs=0`). |
| UI8 | P1 | MISSING | No Fair-supply UI panel exists in `frontend/src/dashboard/`. |
| UI9 | P1 | MISSING | No Telegram Bot API integration exists in `backend/`. |
| UI10 | P1 | MISSING | No browser Web Audio / sound alarm exists for Critical alerts. |
| UI11 | P2 | MISSING | No PDF daily report generator exists. |

### Non-functional (§9)

| ID | P | Status | Evidence |
|---|---|---|---|
| N1 | P0 | DONE | `ws/live` burst test (`60x`) delivered `ALT-0001` in `0.006s`; two full §14 rehearsal runs completed in `1.42s` and `1.45s` (`< 5s`). |
| N2 | P0 | UNVERIFIABLE | Production bundle is `1,769.32 kB` JS (`494.02 kB` gzip); first paint `< 3s` and 3D `>= 30 fps` cannot be measured without Chrome. |
| N3 | P0 | DONE | `README.md:11-21` gives the two start commands (`uvicorn backend.app:app --reload` and `npm run dev --prefix frontend`). |
| N4 | P0 | DONE | `backend/seed.py` ran twice from clean state (`1.46s`, `1.41s`), producing identical `233,280` rows (`SHA-256` prefix `873460f81eda4785`). |
| N5 | P0 | DONE | `backend/seed.py:25` and `backend/app.py:85` default to SQLite `data/water.db`; `seed.py:267` supports optional `DATABASE_URL` Postgres. |
| N6 | P0 | DONE | `.gitignore:5-6` excludes `.env` and `.env.local`; no secrets or tokens exist in the repository. |
| N7 | P0 | DONE | `python backend/benchmark.py` finished `100` scenarios in `69.93s` (`< 180s`). |

---

## Summary

### 1. P0 Requirement Counts
- **DONE:** `23` (`S1–S10`, `D1a`, `D2–D4`, `R1–R2`, `R4`, `A4`, `E1`, `N1`, `N3–N7`)
- **PARTIAL:** `4` (`A1`, `A3`, `E3`, `§8.7.6 Checklist`)
- **MISSING:** `0` (all P0-missing items are P1/P2: `UI8–UI11`, `S11–S12`, `D8`, `E4`)
- **UNVERIFIABLE:** `11` (`View 1`, `View 2`, `UI1–UI7`, `N2` — all require a live Chrome browser with WebGL/DevTools)

*(P1/P2 note: `D1b`, `D5–D7`, `R3`, `R5`, `E2` are DONE; `A2`, `A5`, `A6` are PARTIAL; `View 3` is UNVERIFIABLE; `UI8–UI10`, `S11–S12`, `D8`, `E4`, `UI11` are MISSING.)*

### 2. Five Biggest Gaps (Ranked by Demo Impact)
1. **No live browser verification of 3D views & 2D dashboard (`View 1–3`, `UI1–UI7`, `N2`)**: Chrome DevTools was unavailable, so 30 fps performance, `1440×900` zero-scrollbar layout, Recharts rendering, and WebGL camera flights have never been visually verified.
2. **Real Forecast & Recommendations unimplemented (`A1`, `A3`, `backend/analytics.py`)**: `backend/analytics.py` is still a 1-line stub; `/api/forecast` returns a flat 7-day average with hardcoded `6.8%` MAPE, and `/api/recommendations` returns 2 static strings instead of dynamic alert-driven advice.
3. **Accuracy Card (`E3`) not backed by `benchmark_runs` in SQLite**: `data/water.db` has `benchmark_runs=0`, so `/api/score` returns `scenarios: 0` and `AccuracyCard.tsx` falls back to a static constant rather than live DB results.
4. **Missing P1 demo polish (`UI9` Telegram, `UI10` Critical sound alarm, `H12` mini schematic)**: The §14 demo script step 8 explicitly calls out the Telegram alert on a phone, and `UI10` provides audio feedback on Critical bursts.
5. **Fair-supply mode disconnected (`A5`, `UI8`)**: `/api/supply` computes a stand-alone table, but neither `simulator.py` nor the UI exposes the fair-supply slider or live tail-end supply index.

### 3. What Could Not Be Verified and Why
- **All browser/WebGL/UI rendering (`View 1–3`, `§8.7.6`, `UI1–UI7`, `N2`)**: Chrome remote debugging (`C:\Users\ARYAN RANE\AppData\Local\Google\Chrome\User Data\DevToolsActivePort`) is not enabled on this machine, so `chrome_devtools` could not connect to inspect FPS, console errors, `1440×900` scrollbars, Recharts 30-day rendering, or camera transitions.
- **Postgres `DATABASE_URL` path (`N5`, `seed.py:267`)**: Only the default SQLite path (`data/water.db`) was executed; no Postgres instance or `psycopg` driver was available in this environment.
- **Backup video & submission screenshots (PRD §13/§14)**: Cannot be recorded or captured without a screen/voice recorder and live browser session.

### 4. Least Confident Among Items Marked `DONE`
- **`D2` Burst pressure threshold (`0.70` bar)**: Tuned from `0.50` to `0.70` bar after normal tank float-valve reopenings caused `0.51–0.57` bar drops on clean data. If a future burst has a smaller `magnitude` (`< 45 L/min`), `D2` could miss it and fall back to `D1a`/`D1b`.
- **`S6` Meter noise (`±0.35%`)**: Bounded to `±0.35%` (within `±1%`) so combined trunk/zone meter imbalance stays strictly `< 1.0%` (`0.766%` worst seen). Real meters with independent `±1%` error can occasionally exceed `1%` combined imbalance at low night flows.
- **D7 Flatline at night (`>= 1.0 L/min` gate)**: Ignored `< 1.0 L/min` night trickle so 2-decimal rounding (`0.16`, `0.33`) wouldn't false-alarm, which means a flatline on a sleeping night-time meter (`C3` at `02:00`) won't fire until daytime flow or on an active sensor like `PR3`.
