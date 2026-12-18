import { useEffect, useState } from "react";
import { Box, Cpu, LayoutDashboard, Route } from "lucide-react";
import rawNetwork from "../../backend/network.json";
import rawLiveFrame from "../../fixtures/live_frame.json";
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
  const openAlerts = useLiveSelector((s) =>
    s.alerts.filter((a) => a.status !== "resolved")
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
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-[#F3EEE4] text-[#19202B]">
      <header className="flex h-13 shrink-0 items-center justify-between border-b border-[#19202B]/15 bg-[#19202B] px-4 text-[#F3EEE4]">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#1F8A7E]" />
            <span className="text-sm font-bold tracking-tight">AquaTwin</span>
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
                      ? "bg-[#1F8A7E] text-white"
                      : "text-[#CBD5E1] hover:bg-white/10 hover:text-white"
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
              className="rounded-md border border-white/20 bg-[#252E3D] px-2 py-1 text-xs text-[#F3EEE4]"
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
              <span className="text-[#CBD5E1]">{simTime}</span>
              <span className="rounded bg-white/10 px-2 py-0.5">{speed}x</span>
              <span className="text-[#CBD5E1]">Pump {pump}</span>
              <span className={openAlerts.length > 0 ? "text-[#FF7A61] font-bold" : "text-[#4BE3AC]"}>
                Alerts: {openAlerts.length}
              </span>
            </>
          )}

          {status === "reconnecting" && surface !== "dashboard" && (
            <span
              data-testid="reconnecting-badge"
              className="rounded-full bg-[#C9821E] px-2.5 py-0.5 font-sans text-[11px] font-bold text-white"
            >
              Reconnecting...
            </span>
          )}
          {status === "connected" && (
            <span className="rounded-full bg-[#1F8A7E] px-2.5 py-0.5 font-sans text-[11px] font-semibold text-white">
              Live
            </span>
          )}
        </div>
      </header>

      <main className="relative flex-1 min-h-0 min-w-0 overflow-hidden">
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
