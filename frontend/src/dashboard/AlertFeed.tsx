import { useEffect, useState } from "react";
import { AlertOctagon, AlertTriangle, Info, ShieldCheck } from "lucide-react";
import { Badge, type BadgeTone } from "../components/ui/badge";
import { Card, CardContent, CardHeader } from "../components/ui/card";
import type { AlertItem } from "../three/types";

function severityTone(severity: string): BadgeTone {
  const s = severity.toLowerCase();
  if (s === "critical") return "critical";
  if (s === "high") return "high";
  if (s === "medium") return "medium";
  if (s === "low") return "low";
  return "info";
}

function SeverityIcon({ severity }: { severity: string }) {
  const s = severity.toLowerCase();
  if (s === "critical") return <AlertOctagon className="h-4 w-4 shrink-0 text-[#FF6B5A]" />;
  if (s === "high" || s === "medium") return <AlertTriangle className="h-4 w-4 shrink-0 text-[#F0B53A]" />;
  return <Info className="h-4 w-4 shrink-0 text-[#2C6EB5]" />;
}

function LiveRupeeCounter({ alert }: { alert: AlertItem }) {
  const [extraRupees, setExtraRupees] = useState<number>(0);

  useEffect(() => {
    if (alert.status !== "open") {
      setExtraRupees(0);
      return;
    }
    // Tick live rupee counter upward every second while the alert remains open
    const lossPerSec =
      alert.rupees_lost > 0 && alert.duration > 0
        ? alert.rupees_lost / (alert.duration * 60)
        : 0.03;
    const id = window.setInterval(() => {
      setExtraRupees((v) => v + Math.max(0.01, lossPerSec));
    }, 1000);
    return () => window.clearInterval(id);
  }, [alert.status, alert.rupees_lost, alert.duration]);

  const total = alert.rupees_lost + extraRupees;

  return (
    <div className="text-right">
      <div
        className={`font-mono text-sm font-bold tabular-nums ${
          alert.status === "open" ? "text-[#FF6B5A]" : "text-[#E8F2F8]"
        }`}
      >
        ₹{total.toFixed(2)}
      </div>
      <div className="text-[10px] font-mono tabular-nums text-[#E8F2F8]/55">
        {alert.litres_lost.toFixed(0)} L lost
      </div>
    </div>
  );
}

export function AlertFeed({
  alerts,
  selectedAlertId,
  onSelectAlert,
}: {
  alerts: AlertItem[];
  selectedAlertId?: string | null;
  onSelectAlert?: (alert: AlertItem) => void;
}) {
  const sorted = [...alerts].sort((a, b) => b.start.localeCompare(a.start));

  return (
    <Card className="flex h-full min-h-0 flex-col overflow-hidden">
      <CardHeader className="border-b border-[#E8F2F8]/10 pb-3">
        <div>
          <h2 className="text-sm font-bold tracking-tight text-[#E8F2F8]">Live Alert Feed</h2>
          <p className="text-[11px] text-[#E8F2F8]/55">
            Newest first · ₹25/kL tariff
          </p>
        </div>
        <Badge tone={sorted.some((a) => a.status === "open") ? "critical" : "normal"}>
          {sorted.length} {sorted.length === 1 ? "alert" : "alerts"}
        </Badge>
      </CardHeader>

      <CardContent className="flex-1 min-h-0 overflow-y-auto p-3 space-y-2.5">
        {sorted.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-[#E8F2F8]/55">
            <ShieldCheck className="h-8 w-8 text-[#8FD0E8]" />
            <p className="text-xs font-medium">All campus lines normal. No active alerts.</p>
          </div>
        ) : (
          sorted.map((alert) => {
            const isSelected = selectedAlertId === alert.id;
            return (
              <button
                key={alert.id}
                type="button"
                onClick={() => onSelectAlert?.(alert)}
                className={`w-full rounded-lg border p-3 text-left transition-colors cursor-pointer ${
                  isSelected
                    ? "border-[#FF6B5A]/40 bg-[#FF6B5A]/[0.07]"
                    : "border-[#E8F2F8]/10 bg-[#E8F2F8]/[0.045] hover:bg-[#E8F2F8]/[0.10]"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <SeverityIcon severity={alert.severity} />
                    <Badge tone={severityTone(alert.severity)}>{alert.severity}</Badge>
                    <span className="truncate text-xs font-bold text-[#E8F2F8]">
                      {alert.type} · {alert.location}
                    </span>
                  </div>
                  <LiveRupeeCounter alert={alert} />
                </div>

                <p className="mt-1.5 text-xs leading-snug text-[#E8F2F8]/80">
                  {alert.explanation}
                </p>

                <div className="mt-2 flex items-center justify-between gap-2 text-[10px]">
                  <span className="font-mono text-[#E8F2F8]/55">
                    {alert.start} · {alert.duration}m
                  </span>
                  {alert.action_taken ? (
                    <Badge tone="mitigated">{alert.action_taken}</Badge>
                  ) : (
                    <Badge tone={alert.status === "open" ? "critical" : "normal"}>
                      {alert.status}
                    </Badge>
                  )}
                </div>
              </button>
            );
          })
        )}
      </CardContent>
    </Card>
  );
}
