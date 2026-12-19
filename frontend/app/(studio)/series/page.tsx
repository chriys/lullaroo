import type { Metadata } from "next";
import { Layers3, Plus, Sparkles } from "lucide-react";
import Link from "next/link";

import { SeriesCard } from "@/components/series/SeriesCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { api } from "@/lib/server-api";
import type { SeriesCard as SeriesCardType } from "@/lib/types";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Series",
  description: "Every world in the room — genre engines, canon and episodes.",
};

export default async function SeriesIndexPage() {
  let series: SeriesCardType[] = [];
  let offline = false;
  try {
    const result = await api.listSeries();
    series = result.series;
  } catch {
    offline = true;
  }

  const active = series.filter((item) => item.status === "active");
  const episodes = series.reduce((total, item) => total + item.episode_count, 0);
  const inCanon = series.reduce((total, item) => total + item.completed_count, 0);

  return (
    <div className="pb-6">
      <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow text-amber/80">The shelf of worlds</p>
          <h1 className="display mt-3 max-w-3xl text-[2.8rem] leading-[0.98] text-cream sm:text-[3.5rem]">
            Every series is a <em className="italic text-amber-bright">world.</em>
          </h1>
          <p className="pretty mt-3 max-w-2xl text-[0.88rem] leading-relaxed text-muted">
            Pick a genre engine, greenlight a season, then let the room make the episodes.
            Canon, cast and history stay scoped to each world.
          </p>
        </div>
        <Link
          href="/series/new"
          className="inner-light inline-flex h-11 shrink-0 items-center justify-center gap-2.5 self-start rounded-xl bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] px-5 text-[0.84rem] font-semibold text-ink shadow-[0_18px_40px_-20px_rgba(233,184,114,0.6)] transition hover:brightness-105 sm:self-auto"
        >
          <Plus className="size-4" strokeWidth={2.5} />
          Create a series
        </Link>
      </div>

      {!offline && series.length ? (
        <div className="mt-8 grid gap-3 rounded-2xl border border-white/[0.07] bg-white/[0.018] p-4 sm:grid-cols-3">
          <Metric label="Living worlds" value={String(active.length)} />
          <Metric label="Episodes made" value={String(episodes)} />
          <Metric label="In canon" value={String(inCanon)} />
        </div>
      ) : null}

      {offline ? (
        <div className="mt-8">
          <ErrorPanel
            title="The shelf is out of reach"
            message="Start the FastAPI studio on port 8000, then reload."
          />
        </div>
      ) : series.length ? (
        <div className="mt-8 grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {series.map((item) => (
            <SeriesCard key={item.id} series={item} />
          ))}
        </div>
      ) : (
        <div className="mt-8">
          <EmptyState
            icon={Layers3}
            title="No series yet."
            description="Choose a genre engine, generate three concepts, and greenlight the world you want to live in."
            action={
              <Link
                href="/series/new"
                className="inner-light inline-flex h-11 items-center gap-2 rounded-xl bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] px-5 text-[0.84rem] font-semibold text-ink"
              >
                <Sparkles className="size-4" />
                Create the first series
              </Link>
            }
          />
        </div>
      )}

      {!offline && series.length ? (
        <p className="mt-6 flex items-start gap-2 font-mono text-[0.5rem] uppercase leading-relaxed tracking-[0.14em] text-faint/60">
          <Sparkles className="mt-0.5 size-3 shrink-0 text-amber/50" />
          Genre engines are curated hypotheses. The room still has to earn the hook, the
          chemistry and the cliffhanger.
        </p>
      ) : null}
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="px-2 py-1">
      <p className="font-mono text-[0.48rem] uppercase tracking-[0.14em] text-faint">{label}</p>
      <p className="display mt-1 text-[1.7rem] leading-none text-cream">{value}</p>
    </div>
  );
}
