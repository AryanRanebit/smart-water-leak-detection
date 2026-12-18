import { useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import rawNetwork from "../../../backend/network.json";
import { Card, CardContent, CardHeader } from "../components/ui/card";
import type { NetworkConfig } from "../three/types";

const network = rawNetwork as NetworkConfig;

interface ReadingRow {
  ts: string;
  sensor_id: string;
  value: number | null;
  pressure: number | null;
  valve: string | null;
}

interface ReadingsResponse {
  sensor_id: string;
  res: string;
  count: number;
  readings: ReadingRow[];
}

function buildFallbackSeries(
  range: "24h" | "30d",
  isLevel: boolean,
  buildingIdx: number
): { label: string; value: number }[] {
  const count = range === "24h" ? 24 : 30;
  return Array.from({ length: count }, (_, i) => {
    if (isLevel) {
      const wave = 86 + Math.sin((i + buildingIdx) * 0.7) * 7;
      return {
        label: range === "24h" ? `${String(i).padStart(2, "0")}:00` : `Day ${i + 1}`,
        value: Number(wave.toFixed(1)),
      };
    }
    const base = buildingIdx < 0 ? 115 : 22 + buildingIdx * 3;
    const wave =
      range === "24h"
        ? base * (0.35 + 0.65 * Math.max(0, Math.sin(((i - 6) / 14) * Math.PI)))
        : base * (i % 7 >= 5 ? 0.62 : 1.0) * (0.9 + 0.1 * Math.sin(i));
    return {
      label: range === "24h" ? `${String(i).padStart(2, "0")}:00` : `Day ${i + 1}`,
      value: Number(Math.max(0.5, wave).toFixed(1)),
    };
  });
}

export function HistoryCharts({ simTime }: { simTime: string }) {
  const [target, setTarget] = useState<string>("campus");
  const [range, setRange] = useState<"24h" | "30d">("24h");
  const [flowData, setFlowData] = useState<{ label: string; value: number }[]>(() =>
    buildFallbackSeries("24h", false, -1)
  );
  const [levelData, setLevelData] = useState<{ label: string; value: number }[]>(() =>
    buildFallbackSeries("24h", true, 0)
  );

  const selectedBuilding = useMemo(
    () => network.buildings.find((b) => b.id === target) ?? null,
    [target]
  );

  useEffect(() => {
    let cancelled = false;
    const endDt = new Date(simTime);
    const startDt = new Date(
      endDt.getTime() - (range === "24h" ? 24 : 30 * 24) * 3600 * 1000
    );
    const fromIso = startDt.toISOString().slice(0, 19) + "Z";
    const toIso = endDt.toISOString().slice(0, 19) + "Z";
    const resParam = range === "24h" ? "1h" : "1d";

    const flowSensor = selectedBuilding ? selectedBuilding.sensors.inlet_flow : "M0";
    const levelSensor = selectedBuilding ? selectedBuilding.sensors.level : "L1";
    const bIdx = selectedBuilding
      ? network.buildings.findIndex((b) => b.id === selectedBuilding.id)
      : -1;

    Promise.all([
      fetch(
        `/api/readings?sensor=${flowSensor}&from=${fromIso}&to=${toIso}&res=${resParam}`
      ).then((r) => (r.ok ? (r.json() as Promise<ReadingsResponse>) : null)),
      fetch(
        `/api/readings?sensor=${levelSensor}&from=${fromIso}&to=${toIso}&res=${resParam}`
      ).then((r) => (r.ok ? (r.json() as Promise<ReadingsResponse>) : null)),
    ])
      .then(([flowRes, lvlRes]) => {
        if (cancelled) return;
        if (flowRes && flowRes.readings.length > 0) {
          setFlowData(
            flowRes.readings.map((r) => ({
              label: range === "24h" ? r.ts.slice(11, 16) : r.ts.slice(5, 10),
              value: Number((r.value ?? 0).toFixed(1)),
            }))
          );
        } else {
          setFlowData(buildFallbackSeries(range, false, bIdx));
        }
        if (lvlRes && lvlRes.readings.length > 0) {
          setLevelData(
            lvlRes.readings.map((r) => ({
              label: range === "24h" ? r.ts.slice(11, 16) : r.ts.slice(5, 10),
              value: Number((r.value ?? 0).toFixed(1)),
            }))
          );
        } else {
          setLevelData(buildFallbackSeries(range, true, Math.max(0, bIdx)));
        }
      })
      .catch(() => {
        if (cancelled) return;
        setFlowData(buildFallbackSeries(range, false, bIdx));
        setLevelData(buildFallbackSeries(range, true, Math.max(0, bIdx)));
      });

    return () => {
      cancelled = true;
    };
  }, [range, selectedBuilding, simTime]);

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div className="flex items-center justify-between rounded-xl border border-[#E8F2F8]/12 bg-[#10293A] px-4 py-2.5">
        <div className="flex items-center gap-2">
          <span className="text-xs font-bold text-[#E8F2F8]">Scope:</span>
          <select
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            className="rounded-lg border border-[#E8F2F8]/20 bg-[#0A1B27] px-2.5 py-1 text-xs font-semibold text-[#E8F2F8]"
          >
            <option value="campus">Campus-wide (M0 / Avg Tank)</option>
            {network.buildings.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name} ({b.sensors.inlet_flow} / {b.sensors.level})
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-1 rounded-lg bg-[#E8F2F8]/8 p-1">
          {(["24h", "30d"] as const).map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setRange(r)}
              className={`rounded-md px-3 py-1 text-xs font-semibold cursor-pointer ${
                range === r
                  ? "bg-[#8FD0E8] text-[#06121A]"
                  : "text-[#E8F2F8]/70 hover:text-[#E8F2F8]"
              }`}
            >
              {r === "24h" ? "Last 24 Hours" : "Last 30 Days"}
            </button>
          ))}
        </div>
      </div>

      <div className="grid flex-1 min-h-0 grid-rows-2 gap-3">
        <Card className="flex min-h-0 flex-col">
          <CardHeader className="pb-1">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#E8F2F8]/70">
              Flow Rate (L/min) · {selectedBuilding ? selectedBuilding.name : "Campus Main M0"}
            </h3>
            <span className="font-mono text-[11px] text-[#E8F2F8]/50">
              Server-downsampled ({range === "24h" ? "1h" : "1d"})
            </span>
          </CardHeader>
          <CardContent className="flex-1 min-h-0 pt-1">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={flowData} margin={{ top: 6, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(25,32,43,0.1)" />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#8FA9BC" }} />
                <YAxis tick={{ fontSize: 11, fill: "#8FA9BC" }} />
                <Tooltip
                  contentStyle={{
                    background: "#E8F2F8",
                    border: "none",
                    borderRadius: "8px",
                    color: "#06121A",
                    fontSize: "12px",
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="value"
                  name="Flow (L/min)"
                  stroke="#8FD0E8"
                  fill="#8FD0E8"
                  fillOpacity={0.18}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card className="flex min-h-0 flex-col">
          <CardHeader className="pb-1">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#E8F2F8]/70">
              Tank Level (%) · {selectedBuilding ? selectedBuilding.name : "Hostel A Representative (L1)"}
            </h3>
            <span className="font-mono text-[11px] text-[#E8F2F8]/50">Float valve 80%–95%</span>
          </CardHeader>
          <CardContent className="flex-1 min-h-0 pt-1">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={levelData} margin={{ top: 6, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(25,32,43,0.1)" />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#8FA9BC" }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#8FA9BC" }} />
                <Tooltip
                  contentStyle={{
                    background: "#E8F2F8",
                    border: "none",
                    borderRadius: "8px",
                    color: "#06121A",
                    fontSize: "12px",
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="value"
                  name="Tank (%)"
                  stroke="#A8D8E8"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
