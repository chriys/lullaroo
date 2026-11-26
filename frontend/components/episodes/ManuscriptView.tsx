"use client";

import { Download, FileText, PenLine, Sparkles } from "lucide-react";
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { EmptyState } from "@/components/ui/EmptyState";
import { episodeArtifact } from "@/lib/api";
import { cn, formatMinutes, formatNumber } from "@/lib/format";
import type { EpisodeSummary } from "@/lib/types";

export function ManuscriptView({ episode }: { episode: EpisodeSummary }) {
  const [draft, setDraft] = useState(false);
  const hasDraft = Boolean(episode.raw_script) && episode.raw_script !== episode.script;
  const content = draft && hasDraft ? episode.raw_script : episode.script;

  if (!content) {
    return (
      <EmptyState
        icon={PenLine}
        title="The page is still blank."
        description="The writer clocks in after the outline clears its gate. The script will appear here the moment the first draft lands."
        action={
          episode.status === "running" ? (
            <span className="flex items-center gap-2 font-mono text-[0.56rem] uppercase tracking-[0.16em] text-amber/70">
              <span className="size-1.5 animate-pulse rounded-full bg-amber" />
              {episode.stage || "waiting"}
            </span>
          ) : undefined
        }
      />
    );
  }

  return (
    <div className="panel overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] px-5 py-3.5 sm:px-6">
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1.5 font-mono text-[0.52rem] uppercase tracking-[0.14em] text-faint">
            <FileText className="size-3 text-amber/60" />
            {formatNumber(episode.word_count ?? content.split(/\s+/).length)} words
          </span>
          <span className="h-3 w-px bg-white/10" />
          <span className="font-mono text-[0.52rem] uppercase tracking-[0.14em] text-faint">
            ≈ {formatMinutes((episode.word_count ?? 0) / 2.5 || episode.duration_seconds)}
          </span>
          {episode.qc?.overall ? (
            <>
              <span className="h-3 w-px bg-white/10" />
              <span className="flex items-center gap-1.5 font-mono text-[0.52rem] uppercase tracking-[0.14em] text-amber/70">
                <Sparkles className="size-3" />
                {episode.qc.overall.toFixed(1)} / 10
              </span>
            </>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          {hasDraft ? (
            <div className="flex rounded-lg border border-white/[0.08] bg-black/25 p-0.5">
              {[
                { id: false, label: "Polished" },
                { id: true, label: "First draft" },
              ].map((option) => (
                <button
                  key={option.label}
                  onClick={() => setDraft(option.id)}
                  className={cn(
                    "rounded-md px-2.5 py-1.5 font-mono text-[0.5rem] uppercase tracking-[0.12em] transition",
                    draft === option.id
                      ? "bg-white/[0.08] text-cream"
                      : "text-faint hover:text-muted",
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
          ) : null}
          <a
            href={episodeArtifact(episode.id, "polished-script", true)}
            className="flex items-center gap-1.5 rounded-lg border border-white/[0.08] px-2.5 py-1.5 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted transition hover:border-amber/25 hover:text-cream"
          >
            <Download className="size-3" />
            Download
          </a>
        </div>
      </div>

      <article className="manuscript px-5 py-8 sm:px-10 sm:py-10 lg:px-14">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
      </article>

      <div className="flex items-center justify-between border-t border-white/[0.06] px-5 py-3 sm:px-6">
        <span className="font-mono text-[0.48rem] uppercase tracking-[0.16em] text-faint/60">
          {draft ? "First draft · before continuity & polish" : "Approved manuscript"}
        </span>
        <span className="font-mono text-[0.48rem] uppercase tracking-[0.16em] text-faint/60">
          Written for the ear
        </span>
      </div>
    </div>
  );
}
