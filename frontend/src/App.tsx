import { useEffect, useMemo, useState } from "react";
import { Box, Cpu, LayoutDashboard, Route } from "lucide-react";
import rawNetwork from "../../backend/network.json";
import rawLiveFrame from "../../fixtures/live_frame.json";
import { WaterBackdrop } from "./components/WaterBackdrop";
import { WaveBand } from "./components/WaveBand";
import { ChaosPanel } from "./dashboard/ChaosPanel";
import { DashboardShell } from "./dashboard/DashboardShell";
import { startLiveConnection, useLiveSelector } from "./store/liveStore";
import { CampusScene } from "./three/CampusScene";
import { JsonPacketCard } from "./three/JsonPacketCard";
import type { LiveFrame, NetworkConfig } from "./three/types";

const network = rawNetwork as NetworkConfig;
const fixtureFrame = rawLiveFrame as LiveFrame;

type SurfaceMode = "dashboard" | "campus" | "hardware" | "journey";

export function App() {
  const [surface, setSurface] = useState<SurfaceMode>("dashboard");
  const [selectedBuildingId, setSelectedBuildingId] = useState<string>("BLD-2");

  const liveFrame = useLiveSelector((s) => s.frame);
  const liveAlerts = useLiveSelector((s) => s.alerts);
  const simTime = useLiveSelector((s) => s.frame.sim_time);
  const speed = useLiveSelector((s) => s.frame.speed);
  const pump = useLiveSelector((s) => s.frame.pump);
  const status = useLiveSelector((s) => s.status);
  // Derive with useMemo, never inside the selector.
  // useLiveSelector passes selector(state) as getSnapshot; a selector that
  // builds a new array returns a new reference on every call, so React sees a
  // changed snapshot forever and throws "Maximum update depth exceeded"
  // (React error #185). Select the stable array, then derive from it.
  const openAlerts = useMemo(
    () => liveAlerts.filter((a) => a.status !== "resolved"),
    [liveAlerts]
  );
  const activeFrame = status === "connected" ? liveFrame : fixtureFrame;
  const activeAlerts = status === "connected" ? liveAlerts : fixtureFrame.new_alerts;

  useEffect(() => {
    startLiveConnection();
  }, []);

  const navItems: { id: SurfaceMode; label: string; icon: typeof LayoutDashboard }[] = [
    { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
    { id: "campus", label: "3D Campus", icon: Box },
    { id: "hardware", label: "Hardware", icon: Cpu },
    { id: "journey", label: "Data Journey", icon: Route },
  ];

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-[#081A26] text-[#E8F2F8]">
      <header className="flex h-13 shrink-0 items-center justify-between border-b border-[#E8F2F8]/15 bg-[#E8F2F8] px-4 text-[#081A26]">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#8FD0E8]" />
            <span className="font-display text-lg font-semibold">AquaTwin</span>
            <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-[#C8D0DC]">
              PS03
            </span>
          </div>

          <nav className="flex items-center gap-1">
            {navItems.map(({ id, label, icon: Icon }) => {
              const active = surface === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => setSurface(id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                    active
                      ? "bg-[#8FD0E8] text-white"
                      : "text-[#9FB8C9] hover:bg-white/10 hover:text-white"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{label}</span>
                </button>
              );
            })}
          </nav>

          {surface === "hardware" && (
            <select
              value={selectedBuildingId}
              onChange={(e) => setSelectedBuildingId(e.target.value)}
              className="rounded-md border border-white/20 bg-[#252E3D] px-2 py-1 text-xs text-[#081A26]"
            >
              {network.buildings.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name} ({b.sensors.inlet_flow})
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="flex items-center gap-3 font-mono text-xs">
          {surface !== "dashboard" && (
            <>
              <span className="text-[#9FB8C9]">{simTime}</span>
              <span className="rounded bg-white/10 px-2 py-0.5">{speed}x</span>
              <span className="text-[#9FB8C9]">Pump {pump}</span>
              <span className={openAlerts.length > 0 ? "text-[#FF7A61] font-bold" : "text-[#4BE3AC]"}>
                Alerts: {openAlerts.length}
              </span>
            </>
          )}

          {status === "reconnecting" && surface !== "dashboard" && (
            <span
              data-testid="reconnecting-badge"
              className="rounded-full bg-[#F0B53A] px-2.5 py-0.5 font-sans text-[11px] font-bold text-white"
            >
              Reconnecting...
            </span>
          )}
          {status === "connected" && (
            <span className="rounded-full bg-[#8FD0E8] px-2.5 py-0.5 font-sans text-[11px] font-semibold text-white">
              Live
            </span>
          )}
        </div>
      </header>

      <WaveBand />


      <main className="relative flex-1 min-h-0 min-w-0 overflow-hidden">
        <WaterBackdrop />
        {surface === "dashboard" ? (
          <DashboardShell frame={activeFrame} alertsOverride={activeAlerts} />
        ) : (
          <>
            <CampusScene
              viewMode={surface}
              selectedBuildingId={selectedBuildingId}
              onSelectSensorBox={(bid) => {
                setSelectedBuildingId(bid);
                setSurface("hardware");
              }}
            />
            {surface === "hardware" && <JsonPacketCard buildingId={selectedBuildingId} />}
          </>
        )}
      </main>

      <ChaosPanel />
    </div>
  );
}

export default App;
