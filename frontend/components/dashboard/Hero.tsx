import { ArrowRight, Clock3, Headphones, Sparkles } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/Badge";
import { ScoreRing } from "@/components/ui/ScoreRing";
import { Waveform } from "@/components/ui/Waveform";
import { CoverArt } from "@/components/episodes/CoverArt";
import { mediaUrl } from "@/lib/api";
import { formatMinutes, formatNumber, pluralize, relativeTime } from "@/lib/format";
import { statusLabel, statusTone } from "@/lib/stages";
import type { EpisodeCard } from "@/lib/types";

const CTA: Record<string, string> = {
  awaiting_review: "Review the room",
  running: "Enter the room",
  queued: "Enter the room",
  interrupted: "Pick up the thread",
  completed: "Open the episode",
  rejected: "Open the episode",
  failed: "Open the episode",
  cancelled: "Open the episode",
};

export function Hero({ episode }: { episode: EpisodeCard | null }) {
  if (!episode) {
    return (
      <section className="relative mt-8 overflow-hidden rounded-[26px] border border-white/[0.08] bg-surface">
        <div className="pointer-events-none absolute -right-24 -top-32 size-[420px] rounded-full bg-amber/[0.07] blur-3xl animate-breathe" />
        <div className="pointer-events-none absolute -bottom-40 left-1/3 size-[420px] rounded-full bg-ember/[0.05] blur-3xl" />
        <div className="relative grid gap-10 p-8 sm:p-11 lg:grid-cols-[1.2fr_0.8fr] lg:p-14">
          <div>
            <p className="eyebrow text-amber/80">The room is open</p>
            <h2 className="display mt-4 max-w-xl text-[2.7rem] leading-[0.98] text-cream sm:text-[3.6rem]">
              Tonight&apos;s episode starts with a{" "}
              <em className="italic text-amber-bright">sentence.</em>
            </h2>
            <p className="pretty mt-5 max-w-lg text-[0.92rem] leading-relaxed text-muted">
              Choose a formula, write the brief, and nine specialist agents take it from
              outline to picture. You hold every gate.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link
                href="/new"
                className="inner-light inline-flex h-11 items-center gap-2.5 rounded-xl bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] px-5 text-[0.84rem] font-semibold text-ink shadow-[0_18px_40px_-20px_rgba(233,184,114,0.6)] transition hover:brightness-105"
              >
                <Sparkles className="size-4" />
                Start the first episode
              </Link>
              <Link
                href="/bibles"
                className="inline-flex h-11 items-center gap-2 rounded-xl border border-white/10 px-5 text-[0.82rem] text-muted transition hover:border-amber/25 hover:text-cream"
              >
                Read the bibles
                <ArrowRight className="size-3.5" />
              </Link>
            </div>
          </div>
          <div className="flex items-center justify-center">
            <div className="w-full max-w-sm rounded-2xl border border-white/[0.07] bg-black/25 p-6 backdrop-blur">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[0.52rem] uppercase tracking-[0.2em] text-faint">
                  Tonight&apos;s room
                </span>
                <span className="flex size-7 items-center justify-center rounded-full border border-amber/20 bg-amber/[0.06] text-amber">
                  <Headphones className="size-3.5" strokeWidth={1.6} />
                </span>
              </div>
              <Waveform flat bars={40} className="mt-5 h-12 opacity-70" />
              <div className="mt-4 space-y-2 border-t border-white/[0.06] pt-4">
                {[
                  "Series architect · world & season arc",
                  "Plotter · two candidate spines",
                  "Writer · continuity · engagement",
                  "Voice · Flux frames · Ken Burns cut",
                ].map((line, index) => (
                  <div key={line} className="flex items-center gap-2.5">
                    <span className="font-mono text-[0.48rem] tracking-[0.1em] text-faint/60">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <span className="text-[0.68rem] text-muted">{line}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>
    );
  }

  const cover = mediaUrl(episode.cover_url);
  const inRoom = ["queued", "running", "awaiting_review", "interrupted"].includes(
    episode.status,
  );
  const eyebrow = episode.status === "awaiting_review"
    ? "Waiting on the director"
    : inRoom
      ? "Now in the room"
      : episode.status === "completed"
        ? "Latest from canon"
        : "Most recent episode";

  return (
    <section className="relative mt-8 overflow-hidden rounded-[26px] border border-white/[0.08] bg-surface">
      {cover ? (
        <div className="absolute inset-0" aria-hidden="true">
          <img
            src={cover}
            alt=""
            className="h-full w-full scale-110 object-cover opacity-20 blur-[10px] animate-drift"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-canvas via-canvas/95 to-canvas/50" />
          <div className="absolute inset-0 bg-gradient-to-t from-canvas/85 via-transparent to-transparent" />
        </div>
      ) : (
        <>
          <div className="pointer-events-none absolute -right-24 -top-32 size-[420px] rounded-full bg-amber/[0.08] blur-3xl animate-breathe" />
          <div className="pointer-events-none absolute -bottom-44 left-1/3 size-[420px] rounded-full bg-ember/[0.05] blur-3xl" />
        </>
      )}

      <div className="relative grid gap-10 p-7 sm:p-10 xl:grid-cols-[1.45fr_0.55fr] xl:p-12">
        <div className="max-w-2xl">
          <div className="flex flex-wrap items-center gap-3">
            <Badge tone={statusTone(episode.status)}>{statusLabel(episode.status)}</Badge>
            <span className="font-mono text-[0.56rem] uppercase tracking-[0.18em] text-faint">
              {episode.series_title || episode.id}
              {episode.episode_number
                ? ` · EP ${String(episode.episode_number).padStart(2, "0")}`
                : ""}
              {episode.genre ? ` · ${episode.genre}` : ""}
              {episode.tone ? ` · ${episode.tone}` : ""}
            </span>
          </div>

          <p className="eyebrow mt-8 text-amber/80">{eyebrow}</p>
          <h2 className="display mt-3 balance text-[2.6rem] leading-[0.96] text-cream sm:text-[3.6rem]">
            {episode.title}
          </h2>
          <p className="pretty mt-5 max-w-xl text-[0.94rem] leading-relaxed text-cream/65">
            {episode.logline ||
              episode.brief?.goal ||
              "The room is reading the brief and finding the spine of the episode."}
          </p>

          <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3 font-mono text-[0.58rem] uppercase tracking-[0.14em] text-faint">
            {episode.duration_seconds ? (
              <span className="flex items-center gap-2">
                <Clock3 className="size-3 text-amber/60" />
                {formatMinutes(episode.duration_seconds)} of audio
              </span>
            ) : null}
            {episode.word_count ? (
              <span>{formatNumber(episode.word_count)} words</span>
            ) : null}
            {episode.score ? <span>{episode.score.toFixed(1)} / 10 critic score</span> : null}
            <span>Updated {relativeTime(episode.updated_at ?? episode.created_at)}</span>
          </div>

          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Link
              href={`/episodes/${episode.id}`}
              className="inner-light inline-flex h-11 items-center gap-2.5 rounded-xl bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] px-5 text-[0.84rem] font-semibold text-ink shadow-[0_18px_40px_-20px_rgba(233,184,114,0.6)] transition hover:brightness-105"
            >
              {CTA[episode.status] ?? "Open the room"}
              <ArrowRight className="size-4" />
            </Link>
            {episode.audio_url ? (
              <a
                href={mediaUrl(episode.audio_url)}
                target="_blank"
                rel="noreferrer"
                className="inline-flex h-11 items-center gap-2 rounded-xl border border-white/10 px-5 text-[0.82rem] text-muted transition hover:border-amber/25 hover:text-cream"
              >
                <Headphones className="size-4" />
                Listen
              </a>
            ) : null}
            <span className="font-mono text-[0.54rem] uppercase tracking-[0.16em] text-faint/70">
              {episode.gate
                ? `At the ${episode.gate} gate`
                : pluralize(
                    Number(episode.brief?.target_length_minutes ?? 15),
                    "minute",
                  )}
            </span>
          </div>
        </div>

        <div className="relative hidden items-center justify-center xl:flex">
          <div className="relative w-[228px] rotate-[2.2deg] rounded-2xl border border-white/[0.14] bg-black/60 p-2 shadow-[0_40px_80px_-30px_rgba(0,0,0,0.9)] backdrop-blur transition-transform duration-500 hover:rotate-0">
            <CoverArt
              src={cover}
              title={episode.title}
              seed={episode.id}
              className="aspect-[3/4] rounded-xl"
            />
            <div className="flex items-center justify-between px-1.5 pb-1.5 pt-2.5">
              <span className="font-mono text-[0.46rem] uppercase tracking-[0.18em] text-faint">
                Lullaroo original
              </span>
              <span className="font-mono text-[0.46rem] uppercase tracking-[0.18em] text-amber/70">
                {episode.stage || "in the room"}
              </span>
            </div>
          </div>
          {episode.score ? (
            <div className="absolute -bottom-3 -right-1 sm:right-2">
              <div className="rounded-full border border-white/10 bg-canvas/80 p-1.5 backdrop-blur">
                <ScoreRing score={episode.score} size={78} />
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
