export function NexusMark({ className = "size-7" }: { className?: string }) {
  // Five nodes joined to a hub: sources converging into one retrieval index.
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect x="0.5" y="0.5" width="31" height="31" rx="7" fill="#111d2c" stroke="rgba(255,255,255,.14)" />
      <g stroke="#48c9a5" strokeWidth="1.6" strokeLinecap="round">
        <path d="M16 16 8 9M16 16l8-7M16 16 8 23M16 16l8 7M16 16v-9" opacity=".55" />
      </g>
      <circle cx="16" cy="16" r="3.4" fill="#48c9a5" />
      {[[8, 9], [24, 9], [8, 23], [24, 23], [16, 7]].map(([x, y]) => (
        <circle key={`${x}-${y}`} cx={x} cy={y} r="1.9" fill="#e9eef2" />
      ))}
    </svg>
  );
}

export function NexusWordmark() {
  return (
    <div className="flex items-center gap-2.5">
      <NexusMark />
      <div className="leading-none">
        <div className="font-heading text-[15px] font-bold tracking-[0.14em] text-ink">NEXUS</div>
        <div className="mt-1 text-[10px] tracking-wide text-ink-3">Knowledge Intelligence</div>
      </div>
    </div>
  );
}
