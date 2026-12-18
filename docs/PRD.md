# PRD - Smart Water Management and Leakage Detection System (PS03)

Srujan 2026 Grand Finale · Team Sticky Notes · 18-19 Dec 2026

---

## 1. Problem

Water distribution networks lose water through undetected pipe leakage, tank overflow and unnoticed wastage. Because flow and consumption are not monitored continuously, these losses run for days before anyone notices. Manual meter reading and periodic inspection are too slow to catch them.

## 2. What we are building

A software-based IoT simulation of a multi-building water network, with a centralised dashboard that detects leakage and wastage from meter data in near real time.

The problem statement is explicit that no physical sensors are required. We simulate the sensor layer and put the engineering effort where the marks are: detection quality, alerting and the dashboard.

## 3. Goals

| # | Goal | How we know we hit it |
|---|---|---|
| G1 | Simulate a realistic multi-building water network | 6 buildings, 30 days, hourly flow + tank level, with weekday/weekend and diurnal shape |
| G2 | Detect leaks, bursts and tank overflow from that data | All 4 planted anomalies caught, 0 false positives on clean buildings |
| G3 | Show it live | An operator can inject a fault and see an alert within 5 seconds |
| G4 | Explain the water | Forecast next 7 days' demand and generate plain-language recommendations |

**Non-goals:** real sensor hardware, real utility integration, user accounts and auth, billing, multi-tenant, mobile app.

## 4. Users

**Primary - building/facility manager.** Wants to know, right now, which building is losing water and how much, without reading meters.

**Secondary - estate administrator.** Wants the monthly picture: consumption trend, forecast, and what to fix first.

## 5. Functional requirements

### Data simulation

- **FR1** Generate hourly readings for 6 buildings over 30 days: flow (L/h) and tank level (%).
- **FR2** Each building has its own occupancy and usage profile (residential, academic, canteen, workshop) so the shapes differ.
- **FR3** Flow follows a diurnal curve with morning/evening peaks, and a weekday/weekend factor.
- **FR4** Tank fills on a daily cycle and drains with consumption; level is capped at 100% and floored at 0%.
- **FR5** The simulator can inject a fault on demand: `leak`, `burst`, `overflow`, with building and duration as parameters.
- **FR6** Every injected fault is labelled, so detection accuracy can be measured rather than claimed.

### Detection

- **FR7** Compare each hour against the stricter of two references: the median of the same hour on the same day type over the previous 14 days, and a fixed baseline taken from the first 7 clean days.
- **FR8** **LEAK** - between 01:00 and 05:00, flow more than 25% of base demand above the reference for 3+ consecutive hours, excluding hours already inside a burst.
- **FR9** **BURST** - flow more than 2x base demand above the reference, any hour. Checked before LEAK, so one event is never reported twice.
- **FR10** **TANK_OVERFLOW** - tank at 99%+ for 2+ hours.
- **FR11** Every alert carries: building, start time, duration, type, severity, and a one-line human explanation.
- **FR12** Report detection score against planted faults: 11 fault episodes, plus two decoys that are real extra use and must stay silent. Shown to judges.

### Demo clock
- **FR12a** The app carries a simulated clock, shown in the header. A leak can only be detected between 01:00 and 05:00, so the dashboard needs a **Jump to 02:00** control or the leak demo cannot fire at 11:00.
- **FR12b** `POST /api/inject` writes the fault at the simulated clock's hour and returns the resulting alerts in its own response. The UI must not wait for a poll.

### Dashboard

- **FR13** Live status per building: current flow, tank level, status (normal / alert).
- **FR14** Flow and tank level charts over the last 24 hours and 30 days.
- **FR15** Alert feed, newest first, colour-coded by severity.
- **FR16** Click an alert to see the reading that triggered it.
- **FR17** A control to inject a fault (this is the demo button).

### Analytics

- **FR18** 7-day demand forecast per building, from the weekday/hour profile.
- **FR19** Recommendations generated from live alerts in plain language, e.g. "Building C is drawing 95 L/h overnight - inspect the riser for a leak."

## 6. Non-functional requirements

- **NFR1** Runs fully offline. SQLite, no external API, no cloud dependency. Venue wifi must not be able to break the demo.
- **NFR2** Dashboard first paint under 2 seconds on localhost.
- **NFR3** Injection to alert on screen under 5 seconds.
- **NFR4** Seed data reproducible from a fixed random seed.
- **NFR5** One command to start: documented in the README.

## 7. Architecture

```
simulator.py  ->  SQLite (readings, alerts)  ->  Next.js API routes  ->  React dashboard
      ^                                              |
      +----------- inject fault endpoint ------------+
```

- **Simulator**: pure Python standard library, no pip install.
- **DB**: SQLite, one file, committed seeded.
- **API**: Next.js route handlers, endpoints for buildings, readings, alerts, forecast, inject.
- **Frontend**: React + a chart library, poll the API every 5 seconds (polling is fine and honest; websockets are stretch).

## 8. Phases

Times are hours from the 09:00 start.

### Phase 0 - Contract (0-1h)
**Owner:** whole team · **Exit:** everyone agrees on the API contract and the DB schema, written in `CONTRACT.md`.

- Read all statements, pick PS03, confirm scope.
- Write the endpoint list and the shape of every response.
- Create the repo, `.gitignore`, README stub.
- Assign the four roles below.
- **Do not write feature code in this phase.**

### Phase 1 - Data foundation (1-4h)
**Owner:** Person A · **Exit:** `python3 simulator.py` writes `readings.csv` and the DB is seeded.

- FR1-FR6.
- Detection score printed to console.
- Hand the seeded DB to everyone else. Everything downstream depends on this.

### Phase 2 - API + detection (4-8h)
**Owner:** Person B · **Exit:** every contract endpoint returns correct data from `curl`.

- FR7-FR12 behind `/api/alerts`.
- FR18 behind `/api/forecast`.
- `/api/inject` wired to the simulator.
- Person A joins here on the recommendation rules (FR19).

### Phase 3 - Dashboard (4-14h, starts in parallel)
**Owner:** Person C · **Exit:** all five dashboard requirements work against the live API.

- FR13-FR17.
- Build against mocked responses first, switch to the real API at hour 8.
- Person D pairs here from hour 10.

### Phase 4 - Integration (14-18h)
**Owner:** whole team · **Exit:** end-to-end demo runs twice without a manual fix.

- Connect everything, fix the seams.
- Run the full demo script three times.
- **Feature freeze at hour 18.** Nothing new after this.

### Phase 5 - Story and submission (18-21h)
**Owner:** Person D · **Exit:** README, screenshots, and a rehearsed 5-minute demo.

- README with architecture diagram, detection method, and the score line.
- Screenshots of normal state and alert state.
- Rehearse the demo out loud, twice, timed.

### Phase 6 - Buffer (21-24h)

- Sleep in rotation, 2 people at a time.
- Fix only what breaks in rehearsal.
- Submit with at least an hour spare.

## 9. Roles

| Person | Owns | Never does |
|---|---|---|
| A | Simulator, data, recommendations | Frontend |
| B | API, detection, DB | Dashboard styling |
| C | Dashboard, charts, UX | Detection logic |
| D | Integration, README, demo script, submission | New features after hour 18 |

One person is the **integrator** and is the only one who merges to `main`.

## 10. Demo script (5 minutes)

1. **0:00** - Open the dashboard. Six buildings, all green. "This is a simulated campus network, 30 days of hourly meter data."
2. **0:40** - Point at the 30-day chart. "Normal rhythm: morning and evening peaks, quieter weekends."
3. **1:20** - Show the detection score. "Eleven faults planted, eleven caught. Two decoys, real extra use, correctly left alone. Zero false positives across 14 alerts."
4. **2:00** - Press **Jump to 02:00**, then **Inject leak** on Academic Block. The alert appears in under 2 seconds: "Overnight draw 95 L/h above the norm for 5 hours."
5. **3:00** - Open the alert, show the reading that triggered it, and the recommendation: "Inspect the riser."
6. **3:40** - Show the 7-day forecast and read the change straight off the endpoint. Whatever the number is, say that number, not a remembered one.
7. **4:20** - Close on the honest limit: "This runs on simulated data. The detector is built on minimum night flow, the method real utilities use, so it transfers to real meters."

## 11. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Venue wifi dies | Demo dead | Everything local, SQLite, no CDN fonts or charts |
| Integration eats the night | No working demo | Contract written in hour 1; feature freeze at hour 18 |
| One person's laptop dies | Lost work | Push every hour, no exceptions |
| Leak injected at 11:00 never fires (night window) | Demo dies on stage | Simulated clock plus Jump to 02:00, tested in rehearsal |
| Detector over-alerts on stage | Looks broken | Use the seeded data that scores zero false positives; never inject a fault you have not tested |
| Team runs out of energy | Mistakes at 3am | Sleep in pairs from hour 18 |

## 12. Stretch (only if Phase 4 is green)

- WebSocket instead of polling.
- Water-loss estimate in litres and rupees per month.
- Pressure sensor simulation to separate leak from genuine use.
- Export a PDF daily report.
