import { ArrowRight, ArrowUpRight, Plus } from "lucide-react";
import Link from "next/link";

import { ActiveProductions } from "@/components/dashboard/ActiveProductions";
import { BiblesStrip } from "@/components/dashboard/BiblesStrip";
import { Hero } from "@/components/dashboard/Hero";
import { Stats } from "@/components/dashboard/Stats";
import { EpisodeCard } from "@/components/episodes/EpisodeCard";
import { SeriesCard } from "@/components/series/SeriesCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { SectionHeading } from "@/components/ui/SectionHeading";
import { api } from "@/lib/server-api";
import { formatLongDate } from "@/lib/format";
import type {
  BiblesResponse,
  EpisodeCard as EpisodeCardType,
  SeriesCard as SeriesCardType,
  StudioConfig,
} from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function StudioPage() {
  const [episodesResult, seriesResult, configResult] = await Promise.allSettled([
    api.listEpisodes(100),
    api.listSeries(),
    api.config(),
  ]);

  const episodes: EpisodeCardType[] =
    episodesResult.status === "fulfilled" ? episodesResult.value.episodes : [];
  const series: SeriesCardType[] =
    seriesResult.status === "fulfilled" ? seriesResult.value.series : [];
  const config: StudioConfig | null =
    configResult.status === "fulfilled" ? configResult.value : null;

  let bibles: BiblesResponse | null = null;
  try {
    bibles = await api.bibles(series[0]?.id);
  } catch {
    bibles = null;
  }

  const featured =
    episodes.find((episode) => episode.status === "awaiting_review") ??
    episodes.find((episode) => episode.status === "running") ??
    episodes.find((episode) => episode.status === "completed") ??
    episodes[0] ??
    null;

  const finished = episodes.filter((episode) => episode.status === "completed");
  const archive = (finished.length ? finished : episodes).slice(0, 6);

  return (
    <div>
      <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">{formatLongDate()} · Studio</p>
          <h1 className="display mt-3 text-[2.8rem] leading-[0.98] text-cream sm:text-[3.4rem]">
            The room is <em className="italic text-amber-bright">warm.</em>
          </h1>
          <p className="pretty mt-3 max-w-xl text-[0.88rem] leading-relaxed text-muted">
            A multi-agent audio drama line, gated at every turn. Brief an episode, hold
            the line, ship to canon.
          </p>
        </div>
        <Link
          href="/new"
          className="inner-light inline-flex h-11 shrink-0 items-center justify-center gap-2.5 self-start rounded-xl bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] px-5 text-[0.84rem] font-semibold text-ink shadow-[0_18px_40px_-20px_rgba(233,184,114,0.6)] transition hover:brightness-105 sm:self-auto"
        >
          <Plus className="size-4" strokeWidth={2.5} />
          New episode
        </Link>
      </div>

      {episodesResult.status === "rejected" ? (
        <div className="mt-8">
          <ErrorPanel
            title="The studio engine is offline"
            message={
              episodesResult.reason instanceof Error
                ? episodesResult.reason.message
                : undefined
            }
          />
        </div>
      ) : (
        <>
          <Hero episode={featured} />
          <Stats episodes={episodes} />

          <section className="mt-12">
            <SectionHeading
              eyebrow="The worlds"
              title="Series in the room"
              description="Every world carries its own canon, cast, season question and genre engine."
              action={
                <div className="flex items-center gap-3">
                  <Link
                    href="/series/new"
                    className="flex items-center gap-1.5 rounded-lg border border-amber/20 bg-amber/[0.04] px-3 py-2 text-[0.72rem] text-amber transition hover:border-amber/40"
                  >
                    <Plus className="size-3.5" />
                    New series
                  </Link>
                  <Link
                    href="/series"
                    className="group flex items-center gap-2 text-[0.76rem] text-muted transition hover:text-cream"
                  >
                    All series
                    <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" />
                  </Link>
                </div>
              }
            />
            {series.length ? (
              <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
                {series.slice(0, 3).map((item) => (
                  <SeriesCard key={item.id} series={item} />
                ))}
              </div>
            ) : (
              <EmptyState
                icon={ArrowUpRight}
                title="No worlds yet."
                description="Choose a genre engine, generate a concept and greenlight the first series."
                action={
                  <Link
                    href="/series/new"
                    className="inner-light inline-flex h-10 items-center gap-2 rounded-lg bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] px-4 text-[0.78rem] font-semibold text-ink"
                  >
                    Create a series
                  </Link>
                }
              />
            )}
          </section>

          <ActiveProductions initial={episodes} />

          <section className="mt-12">
            <SectionHeading
              eyebrow={finished.length ? "The canon" : "Recent work"}
              title={finished.length ? "From canon" : "The first episodes"}
              description={
                finished.length
                  ? "Finished episodes, packaged and remembered."
                  : "Everything the room has made so far."
              }
              action={
                <Link
                  href="/archive"
                  className="group flex items-center gap-2 text-[0.76rem] text-muted transition hover:text-cream"
                >
                  Open the archive
                  <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" />
                </Link>
              }
            />
            {archive.length ? (
              <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
                {archive.map((episode) => (
                  <EpisodeCard key={episode.id} episode={episode} />
                ))}
              </div>
            ) : (
              <EmptyState
                icon={ArrowUpRight}
                title="Nothing in the archive yet."
                description="The first episode starts with a formula and a sentence. The room does the rest."
              />
            )}
          </section>

          <BiblesStrip bibles={bibles} config={config} seriesId={series[0]?.id} />
        </>
      )}
    </div>
  );
}
