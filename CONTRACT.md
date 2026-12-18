# AquaTwin — Data & API Contract

Source of truth: [docs/PRD.md](docs/PRD.md) (v2.2, §11).  
Mock fixtures for frontend development prior to M3:
- [`fixtures/live_frame.json`](fixtures/live_frame.json)
- [`fixtures/alert.json`](fixtures/alert.json)

---

## 1. Sensor Payload JSON

Published each 5-minute simulated tick (`S10`) and persisted in `readings`.  
Standard flow meter hardware is **YF-B5 (1–60 L/min)**; level sensor is **JSN-SR04T**; pressure is **0–1.2 MPa analog transducer**.

### 1.1 Flow Sensor (`type: "flow"`)

Used by main meter `M0`, zone meters `Z1`, `Z2`, building inlet meters `B1`–`B6`, and building outlet meters `C1`–`C6`.

```json
{
  "sensor_id": "B3",
  "type": "flow",
  "node": "canteen_inlet",
  "ts": "2026-12-18T02:35:00Z",
  "value": 42.5,
  "unit": "L/min",
  "pressure_bar": 2.4,
  "valve": "OPEN",
  "battery": 98
}
```

### 1.2 Pressure Sensor (`type: "pressure"`)

Used by building inlet pressure transducers `PR1`–`PR6`.

```json
{
  "sensor_id": "PR3",
  "type": "pressure",
  "node": "canteen_inlet",
  "ts": "2026-12-18T02:35:00Z",
  "value": 2.4,
  "unit": "bar",
  "pressure_bar": 2.4,
  "valve": "OPEN",
  "battery": 97
}
```

### 1.3 Tank Level Sensor (`type: "level"`)

Used by rooftop tank ultrasonic level sensors `L1`–`L6`.

```json
{
  "sensor_id": "L3",
  "type": "level",
  "node": "canteen_tank",
  "ts": "2026-12-18T02:35:00Z",
  "value": 63.0,
  "unit": "%",
  "pressure_bar": null,
  "valve": "OPEN",
  "battery": 99
}
```

---

## 2. WebSocket `/ws/live` Frame

Pushed at **most 10 frames per second (100 ms timer)** regardless of simulation speed (`1x`, `12x`, `60x`).  
`sensors` holds all 27 sensors (`M0`, `Z1`, `Z2`, `B1`–`B6`, `C1`–`C6`, `L1`–`L6`, `PR1`–`PR6`).  
`valves` holds all 8 valves (`V-A`, `V-B`, `V-1`–`V-6`).  
`new_alerts` and `new_actions` contain only items generated since the previous emitted frame.

```json
{
  "sim_time": "2026-12-18T02:35:00Z",
  "speed": 12,
  "sensors": {
    "M0": {
      "sensor_id": "M0",
      "type": "flow",
      "node": "pump_p1",
      "ts": "2026-12-18T02:35:00Z",
      "value": 103.4,
      "unit": "L/min",
      "pressure_bar": 3.1,
      "valve": "OPEN",
      "battery": 100
    },
    "Z1": {
      "sensor_id": "Z1",
      "type": "flow",
      "node": "zone_a_meter",
      "ts": "2026-12-18T02:35:00Z",
      "value": 70.9,
      "unit": "L/min",
      "pressure_bar": 2.75,
      "valve": "OPEN",
      "battery": 99
    },
    "B2": {
      "sensor_id": "B2",
      "type": "flow",
      "node": "hostel_b_inlet",
      "ts": "2026-12-18T02:35:00Z",
      "value": 0.0,
      "unit": "L/min",
      "pressure_bar": 0.4,
      "valve": "CLOSED",
      "battery": 98
    },
    "PR2": {
      "sensor_id": "PR2",
      "type": "pressure",
      "node": "hostel_b_inlet",
      "ts": "2026-12-18T02:35:00Z",
      "value": 0.4,
      "unit": "bar",
      "pressure_bar": 0.4,
      "valve": "CLOSED",
      "battery": 97
    },
    "L2": {
      "sensor_id": "L2",
      "type": "level",
      "node": "hostel_b_tank",
      "ts": "2026-12-18T02:35:00Z",
      "value": 68.0,
      "unit": "%",
      "pressure_bar": null,
      "valve": "CLOSED",
      "battery": 99
    },
    "B3": {
      "sensor_id": "B3",
      "type": "flow",
      "node": "canteen_inlet",
      "ts": "2026-12-18T02:35:00Z",
      "value": 42.5,
      "unit": "L/min",
      "pressure_bar": 2.4,
      "valve": "OPEN",
      "battery": 98
    }
  },
  "valves": {
    "V-A": "OPEN",
    "V-B": "OPEN",
    "V-1": "OPEN",
    "V-2": "CLOSED",
    "V-3": "OPEN",
    "V-4": "OPEN",
    "V-5": "OPEN",
    "V-6": "OPEN"
  },
  "pump": "ON",
  "new_alerts": [
    {
      "id": "ALT-0001",
      "type": "burst",
      "severity": "critical",
      "location": "PIPE-2",
      "start": "2026-12-18T02:30:00Z",
      "duration": 5,
      "litres_lost": 290.0,
      "rupees_lost": 7.25,
      "explanation": "Burst on Hostel B inlet (PIPE-2): flow spiked to 58.0 L/min (3.2x baseline) and pressure dropped 0.9 bar.",
      "trigger_readings": [
        {
          "ts": "2026-12-18T02:30:00Z",
          "sensor_id": "B2",
          "value": 58.0,
          "pressure_bar": 1.5,
          "baseline": 18.1
        },
        {
          "ts": "2026-12-18T02:30:00Z",
          "sensor_id": "PR2",
          "value": 1.5,
          "pressure_bar": 1.5,
          "baseline": 2.4
        }
      ],
      "action_taken": "Closed valve V-2 automatically",
      "status": "mitigated"
    }
  ],
  "new_actions": [
    {
      "id": "ACT-0001",
      "alert_id": "ALT-0001",
      "ts": "2026-12-18T02:35:00Z",
      "action_type": "close_valve",
      "target": "V-2",
      "new_state": "CLOSED",
      "reason": "Auto-response R1: burst detected on PIPE-2",
      "litres_saved": 290.0
    }
  ]
}
```

---

## 3. REST Endpoints (PRD §11)

### 3.1 `GET /api/network`
Returns nodes, pipes, valves, sensors, buildings, and 3D positions (from `backend/network.json`).

- **Query params:** none
- **Example response:**
```json
{
  "pump": { "id": "P1", "name": "Main Booster Pump", "node_id": "pump_p1", "state": "ON" },
  "buildings": [
    { "id": "BLD-1", "name": "Hostel A", "zone": "A", "type": "residential", "occupancy": 140, "tank_capacity_l": 6000 }
  ],
  "nodes": [
    { "id": "pump_p1", "name": "Pump P1 & Main Meter", "kind": "pump", "zone": "trunk", "position": { "x": -16, "y": 0, "z": 0 } }
  ],
  "pipes": [
    { "id": "T1", "name": "Trunk Pipe T1", "from": "pump_p1", "to": "junction_trunk", "zone": "trunk", "level": "trunk", "diameter_mm": 100, "length_m": 40, "k": 0.00004, "valve_id": null, "upstream_sensor": "M0", "downstream_sensor": null }
  ],
  "valves": [
    { "id": "V-1", "name": "Hostel A Inlet Valve", "pipe_id": "PIPE-1", "node_id": "hostel_a_inlet", "default_state": "OPEN" }
  ],
  "sensors": [
    { "id": "B1", "type": "flow", "node_id": "hostel_a_inlet", "building_id": "BLD-1", "unit": "L/min", "hardware": "YF-B5", "min_range": 1, "max_range": 60 }
  ]
}
```

### 3.2 `GET /api/state`
Returns the latest simulation snapshot.

- **Query params:** none
- **Example response:**
```json
{
  "sim_time": "2026-12-18T02:35:00Z",
  "speed": 12,
  "paused": false,
  "pump": "ON",
  "sensors": {
    "M0": { "sensor_id": "M0", "type": "flow", "node": "pump_p1", "ts": "2026-12-18T02:35:00Z", "value": 103.4, "unit": "L/min", "pressure_bar": 3.1, "valve": "OPEN", "battery": 100 },
    "B3": { "sensor_id": "B3", "type": "flow", "node": "canteen_inlet", "ts": "2026-12-18T02:35:00Z", "value": 42.5, "unit": "L/min", "pressure_bar": 2.4, "valve": "OPEN", "battery": 98 }
  },
  "valves": { "V-A": "OPEN", "V-B": "OPEN", "V-1": "OPEN", "V-2": "CLOSED", "V-3": "OPEN", "V-4": "OPEN", "V-5": "OPEN", "V-6": "OPEN" },
  "new_alerts": [],
  "new_actions": [],
  "active_faults": [
    { "id": "FLT-0001", "type": "burst", "target": "PIPE-2", "magnitude": 55.0, "start_tick": 8646, "end_tick": 8652 }
  ]
}
```

### 3.3 `GET /api/readings`
Returns time-series history for a sensor.

- **Query params:**
  - `sensor` (string, required) — sensor ID, e.g. `B3`
  - `from` (string, optional) — ISO-8601 UTC start timestamp
  - `to` (string, optional) — ISO-8601 UTC end timestamp
  - `res` (string, optional) — resolution (`5m` | `1h` | `1d`, default `5m`)
- **Example request:** `GET /api/readings?sensor=B3&from=2026-12-18T02:00:00Z&to=2026-12-18T02:35:00Z&res=5m`
- **Example response:**
```json
{
  "sensor_id": "B3",
  "res": "5m",
  "count": 2,
  "readings": [
    { "ts": "2026-12-18T02:30:00Z", "sensor_id": "B3", "value": 41.9, "pressure": 2.42, "valve": "OPEN" },
    { "ts": "2026-12-18T02:35:00Z", "sensor_id": "B3", "value": 42.5, "pressure": 2.4, "valve": "OPEN" }
  ]
}
```

### 3.4 `GET /api/alerts`
Returns alerts ordered newest first.

- **Query params:**
  - `status` (string, optional) — filter by `open`, `mitigated`, `resolved`, or `all` (default `all`)
- **Example request:** `GET /api/alerts?status=mitigated`
- **Example response:**
```json
{
  "alerts": [
    {
      "id": "ALT-0001",
      "type": "burst",
      "severity": "critical",
      "location": "PIPE-2",
      "start": "2026-12-18T02:30:00Z",
      "duration": 5,
      "litres_lost": 290.0,
      "rupees_lost": 7.25,
      "explanation": "Burst on Hostel B inlet (PIPE-2): flow spiked to 58.0 L/min (3.2x baseline) and pressure dropped 0.9 bar.",
      "trigger_readings": [
        { "ts": "2026-12-18T02:30:00Z", "sensor_id": "B2", "value": 58.0, "pressure_bar": 1.5, "baseline": 18.1 }
      ],
      "action_taken": "Closed valve V-2 automatically",
      "status": "mitigated"
    }
  ]
}
```

### 3.5 `GET /api/alerts/{id}`
Returns one alert object with its triggering readings.

- **Query params:** none
- **Example request:** `GET /api/alerts/ALT-0001`
- **Example response:**
```json
{
  "id": "ALT-0001",
  "type": "burst",
  "severity": "critical",
  "location": "PIPE-2",
  "start": "2026-12-18T02:30:00Z",
  "duration": 5,
  "litres_lost": 290.0,
  "rupees_lost": 7.25,
  "explanation": "Burst on Hostel B inlet (PIPE-2): flow spiked to 58.0 L/min (3.2x baseline) and pressure dropped 0.9 bar.",
  "trigger_readings": [
    { "ts": "2026-12-18T02:25:00Z", "sensor_id": "B2", "value": 18.1, "pressure_bar": 2.4, "baseline": 18.1 },
    { "ts": "2026-12-18T02:30:00Z", "sensor_id": "B2", "value": 58.0, "pressure_bar": 1.5, "baseline": 18.1 }
  ],
  "action_taken": "Closed valve V-2 automatically",
  "status": "mitigated"
}
```

### 3.6 `POST /api/inject`
Injects a fault from the Chaos panel (`S8`).

- **Query params:** none
- **Request body:** `{ "type": "burst", "target": "PIPE-2", "magnitude": 55.0, "duration": 6 }`
  - `type`: `"leak" | "burst" | "overflow" | "tap_left_open" | "sensor_fault" | "supply_cut"`
  - `target`: pipe ID (`PIPE-2`, `ZA`, `T1`), tank/building ID (`BLD-2`), sensor ID (`B3`), or `"campus"` for `supply_cut`
  - `magnitude`: number (L/min for leak/burst, `%` for supply_cut) or string mode for `sensor_fault` (`"flatline" | "spike" | "dropout"`)
  - `duration`: integer duration in 5-minute ticks
- **Example response:**
```json
{
  "ok": true,
  "fault_id": "FLT-0001",
  "type": "burst",
  "target": "PIPE-2",
  "magnitude": 55.0,
  "start_tick": 8646,
  "end_tick": 8652,
  "active_faults": [
    { "id": "FLT-0001", "type": "burst", "target": "PIPE-2", "magnitude": 55.0, "start_tick": 8646, "end_tick": 8652 }
  ]
}
```

### 3.7 `POST /api/valves/{id}`
Manual valve override (`R4`).

- **Query params:** none
- **Request body:** `{ "state": "CLOSED" }` (`"OPEN"` or `"CLOSED"`)
- **Example request:** `POST /api/valves/V-2`
- **Example response:**
```json
{
  "ok": true,
  "valve_id": "V-2",
  "state": "CLOSED",
  "action": {
    "id": "ACT-0002",
    "alert_id": null,
    "ts": "2026-12-18T02:36:00Z",
    "action_type": "manual_valve",
    "target": "V-2",
    "new_state": "CLOSED",
    "reason": "Manual operator override via UI",
    "litres_saved": 0.0
  }
}
```

### 3.8 `POST /api/sim`
Controls simulation clock (`S2`).

- **Query params:** none
- **Request body:** `{ "speed": 12, "paused": false, "jump_to": "02:00" }` (all fields optional)
- **Example response:**
```json
{
  "ok": true,
  "sim_time": "2026-12-18T02:00:00Z",
  "speed": 12,
  "paused": false
}
```

### 3.9 `POST /api/reset`
Resets simulation, active faults, alerts, and actions back to the clean seeded state without restarting the server.

- **Query params:** none
- **Request body:** none
- **Example response:**
```json
{
  "ok": true,
  "sim_time": "2026-12-18T00:00:00Z",
  "speed": 12,
  "paused": false,
  "message": "Reset to clean seeded state"
}
```

### 3.10 `GET /api/forecast`
Returns 7-day demand forecast (`A1`) and MAPE accuracy (`A2`).

- **Query params:**
  - `building` (string, optional) — building ID (`BLD-1`–`BLD-6`) or `campus` (default `campus`)
- **Example request:** `GET /api/forecast?building=BLD-1`
- **Example response:**
```json
{
  "building_id": "BLD-1",
  "mape_pct": 6.8,
  "tariff_inr_per_kl": 25.0,
  "actual_last_7d": [
    { "date": "2026-12-11", "litres": 24120.0 },
    { "date": "2026-12-17", "litres": 24480.0 }
  ],
  "forecast_next_7d": [
    { "date": "2026-12-18", "predicted_litres": 24610.0, "lower_litres": 22150.0, "upper_litres": 27070.0, "predicted_rupees": 615.25 }
  ]
}
```

### 3.11 `GET /api/recommendations`
Returns rule-generated plain-language recommendations (`A3`).

- **Query params:** none
- **Example response:**
```json
{
  "tariff_inr_per_kl": 25.0,
  "recommendations": [
    {
      "id": "REC-001",
      "category": "night_use",
      "building_id": "BLD-2",
      "title": "Check flush valves in Hostel B",
      "detail": "Hostel B's night use is 28% above the campus average. Check the flush valves.",
      "estimated_litres_saved_per_day": 1450.0,
      "estimated_rupees_saved_per_month": 1087.5,
      "priority": "high"
    },
    {
      "id": "REC-002",
      "category": "tank_schedule",
      "building_id": "campus",
      "title": "Shift tank refill to off-peak hours",
      "detail": "Fill tanks between 23:00 and 05:00 to cut the peak pump load.",
      "estimated_litres_saved_per_day": 0.0,
      "estimated_rupees_saved_per_month": 0.0,
      "priority": "medium"
    }
  ]
}
```

### 3.12 `GET /api/score`
Returns benchmark accuracy metrics (`E1`–`E3`) and per-building water saving scores (`A6`).

- **Query params:** none
- **Example response:**
```json
{
  "run_id": 1,
  "created_at": "2026-12-18T01:00:00Z",
  "scenarios": 100,
  "window_days": 7,
  "overall": { "precision": 0.94, "recall": 0.91, "f1": 0.92, "mean_ttd_minutes": 9.4 },
  "by_fault_type": [
    { "fault_type": "burst", "precision": 0.98, "recall": 0.97, "f1": 0.97, "mean_ttd_minutes": 5.0 },
    { "fault_type": "leak", "precision": 0.92, "recall": 0.89, "f1": 0.90, "mean_ttd_minutes": 15.0 }
  ],
  "baseline_naive": {
    "overall": { "precision": 0.61, "recall": 0.72, "f1": 0.66, "mean_ttd_minutes": 28.5 },
    "by_fault_type": [
      { "fault_type": "burst", "precision": 0.75, "recall": 0.88, "f1": 0.81, "mean_ttd_minutes": 10.0 },
      { "fault_type": "leak", "precision": 0.48, "recall": 0.56, "f1": 0.52, "mean_ttd_minutes": 45.0 }
    ]
  },
  "water_saving_scores": { "campus": 84, "BLD-1": 88, "BLD-2": 72, "BLD-3": 85, "BLD-4": 90, "BLD-5": 89, "BLD-6": 86 }
}
```

### 3.13 `GET /api/supply` & `POST /api/supply`
Reads or updates fair-supply mode (`A5`).

- **`GET /api/supply` Query params:** none
- **`POST /api/supply` Request body:** `{ "supply_limit_pct": 60, "fair_mode": true }`
- **Example response (both GET and POST):**
```json
{
  "supply_limit_pct": 60,
  "fair_mode": true,
  "total_available_lpm": 108.0,
  "buildings": [
    { "building_id": "BLD-1", "name": "Hostel A", "occupancy": 140, "needed_lpm": 32.0, "delivered_lpm": 19.8, "tail_end_index": 0.62 },
    { "building_id": "BLD-2", "name": "Hostel B", "occupancy": 120, "needed_lpm": 27.5, "delivered_lpm": 17.0, "tail_end_index": 0.62 },
    { "building_id": "BLD-3", "name": "Canteen", "occupancy": 160, "needed_lpm": 36.0, "delivered_lpm": 22.6, "tail_end_index": 0.63 }
  ]
}
```

---

## 4. Alert Object Schema

Every alert object (in `fixtures/alert.json`, `new_alerts`, `/api/alerts`, and `/api/alerts/{id}`) has these 12 fields:

| Field | Type | Description |
|---|---|---|
| `id` | `string` | Unique alert ID (e.g. `"ALT-0001"`) |
| `type` | `string` | `"leak" \| "burst" \| "overflow" \| "dry_run" \| "tap_left_open" \| "sensor_fault"` |
| `severity` | `string` | `"critical" \| "high" \| "medium" \| "low" \| "info"` |
| `location` | `string` | Canonical pipe, building, or sensor ID (e.g. `"PIPE-2"`, `"ZA"`, `"BLD-2"`, `"B3"`) |
| `start` | `string` | ISO-8601 UTC start time |
| `duration` | `number` | Duration in simulated minutes (multiples of 5) |
| `litres_lost` | `number` | Cumulative litres lost |
| `rupees_lost` | `number` | Cumulative ₹ lost (default tariff ₹25/kL = ₹0.025/L) |
| `explanation` | `string` | Plain-English one-line explanation |
| `trigger_readings` | `array` | List of reading objects `{ ts, sensor_id, value, pressure_bar, baseline }` that triggered the alert |
| `action_taken` | `string \| null` | Automatic response description (e.g. `"Closed valve V-2 automatically"`), or `null` |
| `status` | `string` | `"open" \| "mitigated" \| "resolved"` |

---

## 5. Database Tables (`data/water.db`, SQLite)

All tables created by `backend/seed.py` via stdlib `sqlite3`:

| Table | Columns | Indexes |
|---|---|---|
| `nodes` | `id`, `name`, `kind`, `zone`, `building_type`, `occupancy`, `tank_capacity_l`, `pos_x`, `pos_y`, `pos_z` | `PRIMARY KEY (id)` |
| `pipes` | `id`, `name`, `from_node`, `to_node`, `zone`, `level`, `diameter_mm`, `length_m`, `k`, `valve_id`, `upstream_sensor`, `downstream_sensor` | `PRIMARY KEY (id)` |
| `sensors` | `id`, `type`, `node_id`, `unit`, `hardware`, `min_range`, `max_range`, `building_id` | `PRIMARY KEY (id)` |
| `readings` | `id`, `ts`, `sensor_id`, `value`, `pressure`, `valve` | `idx_readings_sensor_ts (sensor_id, ts)`, `idx_readings_ts (ts)` |
| `alerts` | `id`, `type`, `severity`, `location`, `start`, `duration`, `litres_lost`, `rupees_lost`, `explanation`, `trigger_readings`, `action_taken`, `status` | `PRIMARY KEY (id)` |
| `actions` | `id`, `alert_id`, `ts`, `action_type`, `target`, `new_state`, `reason`, `litres_saved` | `PRIMARY KEY (id)` |
| `faults` | `id`, `type`, `target`, `magnitude`, `start_tick`, `end_tick`, `start_ts`, `end_ts`, `source` | `PRIMARY KEY (id)` |
| `benchmark_runs` | `id`, `created_at`, `scenarios`, `window_days`, `precision`, `recall`, `f1`, `mean_ttd_minutes`, `details_json` | `PRIMARY KEY (id)` |
