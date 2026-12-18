import { useState } from "react";
import {
  Clock,
  Cpu,
  Droplets,
  Flame,
  Gauge,
  Moon,
  Pause,
  Play,
  RotateCcw,
  Scissors,
  Waves,
  X,
} from "lucide-react";
import rawNetwork from "../../../backend/network.json";
import {
  type ActiveFault,
  refreshFromStateApi,
  resetStoreClean,
  setStoreActiveFaults,
  setStoreSimClock,
  useLiveSelector,
} from "../store/liveStore";
import type { NetworkConfig } from "../three/types";

const network = rawNetwork as NetworkConfig;

type FaultType =
  | "leak"
  | "burst"
  | "overflow"
  | "tap_left_open"
  | "sensor_fault"
  | "supply_cut";

interface FaultPreset {
  type: FaultType;
  label: string;
  icon: typeof Flame;
  defaultTarget: string;
  defaultMagnitude: string;
  defaultDuration: number;
  magLabel: string;
  targets: string[];
}

const FAULT_PRESETS: FaultPreset[] = [
  {
    type: "leak",
    label: "Leak",
    icon: Droplets,
    defaultTarget: "ZA",
    defaultMagnitude: "20",
    defaultDuration: 12,
    magLabel: "Rate (L/min)",
    targets: network.pipes.map((p) => p.id),
  },
  {
    type: "burst",
    label: "Burst",
    icon: Flame,
    defaultTarget: "PIPE-2",
    defaultMagnitude: "65",
    defaultDuration: 6,
    magLabel: "Rate (L/min)",
    targets: network.pipes.map((p) => p.id),
  },
  {
    type: "overflow",
    label: "Overflow",
    icon: Waves,
    defaultTarget: "BLD-2",
    defaultMagnitude: "44",
    defaultDuration: 12,
    magLabel: "Inlet (L/min)",
    targets: network.buildings.map((b) => b.id),
  },
  {
    type: "tap_left_open",
    label: "Tap Open",
    icon: Gauge,
    defaultTarget: "BLD-2",
    defaultMagnitude: "18",
    defaultDuration: 28,
    magLabel: "Draw (L/min)",
    targets: network.buildings.map((b) => b.id),
  },
  {
    type: "sensor_fault",
    label: "Sensor Fault",
    icon: Cpu,
    defaultTarget: "PR3",
    defaultMagnitude: "flatline",
    defaultDuration: 15,
    magLabel: "Mode",
    targets: network.sensors.map((s) => s.id),
  },
  {
    type: "supply_cut",
    label: "Supply Cut",
    icon: Scissors,
    defaultTarget: "campus",
    defaultMagnitude: "50",
    defaultDuration: 12,
    magLabel: "Cut (%)",
    targets: ["campus"],
  },
];

export function ChaosPanel() {
  const speed = useLiveSelector((s) => s.frame.speed);
  const paused = useLiveSelector((s) => s.paused);
  const activeFaults = useLiveSelector((s) => s.activeFaults);

  const [openType, setOpenType] = useState<FaultType | null>(null);
  const [target, setTarget] = useState<string>("PIPE-2");
  const [magnitude, setMagnitude] = useState<string>("65");
  const [duration, setDuration] = useState<number>(6);
  const [busy, setBusy] = useState<boolean>(false);

  const selectedPreset = FAULT_PRESETS.find((p) => p.type === openType) ?? null;

  function openFaultForm(preset: FaultPreset) {
    if (openType === preset.type) {
      setOpenType(null);
      return;
    }
    setOpenType(preset.type);
    setTarget(preset.defaultTarget);
    setMagnitude(preset.defaultMagnitude);
    setDuration(preset.defaultDuration);
  }

  async function postSim(body: { speed?: number; paused?: boolean; jump_to?: string }) {
    if (busy) return;
    setBusy(true);
    try {
      const res = await fetch("/api/sim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (res.ok) {
        const data = (await res.json()) as { sim_time: string; speed: number; paused: boolean };
        setStoreSimClock(data.sim_time, data.speed, data.paused);
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleReset() {
    if (busy) return;
    setBusy(true);
    try {
      const res = await fetch("/api/reset", { method: "POST" });
      if (res.ok) {
        const data = (await res.json()) as { sim_time: string; speed: number; paused: boolean };
        resetStoreClean(data.sim_time, data.speed, data.paused);
        setOpenType(null);
        await refreshFromStateApi();
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleInjectSubmit() {
    if (!selectedPreset || busy) return;
    setBusy(true);
    try {
      const parsedMag =
        selectedPreset.type === "sensor_fault" ? magnitude : Number(magnitude);
      const res = await fetch("/api/inject", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          type: selectedPreset.type,
          target,
          magnitude: parsedMag,
          duration,
        }),
      });
      if (res.ok) {
        const data = (await res.json()) as { active_faults: ActiveFault[] };
        setStoreActiveFaults(data.active_faults);
        setOpenType(null);
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleRemoveFault(faultId: string) {
    if (busy) return;
    setBusy(true);
    try {
      const res = await fetch(`/api/inject/${encodeURIComponent(faultId)}`, {
        method: "DELETE",
      });
      if (res.ok) {
        const data = (await res.json()) as { active_faults: ActiveFault[] };
        setStoreActiveFaults(data.active_faults);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2 border-t border-[#E8F2F8]/12 bg-[#0B1F2E] px-4 py-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {/* Left: 6 Fault Injection Buttons */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-[10px] font-bold uppercase tracking-wider text-[#E8F2F8]/60">
            Chaos Panel
          </span>
          {FAULT_PRESETS.map((preset) => {
            const Icon = preset.icon;
            const isOpen = openType === preset.type;
            return (
              <button
                key={preset.type}
                type="button"
                disabled={busy}
                onClick={() => openFaultForm(preset)}
                className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-50 ${
                  isOpen
                    ? "border-[#FF6B5A] bg-[#FF6B5A] text-white"
                    : "border-[#E8F2F8]/18 bg-[#10293A] text-[#E8F2F8] hover:bg-[#E8F2F8]/[0.10]"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{preset.label}</span>
              </button>
            );
          })}
        </div>

        {/* Right: Clock Controls (1x, 12x, 60x, Pause, Jump to 02:00, Reset) */}
        <div className="flex items-center gap-1.5">
          <div className="flex items-center gap-0.5 rounded-md border border-[#E8F2F8]/15 bg-[#10293A] p-0.5">
            <Clock className="mx-1.5 h-3.5 w-3.5 text-[#E8F2F8]/60" />
            {([1, 12, 60] as const).map((s) => (
              <button
                key={s}
                type="button"
                disabled={busy}
                onClick={() => void postSim({ speed: s })}
                className={`rounded px-2 py-0.5 font-mono text-xs font-bold cursor-pointer ${
                  speed === s
                    ? "bg-[#2BB3C9] text-[#06121A]"
                    : "text-[#E8F2F8]/70 hover:bg-[#E8F2F8]/10"
                }`}
              >
                {s}x
              </button>
            ))}
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={() => void postSim({ paused: !paused })}
            className="inline-flex items-center gap-1 rounded-md border border-[#E8F2F8]/18 bg-[#10293A] px-2.5 py-1 text-xs font-semibold text-[#E8F2F8] hover:bg-[#E8F2F8]/[0.10] cursor-pointer disabled:opacity-50"
          >
            {paused ? <Play className="h-3.5 w-3.5 text-[#2BB3C9]" /> : <Pause className="h-3.5 w-3.5" />}
            <span>{paused ? "Resume" : "Pause"}</span>
          </button>

          <button
            type="button"
            disabled={busy}
            onClick={() => void postSim({ jump_to: "02:00" })}
            className="inline-flex items-center gap-1.5 rounded-md bg-[#2C4B7C] px-3 py-1 text-xs font-bold text-white hover:bg-[#233D66] cursor-pointer disabled:opacity-50"
          >
            <Moon className="h-3.5 w-3.5" />
            <span>Jump to 02:00</span>
          </button>

          <button
            type="button"
            disabled={busy}
            onClick={() => void handleReset()}
            className="inline-flex items-center gap-1 rounded-md border border-[#FF6B5A]/40 bg-[#FF6B5A]/12 px-2.5 py-1 text-xs font-bold text-[#FF8A78] hover:bg-[#FF6B5A] hover:text-white cursor-pointer disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset</span>
          </button>
        </div>
      </div>

      {/* Inline Fault Configuration Form + Active Fault Chips */}
      {(selectedPreset !== null || activeFaults.length > 0) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E8F2F8]/10 pt-2">
          {selectedPreset ? (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[#FF6B5A]/30 bg-[#10293A] px-3 py-1.5 text-xs">
              <strong className="text-[#FF8A78]">{selectedPreset.label}:</strong>

              <label className="flex items-center gap-1">
                <span className="text-[#E8F2F8]/65">Target</span>
                <select
                  value={target}
                  onChange={(e) => setTarget(e.target.value)}
                  className="rounded border border-[#E8F2F8]/20 bg-[#0A1B27] px-2 py-0.5 font-mono text-xs"
                >
                  {selectedPreset.targets.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex items-center gap-1">
                <span className="text-[#E8F2F8]/65">{selectedPreset.magLabel}</span>
                {selectedPreset.type === "sensor_fault" ? (
                  <select
                    value={magnitude}
                    onChange={(e) => setMagnitude(e.target.value)}
                    className="rounded border border-[#E8F2F8]/20 bg-[#0A1B27] px-2 py-0.5 font-mono text-xs"
                  >
                    <option value="flatline">flatline</option>
                    <option value="spike">spike</option>
                    <option value="dropout">dropout</option>
                  </select>
                ) : (
                  <input
                    type="number"
                    min={1}
                    max={selectedPreset.type === "supply_cut" ? 100 : 120}
                    value={magnitude}
                    onChange={(e) => setMagnitude(e.target.value)}
                    className="w-16 rounded border border-[#E8F2F8]/20 bg-[#0A1B27] px-2 py-0.5 font-mono text-xs"
                  />
                )}
              </label>

              <label className="flex items-center gap-1">
                <span className="text-[#E8F2F8]/65">Ticks</span>
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={duration}
                  onChange={(e) => setDuration(Math.max(1, Number(e.target.value) || 1))}
                  className="w-14 rounded border border-[#E8F2F8]/20 bg-[#0A1B27] px-2 py-0.5 font-mono text-xs"
                />
              </label>

              <button
                type="button"
                disabled={busy}
                onClick={() => void handleInjectSubmit()}
                className="rounded-md bg-[#FF6B5A] px-3 py-1 font-bold text-white hover:bg-[#FF8A78] cursor-pointer disabled:opacity-50"
              >
                Inject Fault
              </button>
            </div>
          ) : (
            <div />
          )}

          {activeFaults.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-[#E8F2F8]/55">
                Active Faults:
              </span>
              {activeFaults.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  disabled={busy}
                  onClick={() => void handleRemoveFault(f.id)}
                  title="Click to clear fault"
                  className="inline-flex items-center gap-1 rounded-full border border-[#FF6B5A]/35 bg-[#FF6B5A]/12 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#FF8A78] hover:bg-[#FF6B5A] hover:text-white cursor-pointer"
                >
                  <span>
                    {f.type} · {f.target} ({f.magnitude})
                  </span>
                  <X className="h-3 w-3" />
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
