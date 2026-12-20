/** Scattered weigh-ins, one clear line through them. */
export const Logo = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 32 32" aria-hidden className={className}>
    <g fill="#6b6b80">
      <circle cx="6" cy="6.5" r="2" />
      <circle cx="12.5" cy="15.5" r="2" />
      <circle cx="19" cy="12" r="2" />
      <circle cx="26" cy="25.5" r="2" />
    </g>
    <path d="M4 10.5c8 1 14 5 24 10" fill="none" stroke="#8f87ff" strokeWidth="3" strokeLinecap="round" />
  </svg>
);
