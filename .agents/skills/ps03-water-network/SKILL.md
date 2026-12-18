---
name: ps03-water-network
description: Builds and extends the PS03 Smart Water Management and Leakage Detection app - a Next.js dashboard over a simulated multi-building water network with leak, burst and tank-overflow detection. Use when adding detection rules, API routes, simulator changes, dashboard components or charts for this project.
---

# PS03 water network

## Goal

A single-page operator dashboard over a simulated multi-building water network. It shows live flow and tank level per building, detects leaks, bursts and tank overflow from the meter data, raises alerts with a plain-language reason, forecasts demand, and recommends what to fix.

The problem statement is explicit that **no physical sensors are required**. Everything is simulated. Do not add hardware code, serial ports, Arduino, MQTT brokers or device pairing.

## Stack - fixed, do not substitute

- Next.js (App Router) + TypeScript strict
- Tailwind CSS + shadcn/ui components
- Charts: Recharts (already in the repo)
- Database: **SQLite via better-sqlite3**, one file at `data/water.db`
- No Supabase, no external API, no cloud service

Rationale: the demo must survive the venue wifi dying. If a task seems to need a network call, it does not.

## Layout

```
app/page.tsx                 dashboard
app/api/buildings/route.ts   list buildings + latest reading
app/api/readings/route.ts    time series, ?building=BLD-C&hours=24
app/api/alerts/route.ts      alerts, newest first
app/api/forecast/route.ts    7-day demand per building
app/api/inject/route.ts      POST, inject a fault and return the new alerts
lib/db.ts                    SQLite connection + query helpers
lib/detector.ts              the detection rules (below)
lib/forecast.ts              weekday/hour profile forecast
lib/recommendations.ts       alert -> plain-language advice
components/                  BuildingCard, FlowChart, TankChart, AlertFeed, AlertDetail, InjectFaultButton
data/water.db                seeded database, committed
```

## Detection rules - the heart of the project

Two references, and the stricter one wins. Take `min(adaptive, fixed)` for every hour.

1. **Adaptive norm** - the median of the same hour on the **same day type** (weekday or weekend) over the previous 14 days, using the last 4 matching days. Matching the day type matters: comparing a Saturday to a Friday looks like an anomaly when it is just a quiet campus.
2. **Fixed commissioning baseline** - the median flow per (day type, hour) over the first **seven clean days**. A leak that runs for weeks slowly becomes part of the adaptive norm; the fixed baseline does not drift, so it is what keeps a long leak visible.

Warm-up: no alert may fire in the first seven days, for any rule, including the tank rule. That window is what the baseline is built from.

Then:

| Type | Rule |
|---|---|
| `BURST` | Flow more than 2x base demand above the reference, at any hour. Checked **first**. |
| `LEAK` | Between 01:00 and 05:00, flow more than 25% of base demand above the reference, for 3 or more consecutive hours, and not already part of a burst run |
| `TANK_OVERFLOW` | Tank level at 99% or above for 2 or more consecutive hours |

**Precedence:** a burst wins. If a run already qualified as `BURST`, do not also emit a `LEAK` for those hours. A big leak would otherwise be reported twice.

`base demand` for a building = `occupancy * 0.9` litres/hour. **Units are litres per hour (L/h) everywhere in this project.** No other unit appears anywhere - not L/min, not m3/h.

Minimum night flow is the method real water utilities use: at night legitimate demand is near zero, so any sustained draw is water leaving the system. Keep this rule. Do not replace it with a black-box model - it is explainable in a viva, and that is worth more than two points of accuracy.

Every alert must carry: `building_id`, `building_name`, `start`, `hours`, `type`, `severity`, `detail`. The `detail` is one sentence a non-engineer can act on, e.g. "Overnight draw 95 L/h above the norm for 5h - water leaving the system while nobody uses it".

### Demo clock - read this before building the inject button

A leak alert can only fire between 01:00 and 05:00. If you inject a leak at 11:00 in front of judges, **nothing happens**. That is the single most likely way this demo dies.

So the app carries a simulated clock:

- The dashboard shows the simulated time, and a **Jump to 02:00** control that moves the clock to the next 02:00 in the seeded timeline.
- `POST /api/inject` writes the fault at the simulated clock's hour, runs detection on the tail, writes the alerts, and **returns those alerts in its own response**.
- The frontend renders the returned alerts immediately and then refetches. Do not wait for a polling cycle to notice - a 5 second poll spends the whole 5 second budget.

## Data model

```
buildings(id, name, occupancy, tank_litres, kind)
readings(id, building_id, ts, flow_lph, tank_level_pct, hour, weekday)
alerts(id, building_id, start_ts, hours, type, severity, detail)
```

`readings` holds 30 days x 24 hours x 6 buildings = 4320 rows. Seed it once from the Python simulator's CSV; do not regenerate on every request.

## Conventions

- Server components by default; `"use client"` only where state or an event handler is needed.
- All API routes return `{ ok: true, data }` or `{ ok: false, error }`. Never throw a raw error to the client.
- Numbers on screen: flow to 1 decimal, litres to 0 decimals with thousands separators.
- Severity colours: `critical` red, `high` orange, `medium` amber, `low` slate.
- No emoji in the UI. Use `lucide-react` icons.
- Every component that fetches gets a loading skeleton and an empty state.

## Constraints

- Do not add dependencies that need a network at runtime (no Supabase, no Firebase, no hosted DB).
- Do not remove the detector rules to make a test pass.
- Do not invent numbers in the UI. Every figure comes from the database.
- Do not add authentication. There is one operator and the demo is 5 minutes long.
- Do not rewrite the whole app in one change. Small, working increments.

## Definition of done for any change

1. `npm run build` passes with no TypeScript errors.
2. The dashboard loads at `localhost:3000` and shows real data.
3. If detection logic changed, run the scoring script and report caught / missed / false positives against the planted faults.
