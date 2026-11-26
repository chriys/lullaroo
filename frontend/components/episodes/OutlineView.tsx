"use client";

import { Download, GitBranch, Sparkles } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { episodeArtifact } from "@/lib/api";
import { cn } from "@/lib/format";
import type { EpisodeSummary, Outline, OutlineScoreEntry } from "@/lib/types";

const CRITERIA: Array<{ key: keyof OutlineScoreEntry; label: string }> = [
  { key: "hook", label: "Hook" },
  { key: "tension", label: "Tension" },
  { key: "continuity", label: "Continuity" },
  { key: "formula_fit", label: "Fit" },
  { key: "cliffhanger", label: "Cliff" },
  { key: "pacing", label: "Pacing" },
];

export function OutlineView({ episode }: { episode: EpisodeSummary }) {
  const outline = episode.outline;
  const scores = episode.outline_scores ?? [];

  if (!outline && !episode.outline_markdown) {
    return (
      <EmptyState
        icon={GitBranch}
        title="No outline yet."
        description="The plotter will draft candidate spines, the critic will score them, and the strongest outline will wait for you at the first gate."
      />
    );
  }

  return (
    <div className="space-y-4">
      {scores.length ? (
        <div className="panel p-5 sm:p-6">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <p className="eyebrow text-amber/80">The scoring room</p>
              <h3 className="display mt-1.5 text-[1.35rem] text-cream">
                Candidate spines
              </h3>
            </div>
            <span className="font-mono text-[0.52rem] uppercase tracking-[0.14em] text-faint">
              pass {episode.outline_iteration ?? 1}
            </span>
          </div>
          <div className="grid gap-2.5 md:grid-cols-2">
            {scores.map((score) => {
              const winner = score.title === outline?.title;
              return (
                <div
                  key={`${score.candidate_index}-${score.title}`}
                  className={cn(
                    "rounded-xl border p-4",
                    winner
                      ? "border-amber/30 bg-amber/[0.045]"
                      : "border-white/[0.07] bg-white/[0.015]",
                  )}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-[0.84rem] text-cream/90">
                        {score.title || `Candidate ${score.candidate_index + 1}`}
                      </p>
                      {winner ? (
                        <span className="mt-1 inline-flex items-center gap-1 font-mono text-[0.48rem] uppercase tracking-[0.14em] text-amber">
                          <Sparkles className="size-2.5" />
                          selected
                        </span>
                      ) : (
                        <span className="mt-1 block font-mono text-[0.48rem] uppercase tracking-[0.14em] text-faint">
                          candidate {score.candidate_index + 1}
                        </span>
                      )}
                    </div>
                    <span className="display shrink-0 text-[1.55rem] leading-none text-cream">
                      {score.overall.toFixed(1)}
                    </span>
                  </div>
                  <div className="mt-3 h-1 overflow-hidden rounded-full bg-white/[0.07]">
                    <div
                      className={cn(
                        "h-full rounded-full bg-gradient-to-r",
                        winner ? "from-amber-bright to-amber" : "from-ember/70 to-amber/60",
                      )}
                      style={{ width: `${Math.max(4, score.overall * 10)}%` }}
                    />
                  </div>
                  <div className="mt-2.5 grid grid-cols-6 gap-1">
                    {CRITERIA.map((criterion) => (
                      <div key={criterion.key} className="text-center">
                        <p className="font-mono text-[0.45rem] uppercase tracking-[0.08em] text-faint">
                          {criterion.label}
                        </p>
                        <p className="mt-0.5 text-[0.6rem] text-cream/65">
                          {Number(score[criterion.key]).toFixed(0)}
                        </p>
                      </div>
                    ))}
                  </div>
                  {score.verdict ? (
                    <p className="pretty mt-2.5 border-t border-white/[0.06] pt-2 text-[0.64rem] leading-relaxed text-faint">
                      {score.verdict}
                    </p>
                  ) : null}
                </div>
              );
            })}
          </div>
        </div>
      ) : null}

      {outline ? (
        <div className="panel overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] px-5 py-3.5 sm:px-6">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[0.52rem] uppercase tracking-[0.14em] text-faint">
                ~{outline.estimated_runtime_minutes} min · {outline.beats.length} beats
              </span>
              {episode.outline_edited ? <Badge tone="gold">edited by you</Badge> : null}
            </div>
            <a
              href={episodeArtifact(episode.id, "outline", true)}
              className="flex items-center gap-1.5 rounded-lg border border-white/[0.08] px-2.5 py-1.5 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted transition hover:border-amber/25 hover:text-cream"
            >
              <Download className="size-3" />
              Download
            </a>
          </div>

          <div className="px-5 py-7 sm:px-8">
            <h2 className="display text-[2.1rem] leading-[1.02] text-cream sm:text-[2.5rem]">
              {outline.title}
            </h2>
            <p className="pretty mt-2 max-w-2xl text-[0.9rem] italic leading-relaxed text-muted">
              {outline.logline}
            </p>

            <div className="mt-6 grid gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-white/[0.07] bg-white/[0.015] p-4">
                <p className="eyebrow text-amber/70">The hook</p>
                <p className="pretty mt-2 text-[0.8rem] leading-relaxed text-cream/75">
                  {outline.hook}
                </p>
              </div>
              <div className="rounded-xl border border-white/[0.07] bg-white/[0.015] p-4">
                <p className="eyebrow text-amber/70">Cold open</p>
                <p className="pretty mt-2 text-[0.8rem] leading-relaxed text-cream/75">
                  {outline.cold_open}
                </p>
              </div>
            </div>

            <div className="mt-7">
              <p className="eyebrow mb-3">The spine</p>
              <ol className="space-y-0">
                {outline.beats.map((beat, index) => (
                  <li key={`${beat.index}-${beat.title}`} className="relative flex gap-4 pb-5 last:pb-0">
                    {index < outline.beats.length - 1 ? (
                      <span className="absolute left-[13px] top-7 h-full w-px bg-gradient-to-b from-amber/25 to-white/[0.05]" />
                    ) : null}
                    <span className="relative mt-0.5 grid size-[27px] shrink-0 place-items-center rounded-full border border-amber/30 bg-canvas font-mono text-[0.52rem] text-amber">
                      {String(beat.index).padStart(2, "0")}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-baseline gap-2">
                        <h4 className="display text-[1.12rem] leading-tight text-cream">
                          {beat.title}
                        </h4>
                        <span className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
                          ~{beat.approx_minutes ?? 2.5} min
                          {beat.purpose ? ` · ${beat.purpose}` : ""}
                        </span>
                      </div>
                      <p className="pretty mt-1 text-[0.76rem] leading-relaxed text-muted">
                        {beat.summary}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>

            <div className="mt-6 rounded-xl border border-amber/20 bg-[linear-gradient(135deg,rgba(233,184,114,0.07),rgba(201,122,82,0.03))] p-4">
              <p className="eyebrow text-amber/80">The cliffhanger</p>
              <p className="display mt-1.5 text-[1.25rem] leading-snug text-cream">
                {outline.cliffhanger}
              </p>
            </div>

            <div className="mt-5 grid gap-3 sm:grid-cols-2">
              <ThreadList label="Threads planted" threads={outline.threads_planted} tone="amber" />
              <ThreadList label="Threads resolved" threads={outline.threads_resolved} tone="sage" />
            </div>
          </div>
        </div>
      ) : (
        <div className="panel px-5 py-8 sm:px-8">
          <article className="manuscript">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {episode.outline_markdown}
            </ReactMarkdown>
          </article>
        </div>
      )}
    </div>
  );
}

function ThreadList({
  label,
  threads,
  tone,
}: {
  label: string;
  threads: string[];
  tone: "amber" | "sage";
}) {
  return (
    <div className="rounded-xl border border-white/[0.07] p-4">
      <p className="eyebrow">{label}</p>
      {threads.length ? (
        <ul className="mt-2 space-y-1.5">
          {threads.map((thread) => (
            <li key={thread} className="flex gap-2">
              <span
                className={cn(
                  "mt-[6px] size-1 shrink-0 rounded-full",
                  tone === "amber" ? "bg-amber/70" : "bg-sage/70",
                )}
              />
              <span className="pretty text-[0.68rem] leading-relaxed text-muted">
                {thread}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-2 text-[0.68rem] text-faint">None yet.</p>
      )}
    </div>
  );
}
