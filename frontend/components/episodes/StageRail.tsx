import { Check } from "lucide-react";

import { cn } from "@/lib/format";
import { STAGES, currentStageIndex } from "@/lib/stages";
import type { EpisodeSummary } from "@/lib/types";

export function StageRail({ episode }: { episode: EpisodeSummary }) {
  const current = currentStageIndex(episode.stage, episode.status, episode.gate);
  const completed = episode.status === "completed";
  const stopped = ["failed", "rejected", "cancelled"].includes(episode.status);
  const pct = Math.round((Math.min(current, STAGES.length) / STAGES.length) * 100);

  return (
    <div className="panel-soft px-4 py-4 sm:px-6 sm:py-5">
      <div className="mb-4 flex items-center justify-between gap-3">
        <p className="eyebrow">The production line</p>
        <p className="font-mono text-[0.52rem] uppercase tracking-[0.14em] text-faint">
          {completed ? "Complete" : stopped ? episode.status : `${pct}% · ${episode.stage || "brief"}`}
        </p>
      </div>
      <div className="flex items-start overflow-x-auto pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {STAGES.map((stage, index) => {
          const done = completed || index < current;
          const active = !completed && index === current;
          const failedHere = stopped && index === Math.min(current, STAGES.length - 1);
          return (
            <div key={stage.id} className="flex min-w-0 flex-1 items-start">
              <div className="flex min-w-[58px] flex-col items-center gap-2">
                <span
                  className={cn(
                    "relative grid size-7 place-items-center rounded-full border font-mono text-[0.52rem] transition-colors",
                    done && "border-amber/60 bg-amber text-ink",
                    active && !failedHere && "border-amber/70 bg-amber/[0.08] text-amber",
                    failedHere && "border-rose/60 bg-rose/[0.1] text-rose",
                    !done && !active && !failedHere && "border-white/12 text-faint",
                  )}
                >
                  {active && !failedHere ? (
                    <span className="absolute inset-0 animate-ping rounded-full border border-amber/30" />
                  ) : null}
                  {done ? <Check className="size-3" strokeWidth={3} /> : String(index + 1).padStart(2, "0")}
                </span>
                <span
                  className={cn(
                    "whitespace-nowrap font-mono text-[0.48rem] uppercase tracking-[0.1em]",
                    done && "text-cream/65",
                    active && !failedHere && "text-amber",
                    failedHere && "text-rose",
                    !done && !active && !failedHere && "text-faint/70",
                  )}
                >
                  {stage.short}
                </span>
              </div>
              {index < STAGES.length - 1 ? (
                <span
                  className={cn(
                    "mt-[13px] h-px min-w-2 flex-1",
                    index < current ? "bg-amber/45" : "bg-white/[0.08]",
                  )}
                />
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}
