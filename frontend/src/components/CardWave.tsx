export function CardWave({ tone = "#8FD0E8", opacity = 0.16 }: { tone?: string; opacity?: number }) {
  // A soft water band along the bottom edge of a card, in the spirit of the
  // reference dashboard. Decorative only: it sits under the content and never
  // carries meaning, so it can be dropped anywhere without changing a reading.
  return (
    <svg
      className="pointer-events-none absolute inset-x-0 bottom-0 h-10 w-full"
      viewBox="0 0 400 40"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <path
        d="M0 22 C 40 10, 80 34, 120 22 S 200 10, 240 22 S 320 34, 360 22 S 400 14, 400 22 L400 40 L0 40 Z"
        fill={tone}
        opacity={opacity}
      />
      <path
        d="M0 30 C 50 20, 90 40, 140 30 S 230 20, 280 30 S 360 40, 400 30 L400 40 L0 40 Z"
        fill={tone}
        opacity={opacity * 1.6}
      />
    </svg>
  );
}
