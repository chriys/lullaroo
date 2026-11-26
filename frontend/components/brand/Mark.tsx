import { cn } from "@/lib/format";

export function Mark({ className, size = 30 }: { className?: string; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      aria-hidden="true"
      className={cn("shrink-0", className)}
    >
      <defs>
        <linearGradient id="lullaroo-mark" x1="6" y1="4" x2="34" y2="37">
          <stop stopColor="#f6cf94" />
          <stop offset="0.55" stopColor="#e9b872" />
          <stop offset="1" stopColor="#c97a52" />
        </linearGradient>
      </defs>
      <path
        d="M29.7 29.9A13.4 13.4 0 1 1 15.2 7.4a10.4 10.4 0 0 0 14.5 22.5Z"
        fill="url(#lullaroo-mark)"
      />
      <circle cx="30.4" cy="9.4" r="1.9" fill="#f6cf94" />
      <path
        d="M8 32.2c2.6-1.2 4.3-1.2 6.9 0 2.6 1.2 4.3 1.2 6.9 0 2.6-1.2 4.3-1.2 6.9 0"
        stroke="rgba(245,237,225,0.32)"
        strokeWidth="1.1"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Wordmark({ compact = false }: { compact?: boolean }) {
  return (
    <span className="flex items-center gap-3">
      <span className="grid size-10 place-items-center rounded-xl border border-amber/20 bg-gradient-to-b from-amber/[0.14] to-transparent shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]">
        <Mark size={25} />
      </span>
      <span className="flex flex-col">
        <span className="display text-[1.45rem] leading-none tracking-[-0.02em] text-cream">
          Lullaroo
        </span>
        {!compact ? (
          <span className="mt-1 font-mono text-[0.5rem] uppercase tracking-[0.28em] text-faint">
            audio drama studio
          </span>
        ) : null}
      </span>
    </span>
  );
}
