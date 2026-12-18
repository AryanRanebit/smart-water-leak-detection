# PS03 build prompts - paste into Antigravity one at a time

Ten prompts, in order. Each one produces something that runs. **Commit after every prompt.** If a prompt breaks the app, `git reset --hard` and try again with a smaller ask - do not carry a broken state forward.

Before you start: copy `.agents/skills/ps03-water-network/SKILL.md` into the repo at that exact path. Antigravity loads it automatically and every prompt below gets the conventions for free.

---

## P1 - Get the base running and strip it

```
I am starting a hackathon project called PS03, a smart water management and leakage detection dashboard.
I am reusing the UI shell of my own earlier project, BlueMonitor, which is Next.js + TypeScript + Tailwind + shadcn/ui.

Do this:
1. Copy the current project to a new folder and make sure `npm install` and `npm run dev` work.
2. Delete the entire JalGyan education section: HeroSection, CaseStudies, CountdownTimer, MicroplasticBody, VideoLibrary, PurificationCalculator, scroll-expansion-hero, and the root page that renders them.
3. Remove the now-unused dependencies: gsap, three, react-player, @tremor/react, leaflet, react-leaflet, @supabase/*.
4. Replace app/page.tsx with a minimal placeholder that says "PS03 Water Network" and nothing else.
5. Keep the shadcn ui primitives, Tailwind config, layout and Navigation.

Do not add any new feature yet. Do not touch the ui/ components.
Report: what you deleted, what still builds, and the exact command to start the app.
```

**Check:** `npm run build` passes, `localhost:3000` shows the placeholder, bundle is much smaller than before.

---

## P2 - Data layer and seed

```
Now build the data layer for PS03. Read the ps03-water-network skill for the schema.

1. Install better-sqlite3 and its types.
2. Create lib/db.ts: opens data/water.db, creates the three tables (buildings, readings, alerts) if they do not exist, exports typed query helpers.
3. Create scripts/seed.ts. It reads data/readings.csv (which I will put there) and inserts all rows plus the six buildings. Buildings: BLD-A Hostel Block A (residential, 120 occupants, 5000 L tank), BLD-B Hostel Block B (residential, 95, 5000), BLD-C Academic Block (academic, 300, 8000), BLD-D Admin Block (academic, 60, 3000), BLD-E Canteen (canteen, 150, 4000), BLD-F Workshop (workshop, 40, 2500).
4. The CSV columns are: timestamp, building_id, building_name, flow_lph, tank_level_pct, hour, weekday, planted_anomaly.
5. Add npm scripts: "seed" and "db:reset".
6. Add data/water.db to .gitignore but commit data/readings.csv.

Do not build any UI or API yet. Report the row count after seeding and one sample query result.
```

**Check:** `npm run seed` prints 4320 rows inserted. `data/water.db` exists.

---

## P3 - Detector and its score

```
Implement the detection logic in TypeScript at lib/detector.ts, exactly as the ps03-water-network skill describes.

Two references per hour, and take the stricter one (min):
1. adaptive: median of the same hour on the same day type (weekday vs weekend) over the previous 14 days, using the last 4 matching days.
2. fixed: median flow per (day type, hour) over the first 7 clean days.

Rules, in this order:
BURST first: flow > reference + 2 * baseDemand, any hour.
LEAK next: hour 01-05, flow > reference + 0.25 * baseDemand, 3+ consecutive hours, skipping any hour already inside a burst run.
TANK_OVERFLOW: tank_level_pct >= 99 for 2+ consecutive hours.
baseDemand = occupancy * 0.9. Units are L/h everywhere.
No alert may fire in the first 7 days (warm-up), for any rule.

Then write scripts/score.ts. It runs the detector over the seeded data and prints:
- every planted fault episode with CAUGHT or MISSED
- the score, caught over total
- the two decoys (a canteen wash cycle and an exam week, both real extra use that is not a fault) and whether the detector stayed silent on them
- the count of alerts that sit on no planted fault

Expected result with the shipped data: 11/11 caught, 2/2 decoys silent, 0 false positives out of 14 alerts. If you get something different, fix the logic, do not widen the thresholds until it passes.
```

**Check:** the score line reads 11/11 caught, 0 false positives.

---

## P4 - API routes

```
Now add the API routes, following the contract in the ps03-water-network skill. All return { ok, data } or { ok, error }.

- GET /api/buildings -> each building with its latest reading and current status (normal | warning | critical)
- GET /api/readings?building=BLD-C&hours=24 -> time series for that window
- GET /api/alerts?limit=50 -> alerts newest first, joined with building name
- GET /api/forecast?building=BLD-C -> next 7 days, from the weekday/hour mean profile
- POST /api/inject -> body { buildingId, type, hours }. Appends synthetic readings with that fault applied, re-runs the detector on the tail, writes any new alerts, returns them.

Validate inputs and return 400 with a clear message on bad input. No route may throw to the client.
Report the curl output for each route.
```

**Check:** every curl returns real data; injecting a leak returns an alert.

---

## P5 - Dashboard shell and building cards

```
Build the dashboard at app/page.tsx.

- Header: "Water Network" and the total number of active alerts.
- A responsive grid of six BuildingCard components. Each shows: building name, current flow in L/h, tank level as a percentage with a thin progress bar, and a status pill (normal / warning / critical) in the severity colours from the skill.
- A critical card gets a red left border; warning gets amber.
- Loading skeletons while fetching; an empty state if the API returns nothing.

Use server components where possible. Use lucide-react icons, no emoji.
Report a screenshot description of what the page shows at 1280px wide.
```

**Check:** six cards, real numbers, colours match status.

---

## P6 - Charts

```
Add two charts using Recharts, in their own client components.

- FlowChart: flow over the last 24 hours for a building, line chart, with the 7-day norm as a dashed reference line so a spike is visually obvious.
- TankChart: tank level over the last 24 hours, area chart, y axis 0-100.
- Clicking a building card selects it and both charts update.
- Axes labelled, tooltip formatted with units, no chart junk.

Report what the two charts look like with BLD-C selected.
```

**Check:** selecting a building updates both charts.

---

## P7 - Alert feed and detail

```
Add the alert experience.

- AlertFeed: a list beside the cards, newest first. Each row shows severity dot, building name, alert type, relative time ("5h ago"), and the one-line detail. Clicking a row opens a detail panel.
- AlertDetail: a dialog showing the full alert, the readings around it as a small chart with the triggering hours highlighted, and the recommendation text from lib/recommendations.ts.
- lib/recommendations.ts: maps alert type to plain advice, e.g. LEAK -> "Inspect the riser and the supply line for this building. Check for wet ground or a running meter with all taps closed." BURST -> "Isolate the supply and inspect the main line immediately." TANK_OVERFLOW -> "Check the float valve - the inlet is running while the tank is full."
- Empty state: "No alerts in the last 30 days."

Report how the feed and the dialog look.
```

**Check:** clicking an alert opens the detail with its chart and advice.

---

## P8 - Inject fault (the demo button)

```
Add the demo control, and the simulated clock it depends on.

Why the clock matters: a leak alert can only fire between 01:00 and 05:00. If I inject at 11:00 in front of judges, nothing happens. So:

1. Add a simulated clock stored with the app state. The dashboard header shows "Simulated time: <ts>".
2. Add a "Jump to 02:00" button that moves the clock to the next 02:00 in the seeded timeline and refetches.
3. InjectFaultButton: pick a building, pick leak / burst / overflow, press Inject.
4. POST /api/inject writes the fault at the simulated clock's hour, runs the detector on the tail, writes the alerts, and RETURNS those alerts in its own response body.
5. The frontend renders the returned alerts immediately, then refetches. Do not wait for a polling cycle - a 5 second poll spends the entire 5 second budget.
6. Toast: "Leak injected on Academic Block".
7. A small line under the button: "Simulated fault - no physical sensors are used."

Report the exact sequence from pressing the button to the alert appearing on screen, with the measured time, first with the clock at 11:00 (expect: burst and overflow fire, leak does not) and then after Jump to 02:00 (expect: leak fires).
```

**Check:** press Jump to 02:00, inject a leak, alert appears in under 2 seconds.

---

## P9 - Forecast and recommendations panel

```
Add a Forecast section below the dashboard.

- 7-day demand forecast per building as a bar chart, with the total for the week.
- One sentence under it: which building is expected to use the most and by how much versus the last 7 days.
- A "What to fix first" panel: the active alerts ranked by estimated litres lost per day, each with its recommendation.

Report what the section shows and the numbers it produces.
```

**Check:** forecast bars match the seeded profile; the panel ranks alerts sensibly.

---

## P10 - README and submission

```
Write the README for submission. It must include:

1. What it is, one paragraph, no buzzwords. Do not write "AI-powered".
2. A screenshot of the dashboard normal state and one with an active alert.
3. Architecture diagram in ASCII: simulator -> SQLite -> Next.js API -> dashboard.
4. How detection works, with the three rules and why minimum night flow is the right method.
5. The detection score: 11 planted fault episodes, how many caught, the two decoys and whether the detector stayed silent, and the false-positive count. Real numbers from scripts/score.ts, pasted from its output.
6. How to run it: npm install, npm run seed, npm run dev. One line each.
7. Honest limits: simulated data, 7-day baseline can hide a slow leak, no pressure data, no seasonality beyond weekday/weekend.
8. A line saying the UI shell is reused from our own earlier BlueMonitor project, and the detection logic is new.

Keep it factual. No exclamation marks.
Report the final file.
```

**Check:** a stranger can clone, seed and run it from the README alone.

---

## If you fall behind

Cut in this order: forecast (P9), then tank chart (P6), then alert detail chart (P7). Never cut the inject button (P8) or the detection score in the README (P10) - those two are what the demo and the marks rest on.
