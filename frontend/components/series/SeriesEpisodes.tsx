"use client";

import { Clapperboard, Plus } from "lucide-react";
import Link from "next/link";

import { EpisodeCard } from "@/components/episodes/EpisodeCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { useLiveEpisodes } from "@/hooks/useLiveEpisodes";
import { cn, pluralize } from "@/lib/format";
import type { EpisodeCard as EpisodeCardType } from "@/lib/types";

export function SeriesEpisodes({
  initial,
  seriesId,
}: {
  initial: EpisodeCardType[];
  seriesId: string;
}) {
  const { episodes, offline } = useLiveEpisodes(initial, 6_000, seriesId);

  return (
    <section className="mt-10">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow text-amber/80">The run</p>
          <h2 className="display mt-2 text-[1.9rem] leading-tight text-cream">
            Episodes in this world
          </h2>
          <p className="mt-1 text-[0.78rem] text-muted">
            {pluralize(episodes.length, "episode")} ·{" "}
            {episodes.filter((episode) => episode.status === "completed").length} in canon
          </p>
        </div>
        <span
          className={cn(
            "flex items-center gap-2 rounded-full border px-2.5 py-1 font-mono text-[0.48rem] uppercase tracking-[0.14em]",
            offline ? "border-rose/20 text-rose" : "border-sage/20 text-sage",
          )}
        >
          <span
            className={cn("size-1.5 rounded-full", offline ? "bg-rose" : "bg-sage animate-pulse")}
          />
          {offline ? "Reconnecting" : "Live room"}
        </span>
      </div>

      {episodes.length ? (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {episodes.map((episode) => (
            <EpisodeCard key={episode.id} episode={episode} />
          ))}
        </div>
      ) : (
        <EmptyState
          icon={Clapperboard}
          title="The first episode is waiting."
          description="The series is greenlit. Brief the room and the first episode starts here."
          action={
            <Link
              href={`/new?series=${seriesId}`}
              className="inner-light inline-flex h-10 items-center gap-2 rounded-lg bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] px-4 text-[0.78rem] font-semibold text-ink"
            >
              <Plus className="size-3.5" />
              Start episode one
            </Link>
          }
        />
      )}
    </section>
  );
}
