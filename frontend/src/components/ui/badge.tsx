import type { HTMLAttributes } from "react";
import { cn } from "./utils";

export type BadgeTone = "normal" | "warn" | "critical" | "high" | "medium" | "low" | "info" | "mitigated";

const TONE_CLASSES: Record<BadgeTone, string> = {
  normal: "bg-[#8FD0E8]/12 text-[#BFE6F5] border-[#8FD0E8]/25",
  warn: "bg-[#F0B53A]/14 text-[#F5C963] border-[#F0B53A]/30",
  critical: "bg-[#FF6B5A]/15 text-[#FF8A78] border-[#FF6B5A]/35",
  high: "bg-[#DC6B2F]/15 text-[#FF9A6B] border-[#DC6B2F]/35",
  medium: "bg-[#F0B53A]/15 text-[#F5C963] border-[#F0B53A]/30",
  low: "bg-[#8FA9BC]/12 text-[#B7CBD9] border-[#8FA9BC]/25",
  info: "bg-[#2C6EB5]/12 text-[#7FB6EE] border-[#2C6EB5]/25",
  mitigated: "bg-[#8FD0E8]/14 text-[#BFE6F5] border-[#8FD0E8]/30",
};

export function Badge({
  tone = "normal",
  className,
  ...props
}: HTMLAttributes<HTMLSpanElement> & { tone?: BadgeTone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-semibold tracking-wide uppercase",
        TONE_CLASSES[tone],
        className
      )}
      {...props}
    />
  );
}
