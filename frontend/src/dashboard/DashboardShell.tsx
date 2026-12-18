import { useMemo, useState } from "react";
import { BarChart3, Droplet, Gauge, LayoutGrid, Power, ShieldCheck, Waves } from "lucide-react";
import rawNetwork from "../../../backend/network.json";
import rawLiveFrame from "../../../fixtures/live_frame.json";
import type { AlertItem, LiveFrame, NetworkConfig } from "../three/types";
import { AccuracyCard } from "./AccuracyCard";
import { AlertDetailPanel } from "./AlertDetailPanel";
import { AlertFeed } from "./AlertFeed";
import { BuildingCard } from "./BuildingCard";
import { ForecastCard } from "./ForecastCard";
import { HistoryCharts } from "./HistoryCharts";
import { WaterBalanceCard } from "./WaterBalanceCard";

const network = rawNetwork as NetworkConfig;
const fixtureFrame = rawLiveFrame as LiveFrame;

type DashTab = "overview" | "trends" | "insights";

export function DashboardShell({
  frame = fixtureFrame,
  alertsOverride,
}: {
  frame?: LiveFrame;
  alertsOverride?: AlertItem[];
}) {
  const alerts = useMemo(
    () => (alertsOverride && alertsOverride.length > 0 ? alertsOverride : frame.new_alerts ?? []),
    [alertsOverride, frame.new_alerts]
  );

  const [tab, setTab] = useState<DashTab>("overview");
  const [selectedAlert, setSelectedAlert] = useState<AlertItem | null>(null);

  const m0 = frame.sensors["M0"]?.value ?? 0;
  const m0Press = frame.sensors["M0"]?.pressure_bar ?? 0;
  const z1 = frame.sensors["Z1"]?.value ?? 0;
  const z2 = frame.sensors["Z2"]?.value ?? 0;

  return (
    <div className="flex h-full min-h-0 w-full flex-col overflow-hidden bg-[#081A26]">
      {/* Campus Summary Strip + Dashboard Sub-tabs */}
      <div className="flex items-center justify-between gap-3 border-b border-[#E8F2F8]/10 bg-[#0E2433] px-4 py-2">
        <div className="grid flex-1 grid-cols-4 gap-2.5">
          <div className="flex items-center gap-2 rounded-lg border border-[#E8F2F8]/10 bg-[#10293A] px-3 py-1.5">
            <Waves className="h-4 w-4 text-[#8FD0E8]" />
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#E8F2F8]/55">
                Main Trunk (M0)
              </div>
              <div className="font-mono text-xs font-bold tabular-nums text-[#E8F2F8]">
                {m0.toFixed(1)} L/min · {m0Press.toFixed(2)} bar
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 rounded-lg border border-[#E8F2F8]/10 bg-[#10293A] px-3 py-1.5">
            <Droplet className="h-4 w-4 text-[#A8D8E8]" />
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#E8F2F8]/55">
                Zone A / Zone B
              </div>
              <div className="font-mono text-xs font-bold tabular-nums text-[#E8F2F8]">
                {z1.toFixed(1)} / {z2.toFixed(1)} L/min
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 rounded-lg border border-[#E8F2F8]/10 bg-[#10293A] px-3 py-1.5">
            <Power className={`h-4 w-4 ${frame.pump === "ON" ? "text-[#8FD0E8]" : "text-[#FF6B5A]"}`} />
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#E8F2F8]/55">
                Pump P1
              </div>
              <div className="font-mono text-xs font-bold text-[#E8F2F8]">
                {frame.pump} · {frame.speed}x
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 rounded-lg border border-[#E8F2F8]/10 bg-[#10293A] px-3 py-1.5">
            <Gauge className="h-4 w-4 text-[#F0B53A]" />
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#E8F2F8]/55">
                Sim Time
              </div>
              <div className="font-mono text-xs font-bold tabular-nums text-[#E8F2F8]">
                {frame.sim_time}
              </div>
            </div>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1 rounded-lg bg-[#E8F2F8]/8 p-1">
          <button
            type="button"
            onClick={() => {
              setSelectedAlert(null);
              setTab("overview");
            }}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold cursor-pointer ${
              tab === "overview"
                ? "bg-[#8FD0E8] text-[#06121A]"
                : "text-[#E8F2F8]/70 hover:text-[#E8F2F8]"
            }`}
          >
            <LayoutGrid className="h-3.5 w-3.5" />
            <span>Overview</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setSelectedAlert(null);
              setTab("trends");
            }}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold cursor-pointer ${
              tab === "trends"
                ? "bg-[#8FD0E8] text-[#06121A]"
                : "text-[#E8F2F8]/70 hover:text-[#E8F2F8]"
            }`}
          >
            <BarChart3 className="h-3.5 w-3.5" />
            <span>24h / 30d Trends</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setSelectedAlert(null);
              setTab("insights");
            }}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold cursor-pointer ${
              tab === "insights"
                ? "bg-[#8FD0E8] text-[#06121A]"
                : "text-[#E8F2F8]/70 hover:text-[#E8F2F8]"
            }`}
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>Forecast & Accuracy</span>
          </button>
        </div>
      </div>

      {/* Main 1440x900 Content Grid */}
      <div className="grid flex-1 min-h-0 grid-cols-[1fr_380px] gap-4 p-4">
        <div className="h-full min-h-0 min-w-0">
          {selectedAlert ? (
            <AlertDetailPanel
              alert={selectedAlert}
              onClose={() => setSelectedAlert(null)}
            />
          ) : tab === "overview" ? (
            <div className="grid h-full min-h-0 grid-cols-3 grid-rows-2 gap-3.5">
              {network.buildings.map((bld) => (
                <BuildingCard
                  key={bld.id}
                  building={bld}
                  frame={frame}
                  alerts={alerts}
                />
              ))}
            </div>
          ) : tab === "trends" ? (
            <HistoryCharts simTime={frame.sim_time} />
          ) : (
            <div className="grid h-full min-h-0 grid-cols-2 gap-4">
              <ForecastCard />
              <AccuracyCard />
            </div>
          )}
        </div>

        <div className="flex h-full min-h-0 flex-col gap-4">
          <div className="min-h-0 flex-1">
          <AlertFeed
            alerts={alerts}
            selectedAlertId={selectedAlert?.id ?? null}
            onSelectAlert={(a) => setSelectedAlert(a)}
          />
          </div>
          <WaterBalanceCard frame={frame} />
        </div>
      </div>
    </div>
  );
}
