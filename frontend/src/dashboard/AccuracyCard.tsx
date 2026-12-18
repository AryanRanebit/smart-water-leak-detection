import { useEffect, useState } from "react";
import { Award } from "lucide-react";
import { Badge } from "../components/ui/badge";
import { Card, CardContent, CardHeader } from "../components/ui/card";

interface MetricRow {
  fault_type?: string;
  precision: number;
  recall: number;
  f1: number;
  mean_ttd_minutes: number;
}

interface ScoreResponse {
  run_id: number;
  scenarios: number;
  window_days: number;
  overall: MetricRow;
  by_fault_type: MetricRow[];
  baseline_naive: {
    overall: MetricRow;
    by_fault_type: MetricRow[];
  };
}

// Measured from `python backend/benchmark.py` (100 scenarios x 7 days, no DB)
const MEASURED_BENCHMARK_FALLBACK: ScoreResponse = {
  run_id: 1,
  scenarios: 100,
  window_days: 7,
  overall: { precision: 0.56, recall: 0.89, f1: 0.687, mean_ttd_minutes: 9.6 },
  by_fault_type: [
    { fault_type: "leak", precision: 0.312, recall: 1.0, f1: 0.476, mean_ttd_minutes: 27.8 },
    { fault_type: "burst", precision: 0.944, recall: 0.85, f1: 0.895, mean_ttd_minutes: 0.0 },
    { fault_type: "overflow", precision: 1.0, recall: 0.9, f1: 0.947, mean_ttd_minutes: 5.3 },
    { fault_type: "tap_left_open", precision: 1.0, recall: 0.75, f1: 0.857, mean_ttd_minutes: 0.0 },
    { fault_type: "sensor_fault", precision: 0.432, recall: 0.95, f1: 0.594, mean_ttd_minutes: 10.5 },
  ],
  baseline_naive: {
    overall: { precision: 0.003, recall: 0.38, f1: 0.007, mean_ttd_minutes: 36.8 },
    by_fault_type: [
      { fault_type: "leak", precision: 0.001, recall: 0.4, f1: 0.002, mean_ttd_minutes: 156.2 },
      { fault_type: "burst", precision: 0.68, recall: 0.85, f1: 0.756, mean_ttd_minutes: 0.0 },
      { fault_type: "overflow", precision: 0.0, recall: 0.0, f1: 0.0, mean_ttd_minutes: 0.0 },
      { fault_type: "tap_left_open", precision: 0.006, recall: 0.65, f1: 0.011, mean_ttd_minutes: 11.5 },
      { fault_type: "sensor_fault", precision: 0.0, recall: 0.0, f1: 0.0, mean_ttd_minutes: 0.0 },
    ],
  },
};

export function AccuracyCard() {
  const [score, setScore] = useState<ScoreResponse>(MEASURED_BENCHMARK_FALLBACK);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/score")
      .then((res) => (res.ok ? (res.json() as Promise<ScoreResponse>) : null))
      .then((json) => {
        if (!cancelled && json && json.scenarios > 0) {
          setScore(json);
        }
      })
      .catch(() => {
        // Keep measured benchmark fallback
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const naiveByType = new Map(
    score.baseline_naive.by_fault_type.map((r) => [r.fault_type ?? "", r])
  );

  return (
    <Card className="flex h-full min-h-0 flex-col overflow-hidden">
      <CardHeader className="border-b border-[#E8F2F8]/10 pb-2.5">
        <div className="flex items-center gap-2">
          <Award className="h-4 w-4 text-[#F0B53A]" />
          <div>
            <h3 className="text-sm font-bold text-[#E8F2F8]">Detector Accuracy Proof</h3>
            <p className="text-[11px] text-[#E8F2F8]/55">
              {score.scenarios} simulated 7-day scenarios · Rule-based vs Naive threshold
            </p>
          </div>
        </div>
        <Badge tone="normal">F1 {(score.overall.f1 * 100).toFixed(1)}%</Badge>
      </CardHeader>

      <CardContent className="flex flex-1 min-h-0 flex-col justify-between gap-3 pt-3">
        <div className="grid grid-cols-4 gap-2">
          <div className="rounded-lg bg-[#2BB3C9]/10 px-2.5 py-2 border border-[#2BB3C9]/25">
            <div className="text-[10px] font-semibold uppercase text-[#37C6DE]">Precision</div>
            <div className="font-mono text-base font-bold tabular-nums text-[#E8F2F8]">
              {(score.overall.precision * 100).toFixed(1)}%
            </div>
            <div className="font-mono text-[10px] text-[#E8F2F8]/55">
              Naive {(score.baseline_naive.overall.precision * 100).toFixed(1)}%
            </div>
          </div>
          <div className="rounded-lg bg-[#2BB3C9]/10 px-2.5 py-2 border border-[#2BB3C9]/25">
            <div className="text-[10px] font-semibold uppercase text-[#37C6DE]">Recall</div>
            <div className="font-mono text-base font-bold tabular-nums text-[#E8F2F8]">
              {(score.overall.recall * 100).toFixed(1)}%
            </div>
            <div className="font-mono text-[10px] text-[#E8F2F8]/55">
              Naive {(score.baseline_naive.overall.recall * 100).toFixed(1)}%
            </div>
          </div>
          <div className="rounded-lg bg-[#E8F2F8]/[0.04] px-2.5 py-2 border border-[#E8F2F8]/10">
            <div className="text-[10px] font-semibold uppercase text-[#E8F2F8]/60">Mean TTD</div>
            <div className="font-mono text-base font-bold tabular-nums text-[#E8F2F8]">
              {score.overall.mean_ttd_minutes.toFixed(1)}m
            </div>
            <div className="font-mono text-[10px] text-[#E8F2F8]/55">
              Naive {score.baseline_naive.overall.mean_ttd_minutes.toFixed(1)}m
            </div>
          </div>
          <div className="rounded-lg bg-[#E8F2F8]/[0.04] px-2.5 py-2 border border-[#E8F2F8]/10">
            <div className="text-[10px] font-semibold uppercase text-[#E8F2F8]/60">Overall F1</div>
            <div className="font-mono text-base font-bold tabular-nums text-[#2BB3C9]">
              {score.overall.f1.toFixed(3)}
            </div>
            <div className="font-mono text-[10px] text-[#FF6B5A]">
              Naive {score.baseline_naive.overall.f1.toFixed(3)}
            </div>
          </div>
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto rounded-lg border border-[#E8F2F8]/10 bg-[#E8F2F8]/[0.045]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#E8F2F8]/10 bg-[#0E2433]/60 text-[10px] uppercase tracking-wider text-[#E8F2F8]/65">
              <tr>
                <th className="px-3 py-2">Fault Type</th>
                <th className="px-2 py-2 text-right">Precision</th>
                <th className="px-2 py-2 text-right">Recall</th>
                <th className="px-2 py-2 text-right">Rule F1</th>
                <th className="px-2 py-2 text-right">Naive F1</th>
                <th className="px-3 py-2 text-right">TTD</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E8F2F8]/8 font-mono tabular-nums">
              {score.by_fault_type.map((row) => {
                const naive = naiveByType.get(row.fault_type ?? "");
                return (
                  <tr key={row.fault_type}>
                    <td className="px-3 py-1.5 font-sans font-semibold text-[#E8F2F8]">
                      {row.fault_type}
                    </td>
                    <td className="px-2 py-1.5 text-right">{row.precision.toFixed(3)}</td>
                    <td className="px-2 py-1.5 text-right">{row.recall.toFixed(3)}</td>
                    <td className="px-2 py-1.5 text-right font-bold text-[#37C6DE]">
                      {row.f1.toFixed(3)}
                    </td>
                    <td className="px-2 py-1.5 text-right text-[#E8F2F8]/55">
                      {naive ? naive.f1.toFixed(3) : "—"}
                    </td>
                    <td className="px-3 py-1.5 text-right">{row.mean_ttd_minutes.toFixed(1)}m</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}
