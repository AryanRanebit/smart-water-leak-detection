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
import { Card, CardContent, CardHeader } from "../components/ui/card";
import type { AlertItem, BuildingSpec, LiveFrame } from "../three/types";

function BuildingIcon({ type }: { type: string }) {
  const cls = "h-4 w-4 text-[#19202B]/70";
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
    ? "bg-[#D95338]"
    : isWarn
      ? "bg-[#C9821E]"
      : "bg-[#1F8A7E]";

  const tankFillColor =
    activeAlert?.type === "overflow"
      ? "bg-[#D95338]"
      : levelVal >= 95
        ? "bg-[#C9821E]"
        : "bg-[#2C7BE5]";

  return (
    <Card className="relative flex h-full min-h-0 flex-col justify-between overflow-hidden transition-shadow hover:shadow-[0_6px_18px_rgba(25,32,43,0.09)]">
      <div className={`absolute inset-y-0 left-0 w-1.5 ${railColor}`} />

      <CardHeader className="pl-5">
        <div className="flex items-center gap-2 min-w-0">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#19202B]/6">
            <BuildingIcon type={building.type} />
          </div>
          <div className="min-w-0">
            <h3 className="truncate text-sm font-bold tracking-tight text-[#19202B]">
              {building.name}
            </h3>
            <p className="text-[11px] font-medium text-[#19202B]/55">
              Zone {building.zone} · {building.occupancy} people
            </p>
          </div>
        </div>

        <Badge tone={valveState === "CLOSED" ? "critical" : "normal"}>
          {building.valve_id} {valveState}
        </Badge>
      </CardHeader>

      <CardContent className="flex flex-1 flex-col justify-between gap-2.5 pl-5 pt-1">
        <div className="grid grid-cols-2 gap-2.5">
          <div className="rounded-lg bg-[#19202B]/[0.035] px-2.5 py-2">
            <div className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-[#19202B]/55">
              <Activity className="h-3 w-3 text-[#1F8A7E]" />
              <span>Inlet Flow ({building.sensors.inlet_flow})</span>
            </div>
            <div className="mt-0.5 font-mono text-lg font-bold tabular-nums text-[#19202B]">
              {inletVal.toFixed(1)}{" "}
              <span className="text-xs font-medium text-[#19202B]/55">L/min</span>
            </div>
            <div className="text-[10px] font-mono tabular-nums text-[#19202B]/55">
              Use ({building.sensors.outlet_flow}): {outletVal.toFixed(1)} L/min
            </div>
          </div>

          <div className="rounded-lg bg-[#19202B]/[0.035] px-2.5 py-2">
            <div className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-[#19202B]/55">
              <Gauge className="h-3 w-3 text-[#2C7BE5]" />
              <span>Pressure ({building.sensors.pressure})</span>
            </div>
            <div
              className={`mt-0.5 font-mono text-lg font-bold tabular-nums ${
                pressVal > 0 && pressVal < 1.6 ? "text-[#D95338]" : "text-[#19202B]"
              }`}
            >
              {pressVal.toFixed(2)}{" "}
              <span className="text-xs font-medium text-[#19202B]/55">bar</span>
            </div>
            <div className="text-[10px] font-mono tabular-nums text-[#19202B]/55">
              Pipe: {building.inlet_pipe}
            </div>
          </div>
        </div>

        <div>
          <div className="mb-1 flex items-center justify-between text-[11px]">
            <span className="flex items-center gap-1 font-semibold text-[#19202B]/70">
              <Droplets className="h-3.5 w-3.5 text-[#2C7BE5]" />
              Tank {building.sensors.level} ({building.tank_capacity_l.toLocaleString()} L)
            </span>
            <span className="font-mono font-bold tabular-nums text-[#19202B]">
              {levelVal.toFixed(1)}%
            </span>
          </div>
          <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#19202B]/10">
            <div
              className={`h-full rounded-full transition-all duration-500 ${tankFillColor}`}
              style={{ width: `${Math.max(2, Math.min(100, levelVal))}%` }}
            />
          </div>
        </div>

        <div className="flex items-center justify-between border-t border-[#19202B]/8 pt-2 text-[11px]">
          {activeAlert ? (
            <span className="truncate font-semibold text-[#B4341C]">
              {activeAlert.type.toUpperCase()} · {activeAlert.action_taken ?? "Alert active"}
            </span>
          ) : (
            <span className="flex items-center gap-1.5 font-medium text-[#16695F]">
              <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-[#1F8A7E]" />
              Operating normally
            </span>
          )}
          <span className="font-mono text-[10px] text-[#19202B]/45">{building.id}</span>
        </div>
      </CardContent>
    </Card>
  );
}
