"use client";

import { useMemo } from "react";

import { formatClock } from "@/lib/format";
import { speakerColours, speakerName } from "@/lib/speakers";
import type { TimelineLine } from "@/lib/types";

/** Coloured bands showing who speaks when; click a band to jump there. */
export function SpeakerTimeline({
  timeline,
  duration,
  current,
  active,
  onSeek,
}: {
  timeline: TimelineLine[];
  duration: number;
  current: number;
  active: number;
  onSeek: (seconds: number) => void;
}) {
  const colours = useMemo(() => speakerColours(timeline), [timeline]);
  if (!timeline.length || duration <= 0) return null;
  const playing = active >= 0 ? timeline[active] : null;

  return (
    <div className="mt-3">
      <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-white/[0.05]">
        {timeline.map((line, index) => (
          <button
            key={`${line.start}-${index}`}
            type="button"
            onClick={() => onSeek(line.start)}
            title={`${speakerName(line.speaker)} · ${formatClock(line.start)}`}
            aria-label={`Jump to ${speakerName(line.speaker)} at ${formatClock(line.start)}`}
            className="absolute inset-y-0 transition-opacity hover:opacity-100"
            style={{
              left: `${(line.start / duration) * 100}%`,
              width: `${Math.max(((line.end - line.start) / duration) * 100, 0.25)}%`,
              backgroundColor: colours.get(line.speaker),
              opacity: index === active ? 1 : 0.55,
            }}
          />
        ))}
        <div
          className="pointer-events-none absolute inset-y-0 w-0.5 bg-cream"
          style={{ left: `${Math.min((current / duration) * 100, 100)}%` }}
        />
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5">
        {Array.from(colours.entries()).map(([speaker, colour]) => (
          <span
            key={speaker}
            className="flex items-center gap-1.5 font-mono text-[0.55rem] uppercase tracking-[0.12em]"
            style={{ color: playing?.speaker === speaker ? colour : undefined }}
          >
            <span className="size-2 rounded-full" style={{ backgroundColor: colour }} />
            <span className={playing?.speaker === speaker ? "" : "text-faint"}>
              {speakerName(speaker)}
            </span>
          </span>
        ))}
      </div>
    </div>
  );
}
