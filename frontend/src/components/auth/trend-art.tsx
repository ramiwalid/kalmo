/**
 * What the app does, as a picture: scattered daily weigh-ins and the one calm line through them.
 * Decoration with made-up points, so it carries no numbers and is hidden from screen readers.
 */
const W = 800;
const H = 600;
const trend = (t: number) => 170 + 250 * (t * t * (3 - 2 * t)) + 14 * Math.sin(t * 9);

// Fixed "noise", so the server and the browser draw the same thing.
const NOISE = [
  -38, 22, 51, -12, -56, 34, 8, -29, 62, -44, 15, 40, -61, -8, 27, 55, -33, -18, 46, -50, 11, 36, -24, 58,
  -41, 5, 31, -55, 19, 44, -14, -36, 49, -22,
];
const DOTS = NOISE.map((n, i) => {
  const t = (i + 0.5) / NOISE.length;
  return { x: t * W, y: trend(t) + n };
});
const LINE = Array.from({ length: 81 }, (_, i) => {
  const t = i / 80;
  return `${i ? "L" : "M"}${(t * W).toFixed(1)} ${trend(t).toFixed(1)}`;
}).join("");

export const TrendArt = ({ className }: { className?: string }) => (
  <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice" aria-hidden className={className}>
    <defs>
      <linearGradient id="under-trend" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="var(--primary)" stopOpacity="0.16" />
        <stop offset="1" stopColor="var(--primary)" stopOpacity="0" />
      </linearGradient>
    </defs>
    {[100, 200, 300, 400, 500].map((y) => (
      <line key={y} x1="0" x2={W} y1={y} y2={y} stroke="var(--border)" />
    ))}
    <path d={`${LINE}L${W} ${H}L0 ${H}Z`} fill="url(#under-trend)" className="auth-fade" />
    {DOTS.map(({ x, y }, i) => (
      <circle
        key={i}
        cx={x.toFixed(1)}
        cy={y.toFixed(1)}
        r="3.75"
        fill="#71717a"
        className="auth-dot"
        style={{ animationDelay: `${i * 22}ms` }}
      />
    ))}
    <path
      d={LINE}
      pathLength={1}
      fill="none"
      stroke="var(--primary)"
      strokeWidth="3.25"
      strokeLinecap="round"
      className="auth-line"
    />
  </svg>
);
