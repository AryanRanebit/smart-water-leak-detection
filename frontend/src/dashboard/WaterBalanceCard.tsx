import { useEffect, useRef, useState } from "react";
import { Droplets, TrendingDown } from "lucide-react";
import rawNetwork from "../../../backend/network.json";
import type { LiveFrame, NetworkConfig } from "../three/types";

const network = rawNetwork as NetworkConfig;
const TARIFF_INR_PER_KL = 25;

/** Eases a number toward its new value so a live reading does not jump. */
function useSmooth(value: number, ms = 550) {
  const [shown, setShown] = useState(value);
  const fromRef = useRef(value);
  const startRef = useRef(0);
  const rafRef = useRef(0);
  useEffect(() => {
    fromRef.current = shown;
    startRef.current = performance.now();
    cancelAnimationFrame(rafRef.current);
    const tick = (now: number) => {
      const t = Math.min(1, (now - startRef.current) / ms);
      const eased = 1 - Math.pow(1 - t, 3);
      setShown(fromRef.current + (value - fromRef.current) * eased);
      if (t < 1) rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [value, ms]);
  return shown;
}


export function WaterBalanceCard({ frame }: { frame: LiveFrame }) {
  // Campus water balance: what enters the trunk against what the building inlet
  // meters account for. Both sides are flow meters with no tank between them, so
  // a gap is water leaving the system. Consumption meters are the wrong side of
  // this comparison: tanks buffer, so outlet never equals inlet at one instant.
  const inflow = frame.sensors["M0"]?.value ?? 0;
  const outflow = network.buildings.reduce(
    (sum, b) => sum + (frame.sensors[b.sensors.inlet_flow]?.value ?? 0),
    0
  );
  const loss = Math.max(0, inflow - outflow);
  const lossPct = inflow > 0 ? (loss / inflow) * 100 : 0;
  const lossPerDay = loss * 60 * 24; // L/min -> L/day
  const rupeesPerMonth = (lossPerDay * 30 * TARIFF_INR_PER_KL) / 1000;

  const barWidth = inflow > 0 ? Math.min(100, (outflow / inflow) * 100) : 0;
  const alarming = loss > 2;
  const shownLoss = useSmooth(loss);

  return (
    <div className="card-water relative overflow-hidden rounded-xl border border-[#E8F2F8]/12 p-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Droplets className="h-4 w-4 text-[#8FD0E8]" />
          <h3 className="text-sm font-bold tracking-tight text-[#E8F2F8]">Campus water balance</h3>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-wider text-[#E8F2F8]/45">
          live
        </span>
      </div>

      <div className="mt-3 flex items-end justify-between">
        <div>
          <div className="text-[10px] font-semibold uppercase tracking-wider text-[#E8F2F8]/55">
            Unexplained loss
          </div>
          <div className={"font-mono text-2xl font-bold tabular-nums transition-colors duration-500 " + (alarming ? "text-[#FF6B5A]" : "text-[#8FD0E8]")}>
            {shownLoss.toFixed(1)}
            <span className="ml-1 text-xs font-medium text-[#E8F2F8]/55">L/min</span>
          </div>
        </div>
        <div className="text-right">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-[#E8F2F8]/55">
            {lossPct.toFixed(1)}% of inflow
          </div>
          <div className="flex items-center justify-end gap-1 font-mono text-sm font-bold tabular-nums text-[#F0B53A]">
            <TrendingDown className="h-3.5 w-3.5" />
            {"\u20b9"}
            {rupeesPerMonth.toFixed(0)}/mo
          </div>
        </div>
      </div>

      <div className={"water-track mt-3 " + (alarming ? "balance-alarm" : "")}>
        <div className="water-fill" style={{ width: barWidth + "%" }}>
          <div
            className="water-body"
            style={{ background: "linear-gradient(180deg, #D6EFFA 0%, #A8D8E8 55%, #4E8FB8 100%)" }}
          />
          <div className="water-surface" />
        </div>
      </div>

      <div className="mt-2 flex justify-between font-mono text-[10px] tabular-nums text-[#E8F2F8]/55">
        <span>in {inflow.toFixed(1)}</span>
        <span>metered in {outflow.toFixed(1)}</span>
      </div>
    </div>
  );
}
