export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

export interface BuildingSpec {
  id: string;
  name: string;
  zone: string;
  type: string;
  occupancy: number;
  tank_capacity_l: number;
  inlet_node: string;
  tank_node: string;
  outlet_node: string;
  inlet_pipe: string;
  valve_id: string;
  sensors: {
    inlet_flow: string;
    outlet_flow: string;
    level: string;
    pressure: string;
  };
  position: Vec3;
  dimensions: {
    width: number;
    height: number;
    depth: number;
  };
}

export interface NodeSpec {
  id: string;
  name: string;
  kind: string;
  zone: string;
  building_id: string | null;
  building_type: string | null;
  occupancy: number | null;
  tank_capacity_l: number | null;
  position: Vec3;
}

export interface PipeSpec {
  id: string;
  name: string;
  from: string;
  to: string;
  zone: string;
  level: string;
  diameter_mm: number;
  length_m: number;
  k: number;
  valve_id: string | null;
  upstream_sensor: string | null;
  downstream_sensor: string | null;
  waypoints: [number, number, number][];
}

export interface ValveSpec {
  id: string;
  name: string;
  pipe_id: string;
  node_id: string;
  zone: string;
  default_state: "OPEN" | "CLOSED";
  position: Vec3;
}

export interface SensorSpec {
  id: string;
  type: "flow" | "pressure" | "level";
  node_id: string;
  building_id: string | null;
  zone: string;
  unit: string;
  hardware: string;
  min_range: number;
  max_range: number;
}

export interface PumpSpec {
  id: string;
  name: string;
  node_id: string;
  default_state: "ON" | "OFF";
  supply_pressure_bar: number;
  position: Vec3;
}

export interface NetworkConfig {
  name: string;
  version: string;
  tick_minutes: number;
  tariff_inr_per_kl: number;
  pump: PumpSpec;
  buildings: BuildingSpec[];
  nodes: NodeSpec[];
  pipes: PipeSpec[];
  valves: ValveSpec[];
  sensors: SensorSpec[];
}

export interface SensorReading {
  sensor_id: string;
  type: string;
  node: string;
  ts: string;
  value: number | null;
  unit: string;
  pressure_bar: number | null;
  valve: string | null;
  battery: number;
}

export interface TriggerReading {
  ts: string;
  sensor_id: string;
  value: number | null;
  pressure_bar: number | null;
  baseline: number | null;
}

export interface AlertItem {
  id: string;
  type: string;
  severity: string;
  location: string;
  start: string;
  duration: number;
  litres_lost: number;
  rupees_lost: number;
  explanation: string;
  trigger_readings: TriggerReading[];
  action_taken: string | null;
  status: string;
}

export interface ActionItem {
  id: string;
  alert_id: string | null;
  ts: string;
  action_type: string;
  target: string;
  new_state: string;
  reason: string;
  litres_saved: number;
}

export interface LiveFrame {
  sim_time: string;
  speed: number;
  sensors: Record<string, SensorReading>;
  valves: Record<string, "OPEN" | "CLOSED">;
  pump: "ON" | "OFF";
  new_alerts: AlertItem[];
  new_actions: ActionItem[];
}
