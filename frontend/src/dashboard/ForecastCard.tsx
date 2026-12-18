import { useEffect, useState } from "react";
import { TrendingUp } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import rawNetwork from "../../../backend/network.json";
import { Badge } from "../components/ui/badge";
import { Card, CardContent, CardHeader } from "../components/ui/card";
import type { NetworkConfig } from "../three/types";

const network = rawNetwork as NetworkConfig;

interface ForecastApiResponse {
  building_id: string;
  mape_pct: number;
  tariff_inr_per_kl: number;
  actual_last_7d: { date: string; litres: number }[];
  forecast_next_7d: {
    date: string;
    predicted_litres: number;
    lower_litres: number;
    upper_litres: number;
    predicted_rupees: number;
  }[];
}

const FALLBACK_FORECAST: ForecastApiResponse = {
  building_id: "campus",
  mape_pct: 6.8,
  tariff_inr_per_kl: 25.0,
  actual_last_7d: [
    { date: "2026-12-11", litres: 106400 },
    { date: "2026-12-12", litres: 72100 },
    { date: "2026-12-13", litres: 69800 },
    { date: "2026-12-14", litres: 108200 },
    { date: "2026-12-15", litres: 107100 },
    { date: "2026-12-16", litres: 109400 },
    { date: "2026-12-17", litres: 107900 },
  ],
  forecast_next_7d: [
    { date: "2026-12-18", predicted_litres: 108100, lower_litres: 97300, upper_litres: 118900, predicted_rupees: 2702.5 },
    { date: "2026-12-19", predicted_litres: 73500, lower_litres: 66150, upper_litres: 80850, predicted_rupees: 1837.5 },
    { date: "2026-12-20", predicted_litres: 71200, lower_litres: 64080, upper_litres: 78320, predicted_rupees: 1780.0 },
    { date: "2026-12-21", predicted_litres: 108500, lower_litres: 97650, upper_litres: 119350, predicted_rupees: 2712.5 },
    { date: "2026-12-22", predicted_litres: 107900, lower_litres: 97110, upper_litres: 118690, predicted_rupees: 2697.5 },
    { date: "2026-12-23", predicted_litres: 109100, lower_litres: 98190, upper_litres: 120010, predicted_rupees: 2727.5 },
    { date: "2026-12-24", predicted_litres: 108400, lower_litres: 97560, upper_litres: 119240, predicted_rupees: 2710.0 },
  ],
};

export function ForecastCard() {
  const [building, setBuilding] = useState<string>("campus");
  const [data, setData] = useState<ForecastApiResponse>(FALLBACK_FORECAST);

  useEffect(() => {
    let cancelled = false;
    fetch(`/api/forecast?building=${encodeURIComponent(building)}`)
      .then((res) => (res.ok ? (res.json() as Promise<ForecastApiResponse>) : null))
      .then((json) => {
        if (!cancelled && json) setData(json);
      })
      .catch(() => {
        // Keep fallback forecast when offline
      });
    return () => {
      cancelled = true;
    };
  }, [building]);

  const chartPoints = [
    ...data.actual_last_7d.map((d) => ({
      date: d.date.slice(5),
      actual: d.litres,
      predicted: null as number | null,
      band: null as [number, number] | null,
    })),
    ...data.forecast_next_7d.map((d) => ({
      date: d.date.slice(5),
      actual: null as number | null,
      predicted: d.predicted_litres,
      band: [d.lower_litres, d.upper_litres] as [number, number],
    })),
  ];

  return (
    <Card className="flex h-full min-h-0 flex-col">
      <CardHeader className="border-b border-[#E8F2F8]/10 pb-2.5">
        <div className="flex items-center gap-2">
          <TrendingUp className="h-4 w-4 text-[#8FD0E8]" />
          <div>
            <h3 className="text-sm font-bold text-[#E8F2F8]">7-Day Demand Forecast</h3>
            <p className="text-[11px] text-[#E8F2F8]/55">
              Actual vs predicted litres/day with ±10% band
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Badge tone="normal">MAPE {data.mape_pct.toFixed(1)}%</Badge>
          <select
            value={building}
            onChange={(e) => setBuilding(e.target.value)}
            className="rounded-md border border-[#E8F2F8]/20 bg-[#0A1B27] px-2 py-1 text-xs font-semibold text-[#E8F2F8]"
          >
            <option value="campus">Campus</option>
            {network.buildings.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
        </div>
      </CardHeader>

      <CardContent className="flex-1 min-h-0 pt-3">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chartPoints} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(25,32,43,0.1)" />
            <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#8FA9BC" }} />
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
              dataKey="band"
              name="Confidence Band"
              stroke="none"
              fill="#8FD0E8"
              fillOpacity={0.18}
            />
            <Line
              type="monotone"
              dataKey="actual"
              name="Actual (L)"
              stroke="#E8F2F8"
              strokeWidth={2.5}
              dot={{ r: 3 }}
            />
            <Line
              type="monotone"
              dataKey="predicted"
              name="Predicted (L)"
              stroke="#8FD0E8"
              strokeWidth={2.5}
              strokeDasharray="5 4"
              dot={{ r: 3 }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
