import type { Metadata } from "next";
import {
  ArrowLeft,
  ArrowRight,
  BookOpenText,
  Clapperboard,
  Mic2,
  Plus,
  Sparkles,
  Users,
} from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CoverArt } from "@/components/episodes/CoverArt";
import { CharacterEvolution } from "@/components/series/CharacterEvolution";
import { PronunciationLexicon } from "@/components/series/PronunciationLexicon";
import { SeriesEpisodes } from "@/components/series/SeriesEpisodes";
import { SeriesStatusActions } from "@/components/series/SeriesStatusActions";
import { SeriesTranslateAction } from "@/components/series/SeriesTranslateAction";
import { Badge } from "@/components/ui/Badge";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { ApiError, errorMessage, mediaUrl } from "@/lib/api";
import { api } from "@/lib/server-api";
import { pluralize, relativeTime } from "@/lib/format";
import type { EpisodeCard, SeriesDetail } from "@/lib/types";

export const dynamic = "force-dynamic";

type PageParams = Promise<{ id: string }>;

const STATUS_TONE = {
  active: "live",
  developing: "gold",
  archived: "neutral",
} as const;

export async function generateMetadata({
  params,
}: {
  params: PageParams;
}): Promise<Metadata> {
  try {
    const { id } = await params;
    const detail = await api.series(id);
    return {
      title: detail.series.title,
      description: detail.series.logline || detail.series.season_question,
    };
  } catch {
    return { title: "Series" };
  }
}

export default async function SeriesPage({ params }: { params: PageParams }) {
  const { id } = await params;
  let detail: SeriesDetail;
  let episodes: EpisodeCard[] = [];
  try {
    [detail, { episodes }] = await Promise.all([
      api.series(id),
      api.seriesEpisodes(id, 100),
    ]);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    return (
      <div className="mx-auto max-w-2xl pt-10">
        <ErrorPanel title="The series could not be reached" message={errorMessage(error)} />
      </div>
    );
  }

  const series = detail.series;
  const bible = detail.bible;
  const characters = detail.characters.characters;
  const cover = mediaUrl(series.cover_url);
  const activeEpisode = episodes.find((episode) =>
    ["awaiting_review", "running", "queued", "interrupted"].includes(episode.status),
  );

  return (
    <div className="pb-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/series"
          className="group flex items-center gap-1.5 font-mono text-[0.54rem] uppercase tracking-[0.16em] text-faint transition hover:text-cream"
        >
          <ArrowLeft className="size-3.5 transition-transform group-hover:-translate-x-0.5" />
          All series
        </Link>
        <span className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
          {series.slug} · updated {relativeTime(series.updated_at)}
        </span>
      </div>

      <section className="relative mt-4 overflow-hidden rounded-[26px] border border-white/[0.08] bg-surface">
        {cover ? (
          <div className="absolute inset-0" aria-hidden="true">
            <img
              src={cover}
              alt=""
              className="h-full w-full scale-110 object-cover opacity-20 blur-[10px] animate-drift"
            />
            <div className="absolute inset-0 bg-gradient-to-r from-canvas via-canvas/95 to-canvas/55" />
            <div className="absolute inset-0 bg-gradient-to-t from-canvas/90 via-transparent to-transparent" />
          </div>
        ) : (
          <div className="pointer-events-none absolute -right-24 -top-32 size-[460px] rounded-full bg-amber/[0.08] blur-3xl animate-breathe" />
        )}

        <div className="relative grid gap-7 p-5 sm:p-8 lg:grid-cols-[180px_minmax(0,1fr)] lg:p-10">
          <div className="w-[96px] sm:w-[130px] lg:w-full">
            <CoverArt
              src={cover}
              title={series.title}
              seed={series.id}
              className="aspect-[3/4] w-full rounded-xl border border-white/[0.12] shadow-[0_30px_60px_-30px_rgba(0,0,0,0.9)]"
            />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <Badge tone={STATUS_TONE[series.status]}>{series.status}</Badge>
              <span className="font-mono text-[0.52rem] uppercase tracking-[0.15em] text-faint">
                {series.engine_name}
              </span>
              <span className="h-3 w-px bg-white/10" />
              <span className="font-mono text-[0.52rem] uppercase tracking-[0.15em] text-faint">
                {series.format}
              </span>
              <span className="h-3 w-px bg-white/10" />
              <span className="font-mono text-[0.52rem] uppercase tracking-[0.15em] text-faint">
                {series.language === "fr" ? "Français" : "English"}
              </span>
              {series.translated_from ? (
                <Link
                  href={`/series/${series.translated_from}`}
                  className="font-mono text-[0.52rem] uppercase tracking-[0.15em] text-amber/70 underline-offset-2 hover:underline"
                >
                  Translated · see original
                </Link>
              ) : null}
            </div>
            <h1 className="display mt-3 max-w-3xl text-[2.5rem] leading-[0.95] text-cream sm:text-[3.8rem]">
              {series.title}
            </h1>
            <p className="pretty mt-3 max-w-2xl text-[0.9rem] leading-relaxed text-cream/65">
              {series.logline || bible.premise}
            </p>
            <p className="pretty mt-3 max-w-2xl text-[0.8rem] leading-relaxed text-muted">
              {series.season_question}
            </p>

            <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-2 font-mono text-[0.52rem] uppercase tracking-[0.13em] text-faint">
              <span>{pluralize(series.episode_count, "episode")}</span>
              <span>{series.completed_count} in canon</span>
              <span>{pluralize(series.cast_count, "voice")}</span>
              <span>{series.target_length_minutes} min episodes</span>
              <span>{series.audience}</span>
            </div>

            <div className="mt-7 flex flex-wrap gap-2.5">
              {series.status !== "archived" ? (
                <Link
                  href={`/new?series=${series.id}`}
                  className="inner-light inline-flex h-10 items-center gap-2 rounded-lg bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] px-4 text-[0.8rem] font-semibold text-ink shadow-[0_18px_40px_-20px_rgba(233,184,114,0.6)] transition hover:brightness-105"
                >
                  <Plus className="size-3.5" />
                  {series.episode_count ? "New episode" : "Start episode one"}
                </Link>
              ) : null}
              <Link
                href={`/series/${series.id}/bibles`}
                className="inline-flex h-10 items-center gap-2 rounded-lg border border-white/10 px-4 text-[0.78rem] text-muted transition hover:border-amber/25 hover:text-cream"
              >
                <BookOpenText className="size-3.5" />
                Edit the bibles
              </Link>
              {activeEpisode ? (
                <Link
                  href={`/episodes/${activeEpisode.id}`}
                  className="inline-flex h-10 items-center gap-2 rounded-lg border border-amber/20 bg-amber/[0.05] px-4 text-[0.78rem] text-amber transition hover:border-amber/40"
                >
                  <Clapperboard className="size-3.5" />
                  Enter the live room
                  <ArrowRight className="size-3" />
                </Link>
              ) : null}
              <SeriesTranslateAction series={series} />
              <SeriesStatusActions series={series} />
            </div>
          </div>
        </div>
      </section>

      <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Season" value={`${series.season_length} eps`} hint={series.release_cadence} />
        <StatCard label="Episodes made" value={String(series.episode_count)} hint={`${series.completed_count} in canon`} />
        <StatCard label="Cast" value={String(series.cast_count)} hint="voices in the bible" />
        <StatCard label="Episode length" value={`${series.target_length_minutes} min`} hint={series.rating} />
      </div>

      <div className="mt-8 grid gap-6 xl:grid-cols-[minmax(0,1fr)_390px]">
        <div className="space-y-6">
          <section className="panel p-5 sm:p-6">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="eyebrow text-amber/80">The season engine</p>
                <h2 className="display mt-1.5 text-[1.55rem] text-cream">
                  What every episode must do
                </h2>
              </div>
              <Sparkles className="size-4 text-amber/60" />
            </div>
            <p className="pretty mt-3 text-[0.82rem] leading-relaxed text-cream/70">
              {bible.episode_loop || series.episode_loop}
            </p>
            <div className="mt-5 space-y-3 border-t border-white/[0.07] pt-4">
              {series.season_arc.length ? (
                series.season_arc.map((beat, index) => (
                  <div key={`${index}-${beat.slice(0, 12)}`} className="flex gap-3">
                    <span className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full border border-amber/20 bg-amber/[0.04] font-mono text-[0.46rem] text-amber">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <p className="pretty pt-0.5 text-[0.76rem] leading-relaxed text-muted">
                      {beat}
                    </p>
                  </div>
                ))
              ) : (
                <p className="text-[0.76rem] text-faint">The arc is still being written.</p>
              )}
            </div>
          </section>

          <section className="panel p-5 sm:p-6">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="eyebrow text-amber/80">The cast</p>
                <h2 className="display mt-1.5 text-[1.55rem] text-cream">
                  {pluralize(characters.length, "voice")} in the room
                </h2>
              </div>
              <Users className="size-4 text-sage/60" />
            </div>
            {characters.length ? (
              <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
                {characters.map((character) => (
                  <div
                    key={character.id}
                    className="rounded-xl border border-white/[0.06] bg-black/20 p-3.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="text-[0.8rem] text-cream">{character.name}</p>
                        <p className="mt-0.5 font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">
                          {character.role} · {character.age}
                        </p>
                      </div>
                      <span className="flex items-center gap-1 font-mono text-[0.44rem] uppercase tracking-[0.1em] text-amber/70">
                        <Mic2 className="size-2.5" />
                        {character.voice.replaceAll("-", " ")}
                      </span>
                    </div>
                    <p className="pretty mt-2 line-clamp-2 text-[0.68rem] leading-relaxed text-muted">
                      {character.desire || character.archetype}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-3 text-[0.76rem] text-faint">
                No cast yet. The character keeper will build one when the first episode starts.
              </p>
            )}
          </section>

          <CharacterEvolution seriesId={series.id} />

          <PronunciationLexicon seriesId={series.id} />
        </div>

        <aside className="space-y-4">
          <div className="panel p-5">
            <p className="eyebrow">The promise</p>
            <p className="display mt-2 text-[1.3rem] leading-snug text-cream">
              {series.logline || series.premise}
            </p>
            <p className="mt-3 text-[0.7rem] leading-relaxed text-muted">{bible.premise}</p>
            {series.tropes.length ? (
              <div className="mt-4 flex flex-wrap gap-1.5 border-t border-white/[0.06] pt-3">
                {series.tropes.map((trope) => (
                  <span
                    key={trope}
                    className="rounded-full border border-amber/15 bg-amber/[0.04] px-2 py-0.5 font-mono text-[0.46rem] uppercase tracking-[0.08em] text-amber/70"
                  >
                    {trope}
                  </span>
                ))}
              </div>
            ) : null}
          </div>

          <div className="panel p-5">
            <p className="eyebrow">World rules</p>
            <ul className="mt-3 space-y-2">
              {series.world_rules.map((rule) => (
                <li key={rule} className="flex gap-2 text-[0.7rem] leading-relaxed text-muted">
                  <span className="mt-[6px] size-1 shrink-0 rounded-full bg-amber/60" />
                  <span>{rule}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="panel p-5">
            <p className="eyebrow">Production signature</p>
            <dl className="mt-3 space-y-3 text-[0.7rem] leading-relaxed">
              <div>
                <dt className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
                  Picture
                </dt>
                <dd className="mt-0.5 text-muted">{series.visual_signature}</dd>
              </div>
              <div>
                <dt className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
                  Sound
                </dt>
                <dd className="mt-0.5 text-muted">{series.voice_signature}</dd>
              </div>
              <div>
                <dt className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
                  Notes
                </dt>
                <dd className="mt-0.5 text-muted">{series.content_notes}</dd>
              </div>
            </dl>
          </div>
        </aside>
      </div>

      <SeriesEpisodes initial={episodes} seriesId={series.id} />
    </div>
  );
}

function StatCard({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint: string;
}) {
  return (
    <div className="panel p-4">
      <p className="font-mono text-[0.46rem] uppercase tracking-[0.14em] text-faint">{label}</p>
      <p className="display mt-1.5 text-[1.55rem] leading-none text-cream">{value}</p>
      <p className="mt-1 font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint/70">
        {hint}
      </p>
    </div>
  );
}
