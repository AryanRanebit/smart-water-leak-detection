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
      ? "bg-[#8FD0E8] text-[#06121A] hover:bg-[#BFE6F5]"
      : variant === "danger"
        ? "bg-[#FF6B5A] text-white hover:bg-[#BE422A]"
        : "bg-transparent text-[#E8F2F8] border border-[#E8F2F8]/20 hover:bg-[#E8F2F8]/6";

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
