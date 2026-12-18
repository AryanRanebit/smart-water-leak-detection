export function WaveBand() {
  // The header lower edge is a water line: two navy layers drifting at
  // different speeds over the pale canvas.
  const top =
    "M0 0 L1200 0 L1200 15 C 1080 6, 960 22, 840 15 S 600 6, 480 15 S 240 22, 120 15 S 0 6, 0 15 Z";
  const bottom =
    "M0 0 L1200 0 L1200 18 C 1100 10, 1000 24, 900 18 S 700 10, 600 18 S 400 24, 300 18 S 100 10, 0 18 Z";
  return (
    <div className="wave-band" aria-hidden="true">
      <svg viewBox="0 0 1200 24" preserveAspectRatio="none" className="slow">
        <path d={bottom} fill="#8FD0E8" opacity="0.45" />
        <path d={bottom} fill="#8FD0E8" opacity="0.45" transform="translate(1200 0)" />
      </svg>
      <svg viewBox="0 0 1200 24" preserveAspectRatio="none">
        <path d={top} fill="#0B1F2E" />
        <path d={top} fill="#0B1F2E" transform="translate(1200 0)" />
      </svg>
    </div>
  );
}
