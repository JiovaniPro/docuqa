// Illustrations maison, au trait : les touches de marque. Décoratives, ignorées des lecteurs d'écran.
const line = { fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round" } as const;

export const Wheat = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 40 64" className={className} aria-hidden="true" {...line}>
    <path d="M20 62V14" />
    {[14, 24, 34, 44].map((y) => (
      <path key={y} d={`M20 ${y + 8}C10 ${y + 6} 8 ${y - 2} 9 ${y - 6}c7 1 11 6 11 14Zm0 0c10-2 12-10 11-14-7 1-11 6-11 14Z`} />
    ))}
    <path d="M20 14c-4-4-3-9 0-12 3 3 4 8 0 12Z" />
  </svg>
);

export const Tag = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 64 64" className={className} aria-hidden="true" {...line}>
    <path d="M26 20h24a5 5 0 0 1 5 5v28a5 5 0 0 1-5 5H26a5 5 0 0 1-5-5V25a5 5 0 0 1 5-5Z" transform="rotate(-12 38 39)" />
    <circle cx="31" cy="26" r="2.5" />
    <path d="M30 25C22 18 10 14 7 7c9-3 20 6 23 18M32 40l16-3M33 47l11-2" />
  </svg>
);

export const Tin = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 200 200" className={className} aria-hidden="true" {...line}>
    <ellipse cx="100" cy="76" rx="58" ry="22" />
    <path d="M42 76v48c0 12 26 22 58 22s58-10 58-22V76" />
    <ellipse cx="100" cy="74" rx="42" ry="14" />
    <path d="M42 100c0 12 26 22 58 22s58-10 58-22M100 62c-7 6-7 18 0 24 7-6 7-18 0-24Z" />
  </svg>
);

export const Radius = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 240 240" className={className} aria-hidden="true" {...line}>
    <circle cx="120" cy="120" r="108" strokeDasharray="3 7" />
    <circle cx="120" cy="120" r="72" opacity=".5" />
    <circle cx="120" cy="120" r="36" opacity=".3" />
    <path d="M104 126v-16l16-12 16 12v16Zm16-6v6M126 114l82-60" />
    <text x="168" y="106" fill="currentColor" stroke="none" fontSize="20" fontWeight="700">8 km</text>
  </svg>
);
