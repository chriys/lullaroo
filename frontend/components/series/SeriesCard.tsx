import { ArrowUpRight, Mic2, Sparkles } from "lucide-react";
import Link from "next/link";

import { CoverArt } from "@/components/episodes/CoverArt";
import { Badge } from "@/components/ui/Badge";
import { mediaUrl } from "@/lib/api";
import { cn, pluralize } from "@/lib/format";
import type { SeriesCard as SeriesCardType } from "@/lib/types";

const STATUS_TONE = {
  active: "live",
  developing: "gold",
  archived: "neutral",
} as const;

export function SeriesCard({
  series,
  featured = false,
}: {
  series: SeriesCardType;
  featured?: boolean;
}) {
  return (
    <Link
      href={`/series/${series.id}`}
      className={cn(
        "panel panel-hover group relative overflow-hidden",
        featured ? "block" : "block",
      )}
    >
      <div className={cn("relative", featured ? "aspect-[16/9]" : "aspect-[16/10]")}>
        <CoverArt
          src={mediaUrl(series.cover_url)}
          title={series.title}
          seed={series.id}
          className="h-full w-full"
          imgClassName="group-hover:scale-[1.04]"
          overlay
        />
        <div className="absolute inset-x-0 top-0 flex items-start justify-between gap-2 p-4">
          <Badge tone={STATUS_TONE[series.status]}>{series.status}</Badge>
          <span className="rounded-full border border-white/15 bg-black/40 px-2.5 py-1 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-cream/70 backdrop-blur">
            {series.engine_name}
          </span>
        </div>
        <div className="absolute inset-x-4 bottom-4">
          <p className="font-mono text-[0.48rem] uppercase tracking-[0.18em] text-amber/80">
            {series.genre || "Audio drama"}
            {series.language === "fr" ? " · Français" : ""}
          </p>
          <h3 className="display mt-1.5 text-[1.9rem] leading-[0.98] text-cream">
            {series.title}
          </h3>
        </div>
      </div>

      <div className="p-5">
        <p className="pretty line-clamp-2 min-h-[2.6rem] text-[0.8rem] leading-relaxed text-cream/65">
          {series.logline || series.season_question || "A world still being written."}
        </p>
        <div className="mt-4 grid grid-cols-3 gap-2 border-t border-white/[0.06] pt-3.5">
          <Stat label="Episodes" value={String(series.episode_count)} />
          <Stat label="In canon" value={String(series.completed_count)} />
          <Stat label="Cast" value={String(series.cast_count)} />
        </div>
        <div className="mt-3 flex items-center justify-between">
          <span className="flex items-center gap-2 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-faint">
            <Sparkles className="size-3 text-amber/60" />
            {pluralize(series.season_length, "episode")} season · {series.target_length_minutes} min
          </span>
          <span className="flex size-7 items-center justify-center rounded-full border border-white/15 bg-black/30 text-cream/70 opacity-0 backdrop-blur transition group-hover:opacity-100">
            <ArrowUpRight className="size-3.5" />
          </span>
        </div>
      </div>
    </Link>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="font-mono text-[0.44rem] uppercase tracking-[0.12em] text-faint">
        {label}
      </p>
      <p className="mt-0.5 text-[0.9rem] text-cream/85">{value}</p>
    </div>
  );
}

export function SeriesMiniCard({ series }: { series: SeriesCardType }) {
  return (
    <Link
      href={`/series/${series.id}`}
      className="panel panel-hover group flex items-center gap-4 p-4"
    >
      <div className="w-14 shrink-0">
        <CoverArt
          src={mediaUrl(series.cover_url)}
          title={series.title}
          seed={series.id}
          className="aspect-square rounded-lg border border-white/10"
        />
      </div>
      <div className="min-w-0 flex-1">
        <p className="eyebrow truncate text-amber/70">{series.engine_name}</p>
        <p className="display mt-0.5 truncate text-[1.12rem] text-cream">{series.title}</p>
        <p className="mt-0.5 flex items-center gap-1.5 font-mono text-[0.46rem] uppercase tracking-[0.1em] text-faint">
          <Mic2 className="size-2.5" />
          {pluralize(series.episode_count, "episode")} · {series.status}
        </p>
      </div>
      <ArrowUpRight className="size-4 shrink-0 text-faint transition group-hover:text-amber" />
    </Link>
  );
}
