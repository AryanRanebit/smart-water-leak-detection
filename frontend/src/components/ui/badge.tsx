import type { HTMLAttributes } from "react";
import { cn } from "./utils";

export type BadgeTone = "normal" | "warn" | "critical" | "high" | "medium" | "low" | "info" | "mitigated";

const TONE_CLASSES: Record<BadgeTone, string> = {
  normal: "bg-[#1F8A7E]/12 text-[#16695F] border-[#1F8A7E]/25",
  warn: "bg-[#C9821E]/14 text-[#9B5E0D] border-[#C9821E]/30",
  critical: "bg-[#D95338]/15 text-[#B4341C] border-[#D95338]/35",
  high: "bg-[#DC6B2F]/15 text-[#A54412] border-[#DC6B2F]/35",
  medium: "bg-[#C9821E]/15 text-[#8F580B] border-[#C9821E]/30",
  low: "bg-[#475569]/12 text-[#334155] border-[#475569]/25",
  info: "bg-[#2C6EB5]/12 text-[#1D4E87] border-[#2C6EB5]/25",
  mitigated: "bg-[#1F8A7E]/14 text-[#16695F] border-[#1F8A7E]/30",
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
