"use client";

import { cn } from "@/lib/format";

const BAR_HEIGHTS = Array.from({ length: 64 }, (_, index) => {
  const a = Math.abs(Math.sin(index * 1.7 + 0.6));
  const b = Math.abs(Math.cos(index * 0.53 + 1.2));
  return 16 + Math.round(a * 58 + b * 24);
});

export function Waveform({
  active = false,
  progress = 0,
  bars = 64,
  className,
  onSeek,
  flat = false,
}: {
  active?: boolean;
  /** 0..1 — how much of the waveform has been played. */
  progress?: number;
  bars?: number;
  className?: string;
  onSeek?: (ratio: number) => void;
  flat?: boolean;
}) {
  const heights = BAR_HEIGHTS.slice(0, bars);
  const ratio = Math.max(0, Math.min(1, progress));
  return (
    <div
      className={cn(
        "flex h-14 w-full items-center gap-[2px]",
        onSeek && "cursor-pointer",
        className,
      )}
      onClick={
        onSeek
          ? (event) => {
              const rect = event.currentTarget.getBoundingClientRect();
              onSeek(Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)));
            }
          : undefined
      }
      role={onSeek ? "slider" : undefined}
      aria-label={onSeek ? "Seek audio" : undefined}
      aria-valuemin={onSeek ? 0 : undefined}
      aria-valuemax={onSeek ? 100 : undefined}
      aria-valuenow={onSeek ? Math.round(ratio * 100) : undefined}
    >
      {heights.map((height, index) => {
        const played = index / heights.length <= ratio;
        return (
          <span
            key={index}
            className={cn(
              "min-w-[1px] flex-1 rounded-full transition-colors duration-300",
              played ? "bg-gradient-to-t from-amber/70 to-amber-bright" : "bg-white/12",
              flat && "opacity-60",
            )}
            style={{
              height: `${height}%`,
              animation: active
                ? `wave ${1 + ((index * 7) % 9) / 10}s ease-in-out ${(index % 11) * 0.07}s infinite`
                : undefined,
              transformOrigin: "center",
            }}
          />
        );
      })}
    </div>
  );
}
