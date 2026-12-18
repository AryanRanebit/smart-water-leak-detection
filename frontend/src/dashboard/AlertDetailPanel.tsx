import { useEffect, useState } from "react";
import { AlertOctagon, CheckCircle2, Lightbulb, X } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "../components/ui/badge";
import { Card, CardContent, CardHeader } from "../components/ui/card";
import type { AlertItem } from "../three/types";

function getRecommendationForAlert(alert: AlertItem): string {
  if (alert.type === "burst") {
    return `Keep valve closed on ${alert.location}, inspect the pipe coupling for rupture, and pressure-test before reopening.`;
  }
  if (alert.type === "overflow") {
    return `Inspect the tank float valve at ${alert.location}; clear debris or replace the stuck mechanical arm before restoring supply.`;
  }
  if (alert.type === "dry_run") {
    return `Verify municipal supply intake and keep booster pump P1 off until tank ${alert.location} recovers above 25%.`;
  }
  if (alert.type === "tap_left_open") {
    return `Dispatch facilities staff to ${alert.location} to shut off open taps or check washroom flush valves.`;
  }
  if (alert.type === "sensor_fault") {
    return `Inspect wiring and power on sensor ${alert.location} (ESP32 GPIO connection). Water flow is unaffected.`;
  }
  return `Check segment ${alert.location} for slow joint seepage; verify meter calibration and night-flow floor.`;
}

export function AlertDetailPanel({
  alert,
  onClose,
}: {
  alert: AlertItem;
  onClose: () => void;
}) {
  const [detail, setDetail] = useState<AlertItem>(alert);

  useEffect(() => {
    setDetail(alert);
    let cancelled = false;
    fetch(`/api/alerts/${encodeURIComponent(alert.id)}`)
      .then((res) => (res.ok ? (res.json() as Promise<AlertItem>) : null))
      .then((data) => {
        if (!cancelled && data) setDetail(data);
      })
      .catch(() => {
        // Keep passed alert object when backend is offline
      });
    return () => {
      cancelled = true;
    };
  }, [alert]);

  const readings = detail.trigger_readings.length > 0
    ? detail.trigger_readings
    : [
        {
          ts: detail.start,
          sensor_id: detail.location,
          value: 0,
          pressure_bar: null,
          baseline: 0,
        },
      ];

  const chartData = readings.map((r) => ({
    time: r.ts.slice(11, 16),
    value: r.value ?? 0,
    baseline: r.baseline ?? null,
    pressure: r.pressure_bar ?? null,
  }));

  const shadeStart = chartData.length > 1 ? chartData[1].time : chartData[0].time;
  const shadeEnd = chartData[chartData.length - 1].time;

  return (
    <Card className="flex h-full min-h-0 flex-col overflow-hidden border-[#0A2233]/20">
      <CardHeader className="border-b border-[#0A2233]/10 bg-[#D3E5EF]/60 pb-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <AlertOctagon className="h-5 w-5 shrink-0 text-[#D95338]" />
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-bold text-[#0A2233]">
                Why It Fired · {detail.id}
              </h2>
              <Badge tone={detail.severity === "critical" ? "critical" : "warn"}>
                {detail.severity}
              </Badge>
              <Badge tone={detail.status === "mitigated" ? "mitigated" : "normal"}>
                {detail.status}
              </Badge>
            </div>
            <p className="text-[11px] font-mono text-[#0A2233]/60">
              {detail.type} · {detail.location} · {detail.start} ({detail.duration} min)
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={onClose}
          className="rounded-lg p-1.5 text-[#0A2233]/60 hover:bg-[#0A2233]/10 hover:text-[#0A2233] cursor-pointer"
          aria-label="Close alert detail"
        >
          <X className="h-4 w-4" />
        </button>
      </CardHeader>

      <CardContent className="flex flex-1 min-h-0 flex-col justify-between gap-3 p-4 overflow-y-auto">
        <div className="grid grid-cols-3 gap-3">
          <div className="rounded-lg bg-[#D95338]/10 px-3 py-2 border border-[#D95338]/20">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[#B4341C]">
              Financial Impact
            </div>
            <div className="font-mono text-lg font-bold tabular-nums text-[#B4341C]">
              ₹{detail.rupees_lost.toFixed(2)}
            </div>
          </div>
          <div className="rounded-lg bg-[#0A2233]/[0.04] px-3 py-2 border border-[#0A2233]/10">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[#0A2233]/55">
              Water Lost
            </div>
            <div className="font-mono text-lg font-bold tabular-nums text-[#0A2233]">
              {detail.litres_lost.toFixed(0)} L
            </div>
          </div>
          <div className="rounded-lg bg-[#0B7C8C]/10 px-3 py-2 border border-[#0B7C8C]/25">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[#085F6B]">
              Automatic Action
            </div>
            <div className="mt-0.5 flex items-center gap-1 text-xs font-bold text-[#085F6B]">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">{detail.action_taken ?? "Alert logged"}</span>
            </div>
          </div>
        </div>

        <div className="rounded-lg border border-[#0A2233]/10 bg-white/80 p-3">
          <div className="mb-1 text-[11px] font-bold uppercase tracking-wider text-[#0A2233]/60">
            Triggering Readings (Alert Window Shaded)
          </div>
          <div className="h-44 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(25,32,43,0.1)" />
                <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#475569" }} />
                <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                <Tooltip
                  contentStyle={{
                    background: "#0A2233",
                    border: "none",
                    borderRadius: "8px",
                    color: "#E6F4FA",
                    fontSize: "12px",
                  }}
                />
                <ReferenceArea
                  x1={shadeStart}
                  x2={shadeEnd}
                  fill="#D95338"
                  fillOpacity={0.16}
                />
                <Line
                  type="monotone"
                  dataKey="value"
                  name="Measured"
                  stroke="#D95338"
                  strokeWidth={2.5}
                  dot={{ r: 4 }}
                />
                <Line
                  type="monotone"
                  dataKey="baseline"
                  name="Baseline"
                  stroke="#0B7C8C"
                  strokeDasharray="4 4"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-lg border border-[#0A2233]/10 bg-[#0A2233]/[0.03] p-3">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#0A2233]/55">
              Plain-English Explanation
            </div>
            <p className="mt-1 text-xs leading-relaxed text-[#0A2233]">
              {detail.explanation}
            </p>
          </div>

          <div className="rounded-lg border border-[#0B7C8C]/25 bg-[#0B7C8C]/[0.07] p-3">
            <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-[#085F6B]">
              <Lightbulb className="h-3.5 w-3.5" />
              <span>Recommended Action</span>
            </div>
            <p className="mt-1 text-xs leading-relaxed text-[#0A2233]">
              {getRecommendationForAlert(detail)}
            </p>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
