"use client";

import { LibraryBig, Search, X } from "lucide-react";
import { useMemo, useState } from "react";

import { EpisodeCard } from "@/components/episodes/EpisodeCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { useLiveEpisodes } from "@/hooks/useLiveEpisodes";
import { cn, pluralize } from "@/lib/format";
import type {
  EpisodeCard as EpisodeCardType,
  EpisodeStatus,
  SeriesCard,
} from "@/lib/types";

type Filter = "all" | "awaiting" | "active" | "canon" | "closed";

const FILTERS: Array<{ id: Filter; label: string }> = [
  { id: "all", label: "Everything" },
  { id: "awaiting", label: "Needs you" },
  { id: "active", label: "In production" },
  { id: "canon", label: "In canon" },
  { id: "closed", label: "Closed" },
];

const GROUPS: Record<Filter, EpisodeStatus[]> = {
  all: [],
  awaiting: ["awaiting_review"],
  active: ["running", "queued", "interrupted"],
  canon: ["completed"],
  closed: ["rejected", "cancelled", "failed"],
};

export function ArchiveView({
  initial,
  offline: initiallyOffline,
  seriesOptions = [],
}: {
  initial: EpisodeCardType[];
  offline: boolean;
  seriesOptions?: SeriesCard[];
}) {
  const { episodes, offline } = useLiveEpisodes(initial, 7_000);
  const [filter, setFilter] = useState<Filter>("all");
  const [seriesId, setSeriesId] = useState("");
  const [query, setQuery] = useState("");

  const counts = useMemo(() => {
    const base: Record<Filter, number> = {
      all: episodes.length,
      awaiting: 0,
      active: 0,
      canon: 0,
      closed: 0,
    };
    for (const episode of episodes) {
      for (const key of ["awaiting", "active", "canon", "closed"] as Filter[]) {
        if (GROUPS[key].includes(episode.status)) base[key] += 1;
      }
    }
    return base;
  }, [episodes]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return episodes.filter((episode) => {
      if (seriesId && episode.series_id !== seriesId) return false;
      if (filter !== "all" && !GROUPS[filter].includes(episode.status)) return false;
      if (!needle) return true;
      return [
        episode.title,
        episode.logline,
        episode.genre,
        episode.tone,
        episode.id,
        episode.series_title,
        episode.brief?.goal,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(needle);
    });
  }, [episodes, filter, query, seriesId]);

  const unavailable = episodes.length === 0 && (offline || initiallyOffline);

  return (
    <div className="pb-4">
      <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow text-amber/80">The archive</p>
          <h1 className="display mt-3 text-[2.8rem] leading-[0.98] text-cream sm:text-[3.3rem]">
            The whole <em className="italic text-amber-bright">shelf.</em>
          </h1>
          <p className="pretty mt-3 max-w-xl text-[0.86rem] leading-relaxed text-muted">
            {pluralize(episodes.length, "episode")} on the shelf ·{" "}
            {counts.awaiting ? `${counts.awaiting} waiting on you` : "nothing waiting on you"} ·{" "}
            {counts.canon} in canon.
          </p>
        </div>
        <span
          className={cn(
            "flex items-center gap-2 self-start rounded-full border px-3 py-1.5 font-mono text-[0.52rem] uppercase tracking-[0.16em]",
            offline ? "border-rose/25 text-rose" : "border-white/10 text-faint",
          )}
        >
          <span
            className={cn("size-1.5 rounded-full", offline ? "bg-rose" : "bg-sage animate-pulse")}
          />
          {offline ? "Reconnecting" : "Live archive"}
        </span>
      </div>

      {unavailable ? (
        <div className="mt-8">
          <ErrorPanel title="The archive is out of reach" />
        </div>
      ) : (
        <>
          <div className="mt-8 flex flex-col gap-3 rounded-2xl border border-white/[0.07] bg-white/[0.018] p-2.5 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
              {FILTERS.map((item) => {
                const active = filter === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => setFilter(item.id)}
                    className={cn(
                      "flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 text-[0.72rem] transition",
                      active
                        ? "bg-white/[0.07] text-cream"
                        : "text-faint hover:bg-white/[0.03] hover:text-muted",
                    )}
                  >
                    {item.label}
                    <span
                      className={cn(
                        "rounded-full border px-1.5 py-px font-mono text-[0.42rem]",
                        active ? "border-amber/25 text-amber/80" : "border-white/10 text-faint/70",
                      )}
                    >
                      {counts[item.id]}
                    </span>
                  </button>
                );
              })}
            </div>
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
              {seriesOptions.length > 1 ? (
                <div className="relative sm:w-52">
                  <select
                    value={seriesId}
                    onChange={(event) => setSeriesId(event.target.value)}
                    aria-label="Filter by series"
                    className="h-9 w-full appearance-none rounded-lg border border-white/[0.08] bg-black/25 px-3 pr-8 text-[0.72rem] text-cream outline-none transition focus:border-amber/35"
                  >
                    <option value="">All series</option>
                    {seriesOptions.map((series) => (
                      <option key={series.id} value={series.id}>
                        {series.title}
                      </option>
                    ))}
                  </select>
                  <span className="pointer-events-none absolute right-3 top-1/2 size-1.5 -translate-y-1/2 rotate-45 border-b border-r border-faint" />
                </div>
              ) : null}
              <div className="relative sm:w-64">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-faint" />
                <input
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Search the shelf…"
                  className="h-9 w-full rounded-lg border border-white/[0.08] bg-black/25 pl-9 pr-8 text-[0.76rem] text-cream outline-none transition placeholder:text-faint/70 focus:border-amber/35"
                />
                {query ? (
                  <button
                    onClick={() => setQuery("")}
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-faint hover:text-cream"
                    aria-label="Clear search"
                  >
                    <X className="size-3" />
                  </button>
                ) : null}
              </div>
            </div>
          </div>

          <div className="mb-4 mt-5 flex items-center justify-between font-mono text-[0.52rem] uppercase tracking-[0.14em] text-faint">
            <span>
              {filtered.length === episodes.length
                ? pluralize(filtered.length, "episode")
                : `${filtered.length} of ${episodes.length}`}
            </span>
            {filter !== "all" || seriesId ? (
              <button
                onClick={() => {
                  setFilter("all");
                  setSeriesId("");
                }}
                className="text-amber/70 transition hover:text-amber"
              >
                Clear filter
              </button>
            ) : null}
          </div>

          {filtered.length ? (
            <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
              {filtered.map((episode) => (
                <EpisodeCard key={episode.id} episode={episode} />
              ))}
            </div>
          ) : (
            <EmptyState
              icon={LibraryBig}
              title={query ? "No episode matches that." : "Nothing on this shelf yet."}
              description={
                query
                  ? "Try a different title, genre or fragment of the logline."
                  : "Episodes appear here the moment they are briefed. The first one starts with a sentence."
              }
            />
          )}
        </>
      )}
    </div>
  );
}
