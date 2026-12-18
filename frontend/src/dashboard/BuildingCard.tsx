import {
  Activity,
  Droplets,
  Gauge,
  GraduationCap,
  Home,
  Utensils,
  Wrench,
} from "lucide-react";
import { Badge } from "../components/ui/badge";
import { CardWave } from "../components/CardWave";
import { Card, CardContent, CardHeader } from "../components/ui/card";
import type { AlertItem, BuildingSpec, LiveFrame } from "../three/types";

function BuildingIcon({ type }: { type: string }) {
  const cls = "h-4 w-4 text-[#E8F2F8]/70";
  if (type === "residential") return <Home className={cls} />;
  if (type === "canteen") return <Utensils className={cls} />;
  if (type === "academic") return <GraduationCap className={cls} />;
  return <Wrench className={cls} />;
}

export function BuildingCard({
  building,
  frame,
  alerts,
}: {
  building: BuildingSpec;
  frame: LiveFrame;
  alerts: AlertItem[];
}) {
  const inletVal = frame.sensors[building.sensors.inlet_flow]?.value ?? 0;
  const outletVal = frame.sensors[building.sensors.outlet_flow]?.value ?? 0;
  const levelVal = frame.sensors[building.sensors.level]?.value ?? 0;
  const pressVal = frame.sensors[building.sensors.pressure]?.value ?? 0;
  const valveState = frame.valves[building.valve_id] ?? "OPEN";

  const activeAlert = alerts.find(
    (a) =>
      a.status !== "resolved" &&
      (a.location === building.id || a.location === building.inlet_pipe)
  );

  const isCritical =
    activeAlert?.severity === "critical" || activeAlert?.severity === "high";
  const isWarn =
    !isCritical &&
    (activeAlert !== undefined || valveState === "CLOSED" || levelVal >= 95);

  const railColor = isCritical
    ? "bg-[#FF6B5A]"
    : isWarn
      ? "bg-[#F0B53A]"
      : "bg-[#8FD0E8]";

  // Water fill gradient: depth at the bottom, light at the surface.
  const tankGradient =
    activeAlert?.type === "overflow"
      ? "linear-gradient(180deg, #F07A63 0%, #FF6B5A 60%, #A32B18 100%)"
      : levelVal >= 95
        ? "linear-gradient(180deg, #F2C14E 0%, #F0B53A 60%, #8F580B 100%)"
        : "linear-gradient(180deg, #D6EFFA 0%, #A8D8E8 55%, #0B4E8C 100%)";

  return (
    <Card className="relative flex h-full min-h-0 flex-col justify-between overflow-hidden transition-shadow hover:shadow-[0_6px_18px_rgba(25,32,43,0.09)]">
      <div className={`absolute inset-y-0 left-0 w-1.5 ${railColor}`} />

      <CardHeader className="pl-5">
        <div className="flex items-center gap-2 min-w-0">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#E8F2F8]/6">
            <BuildingIcon type={building.type} />
          </div>
          <div className="min-w-0">
            <h3 className="truncate text-sm font-bold tracking-tight text-[#E8F2F8]">
              {building.name}
            </h3>
            <p className="text-[11px] font-medium text-[#E8F2F8]/55">
              Zone {building.zone} · {building.occupancy} people
            </p>
          </div>
        </div>

        <Badge tone={valveState === "CLOSED" ? "critical" : "normal"}>
          {building.valve_id} {valveState}
        </Badge>
      </CardHeader>

      <CardWave tone={activeAlert ? "#FF6B5A" : "#8FD0E8"} />
      <CardContent className="relative flex flex-1 flex-col justify-between gap-2.5 pl-5 pt-1">
        <div className="grid grid-cols-2 gap-2.5">
          <div className="rounded-lg bg-[#E8F2F8]/[0.035] px-2.5 py-2">
            <div className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-[#E8F2F8]/55">
              <Activity className="h-3 w-3 text-[#8FD0E8]" />
              <span>Inlet Flow ({building.sensors.inlet_flow})</span>
            </div>
            <div className="mt-0.5 font-mono text-lg font-bold tabular-nums text-[#E8F2F8]">
              {inletVal.toFixed(1)}{" "}
              <span className="text-xs font-medium text-[#E8F2F8]/55">L/min</span>
            </div>
            {/* flow direction: chevrons travel at a fixed pace, so they show
                direction without implying a speed they do not measure */}
            <div
              className={"mt-1 h-[3px] w-full rounded-full " + (inletVal > 0.05 ? "flow-chevrons" : "bg-[#E8F2F8]/10")}
              aria-hidden="true"
            />
            <div className="text-[10px] font-mono tabular-nums text-[#E8F2F8]/55">
              Use ({building.sensors.outlet_flow}): {outletVal.toFixed(1)} L/min
            </div>
          </div>

          <div className="rounded-lg bg-[#E8F2F8]/[0.035] px-2.5 py-2">
            <div className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-[#E8F2F8]/55">
              <Gauge className="h-3 w-3 text-[#A8D8E8]" />
              <span>Pressure ({building.sensors.pressure})</span>
            </div>
            <div
              className={`mt-0.5 font-mono text-lg font-bold tabular-nums ${
                pressVal > 0 && pressVal < 1.6 ? "text-[#FF6B5A]" : "text-[#E8F2F8]"
              }`}
            >
              {pressVal.toFixed(2)}{" "}
              <span className="text-xs font-medium text-[#E8F2F8]/55">bar</span>
            </div>
            <div className="text-[10px] font-mono tabular-nums text-[#E8F2F8]/55">
              Pipe: {building.inlet_pipe}
            </div>
          </div>
        </div>

        <div>
          <div className="mb-1 flex items-center justify-between text-[11px]">
            <span className="flex items-center gap-1 font-semibold text-[#E8F2F8]/70">
              <Droplets className="h-3.5 w-3.5 text-[#A8D8E8]" />
              Tank {building.sensors.level} ({building.tank_capacity_l.toLocaleString()} L)
            </span>
            <span className="font-mono font-bold tabular-nums text-[#E8F2F8]">
              {levelVal.toFixed(1)}%
            </span>
          </div>
          <div className="water-track">
            <div
              className="water-fill"
              style={{ width: `${Math.max(1.5, Math.min(100, levelVal))}%` }}
            >
              <div className="water-body" style={{ background: tankGradient }} />
              <div className="water-surface" />
              <div className="water-cap" />
            </div>
            {/* float valve: closes the inlet at 95%, reopens at 80% */}
            <div className="water-threshold" style={{ left: "80%" }} />
            <div className="water-threshold" style={{ left: "95%" }} />
          </div>
        </div>

        <div className="flex items-center justify-between border-t border-[#E8F2F8]/8 pt-2 text-[11px]">
          {activeAlert ? (
            <span className="truncate font-semibold text-[#FF8A78]">
              {activeAlert.type.toUpperCase()} · {activeAlert.action_taken ?? "Alert active"}
            </span>
          ) : (
            <span className="flex items-center gap-1.5 font-medium text-[#BFE6F5]">
              <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-[#8FD0E8]" />
              Operating normally
            </span>
          )}
          <span className="font-mono text-[10px] text-[#E8F2F8]/45">{building.id}</span>
        </div>
      </CardContent>
    </Card>
  );
}
