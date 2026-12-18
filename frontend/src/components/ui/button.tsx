import type { ButtonHTMLAttributes } from "react";
import { cn } from "./utils";

export function Button({
  variant = "primary",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "ghost" | "danger";
}) {
  const styles =
    variant === "primary"
      ? "bg-[#0A2233] text-[#F6EFE4] hover:bg-[#273142]"
      : variant === "danger"
        ? "bg-[#D95338] text-white hover:bg-[#BE422A]"
        : "bg-transparent text-[#0A2233] border border-[#0A2233]/20 hover:bg-[#0A2233]/6";

  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-50",
        styles,
        className
      )}
      {...props}
    />
  );
}
