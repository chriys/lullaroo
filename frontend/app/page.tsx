import { ArrowRight, ArrowUpRight, Plus } from "lucide-react";
import Link from "next/link";

import { ActiveProductions } from "@/components/dashboard/ActiveProductions";
import { BiblesStrip } from "@/components/dashboard/BiblesStrip";
import { Hero } from "@/components/dashboard/Hero";
import { Stats } from "@/components/dashboard/Stats";
import { EpisodeCard } from "@/components/episodes/EpisodeCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { SectionHeading } from "@/components/ui/SectionHeading";
import { api } from "@/lib/api";
import { formatLongDate } from "@/lib/format";
import type {
  BiblesResponse,
  EpisodeCard as EpisodeCardType,
  StudioConfig,
} from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function StudioPage() {
  const [episodesResult, biblesResult, configResult] = await Promise.allSettled([
    api.listEpisodes(100),
    api.bibles(),
    api.config(),
  ]);

  const episodes: EpisodeCardType[] =
    episodesResult.status === "fulfilled" ? episodesResult.value.episodes : [];
  const bibles: BiblesResponse | null =
    biblesResult.status === "fulfilled" ? biblesResult.value : null;
  const config: StudioConfig | null =
    configResult.status === "fulfilled" ? configResult.value : null;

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

          <BiblesStrip bibles={bibles} config={config} />
        </>
      )}
    </div>
  );
}
