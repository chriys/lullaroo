"use client";

import { ArrowUpRight, Radio } from "lucide-react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";

import { CoverArt } from "@/components/episodes/CoverArt";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { SectionHeading } from "@/components/ui/SectionHeading";
import { useLiveEpisodes } from "@/hooks/useLiveEpisodes";
import { mediaUrl } from "@/lib/api";
import { cn, relativeTime } from "@/lib/format";
import {
  STAGES,
  currentStageIndex,
  gateLabel,
  stageDescription,
  statusLabel,
  statusTone,
} from "@/lib/stages";
import type { EpisodeCard } from "@/lib/types";

const ACTIVE = ["queued", "running", "awaiting_review", "interrupted"];

export function ActiveProductions({ initial }: { initial: EpisodeCard[] }) {
  const { episodes, offline } = useLiveEpisodes(initial);
  const active = episodes.filter((episode) => ACTIVE.includes(episode.status));

  return (
    <section className="mt-12">
      <SectionHeading
        eyebrow="The production line"
        title="In the room"
        description="Every episode on the floor, from brief to final cut. Status refreshes live."
        action={
          <span
            className={cn(
              "flex items-center gap-2 rounded-full border px-3 py-1.5 font-mono text-[0.54rem] uppercase tracking-[0.16em]",
              offline
                ? "border-rose/25 text-rose"
                : "border-white/10 text-faint",
            )}
          >
            <span
              className={cn(
                "size-1.5 rounded-full",
                offline ? "bg-rose" : "bg-sage animate-pulse",
              )}
            />
            {offline ? "Reconnecting" : "Live"}
          </span>
        }
      />

      {active.length === 0 ? (
        <EmptyState
          icon={Radio}
          title="The room is quiet."
          description="No episode is on the floor. Start a brief and the first agent clocks in within seconds."
          action={
            <Link
              href="/new"
              className="inline-flex h-9 items-center gap-2 rounded-lg border border-amber/25 bg-amber/[0.07] px-4 text-[0.78rem] text-amber transition hover:bg-amber/[0.12]"
            >
              Start an episode
              <ArrowUpRight className="size-3.5" />
            </Link>
          }
          compact
        />
      ) : (
        <div className="flex flex-col gap-2.5">
          <AnimatePresence initial={false}>
            {active.map((episode) => (
              <motion.div
                key={episode.id}
                layout
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.25 }}
              >
                <ActiveRow episode={episode} />
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
      )}
    </section>
  );
}

function ActiveRow({ episode }: { episode: EpisodeCard }) {
  const index = currentStageIndex(episode.stage, episode.status, episode.gate);
  const pct = Math.min(100, Math.round((index / STAGES.length) * 100));
  const awaiting = episode.status === "awaiting_review";
  const stage = STAGES[Math.min(index, STAGES.length - 1)];
  const description = awaiting && episode.gate
    ? `Holding at the ${gateLabel(episode.gate).toLowerCase()}. Your move.`
    : stageDescription(episode.stage);

  return (
    <Link
      href={`/episodes/${episode.id}`}
      className={cn(
        "group relative flex items-center gap-4 overflow-hidden rounded-2xl border bg-white/[0.018] p-4 transition-all duration-300 hover:bg-white/[0.035] sm:gap-5 sm:p-5",
        awaiting
          ? "border-amber/25 hover:border-amber/40"
          : "border-white/[0.07] hover:border-amber/20",
      )}
    >
      {awaiting ? (
        <span className="absolute inset-y-0 left-0 w-[2px] bg-gradient-to-b from-amber-bright via-amber to-ember" />
      ) : null}
      <CoverArt
        src={mediaUrl(episode.cover_url)}
        title={episode.title}
        seed={episode.id}
        className="size-16 shrink-0 rounded-xl sm:size-[74px]"
      />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2.5">
          <Badge tone={statusTone(episode.status)}>{statusLabel(episode.status)}</Badge>
          <span className="font-mono text-[0.52rem] uppercase tracking-[0.14em] text-faint/70">
            {episode.id} · {relativeTime(episode.updated_at ?? episode.created_at)}
          </span>
        </div>
        <h3 className="display mt-1.5 truncate text-[1.18rem] leading-tight text-cream">
          {episode.title}
        </h3>
        <p className="truncate text-[0.72rem] text-muted">{description}</p>
        <div className="mt-2.5 flex items-center gap-3">
          <div className="h-[3px] w-full max-w-[280px] overflow-hidden rounded-full bg-white/[0.07]">
            <div
              className={cn(
                "h-full rounded-full bg-gradient-to-r transition-all duration-700",
                awaiting ? "from-amber-bright to-amber" : "from-amber/70 to-ember/70",
              )}
              style={{ width: `${Math.max(6, pct)}%` }}
            />
          </div>
          <span className="shrink-0 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-faint">
            {stage?.short ?? "Brief"} · {index}/{STAGES.length}
          </span>
        </div>
      </div>
      <div className="hidden shrink-0 flex-col items-end gap-2 sm:flex">
        <span className="flex size-8 items-center justify-center rounded-full border border-white/10 text-muted transition-all duration-300 group-hover:border-amber/30 group-hover:bg-amber/[0.06] group-hover:text-amber">
          <ArrowUpRight className="size-4" />
        </span>
        {awaiting ? (
          <span className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-amber/80">
            Review now
          </span>
        ) : null}
      </div>
    </Link>
  );
}
