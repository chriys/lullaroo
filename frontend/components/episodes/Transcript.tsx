"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { cn, formatClock } from "@/lib/format";
import { isNarrator, speakerColours, speakerName } from "@/lib/speakers";
import type { TimelineLine } from "@/lib/types";

/** The script as it plays: who speaks, when; the current line follows the audio. */
export function Transcript({
  timeline,
  active,
  onSeek,
}: {
  timeline: TimelineLine[];
  active: number;
  onSeek: (seconds: number) => void;
}) {
  const colours = useMemo(() => speakerColours(timeline), [timeline]);
  const listRef = useRef<HTMLOListElement | null>(null);
  const [follow, setFollow] = useState(true);

  useEffect(() => {
    if (!follow || active < 0 || !listRef.current) return;
    const item = listRef.current.querySelector<HTMLElement>(`[data-line="${active}"]`);
    if (!item) return;
    const list = listRef.current;
    const top = item.offsetTop - list.clientHeight / 3;
    list.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
  }, [active, follow]);

  if (!timeline.length) return null;

  return (
    <div className="panel p-5">
      <div className="flex items-center justify-between gap-3">
        <p className="eyebrow text-amber/80">Script · read along</p>
        <label className="flex cursor-pointer items-center gap-2 font-mono text-[0.55rem] uppercase tracking-[0.12em] text-faint">
          <input
            type="checkbox"
            checked={follow}
            onChange={(event) => setFollow(event.target.checked)}
            className="accent-[#e9b872]"
          />
          Follow audio
        </label>
      </div>
      <ol ref={listRef} className="relative mt-3 max-h-[min(70vh,720px)] space-y-1 overflow-y-auto pr-1">
        {timeline.map((line, index) => {
          const current = index === active;
          const narrator = isNarrator(line.speaker);
          const colour = colours.get(line.speaker);
          const sameAsBefore = index > 0 && timeline[index - 1].speaker === line.speaker;
          return (
            <li key={`${line.start}-${index}`} data-line={index}>
              <button
                type="button"
                onClick={() => onSeek(line.start)}
                className={cn(
                  "grid w-full grid-cols-[44px_minmax(0,1fr)] gap-3 rounded-lg border-l-2 px-2.5 py-2 text-left transition",
                  current ? "bg-white/[0.06]" : "hover:bg-white/[0.03]",
                )}
                style={{ borderLeftColor: current ? colour : "transparent" }}
              >
                <span className="pt-0.5 font-mono text-[0.58rem] text-faint">
                  {formatClock(line.start)}
                </span>
                <span className="min-w-0">
                  {!sameAsBefore ? (
                    <span
                      className="mb-0.5 block font-mono text-[0.56rem] uppercase tracking-[0.14em]"
                      style={{ color: colour }}
                    >
                      {speakerName(line.speaker)}
                    </span>
                  ) : null}
                  <span
                    className={cn(
                      "block text-[0.8rem] leading-relaxed",
                      narrator && "italic",
                      current ? "text-cream" : "text-muted",
                    )}
                  >
                    {line.text}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
