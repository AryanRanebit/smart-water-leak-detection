export function WaterBackdrop() {
  return (
    <div className="water-bg" aria-hidden="true">
      <svg className="blob-a" viewBox="0 0 600 600">
        <path d="M300 40 C 430 30, 560 120, 555 250 C 550 380, 470 545, 320 552 C 180 558, 45 470, 40 320 C 35 180, 165 50, 300 40 Z" fill="#1E4A63" opacity="0.55" />
        <path d="M300 120 C 390 112, 480 170, 478 262 C 476 356, 410 470, 312 476 C 214 482, 120 420, 118 316 C 116 214, 210 128, 300 120 Z" fill="#2C7BE5" opacity="0.22" />
      </svg>
      <svg className="blob-b" viewBox="0 0 700 700">
        <path d="M350 60 C 520 50, 670 190, 660 360 C 650 520, 520 660, 340 655 C 170 650, 40 520, 45 340 C 50 170, 180 70, 350 60 Z" fill="#17506B" opacity="0.5" />
      </svg>
      <svg className="squiggle" viewBox="0 0 320 80" fill="none">
        <path d="M2 46 C 40 10, 70 10, 100 44 S 160 78, 190 44 S 250 10, 280 44 S 310 70, 318 50" stroke="#A8D8E8" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
    </div>
  );
}
