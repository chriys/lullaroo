import { ArrowUpRight, Clock3, FileText } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/Badge";
import { mediaUrl } from "@/lib/api";
import { formatMinutes, formatNumber, relativeTime } from "@/lib/format";
import { statusLabel, statusTone } from "@/lib/stages";
import type { EpisodeCard as EpisodeCardType } from "@/lib/types";

import { CoverArt } from "./CoverArt";

export function EpisodeCard({ episode }: { episode: EpisodeCardType }) {
  const score = episode.score;
  const duration = formatMinutes(episode.duration_seconds);
  return (
    <Link
      href={`/episodes/${episode.id}`}
      className="panel panel-hover group block overflow-hidden"
    >
      <div className="relative aspect-[16/10]">
        <CoverArt
          src={mediaUrl(episode.cover_url)}
          title={episode.title}
          seed={episode.id}
          className="h-full w-full"
          imgClassName="group-hover:scale-[1.045]"
          overlay
        />
        <div className="absolute inset-x-0 top-0 flex items-start justify-between gap-2 p-3.5">
          <Badge tone={statusTone(episode.status)}>{statusLabel(episode.status)}</Badge>
          {score ? (
            <span className="rounded-full border border-amber/20 bg-black/45 px-2.5 py-1 font-mono text-[0.58rem] tracking-[0.08em] text-amber backdrop-blur">
              {score.toFixed(1)}
            </span>
          ) : null}
        </div>
        <div className="absolute inset-x-4 bottom-3 flex items-center justify-between">
          {episode.duration_seconds ? (
            <span className="flex items-center gap-1.5 font-mono text-[0.58rem] uppercase tracking-[0.14em] text-cream/70">
              <Clock3 className="size-3" />
              {duration}
            </span>
          ) : (
            <span />
          )}
          <span className="flex size-7 items-center justify-center rounded-full border border-white/15 bg-black/40 text-cream/70 opacity-0 backdrop-blur transition-all duration-300 group-hover:opacity-100">
            <ArrowUpRight className="size-3.5" />
          </span>
        </div>
      </div>

      <div className="p-5">
        <div className="flex items-center justify-between gap-3">
          <p className="eyebrow truncate text-amber/70">
            {episode.series_title || episode.genre || "Audio drama"}
            {episode.genre && episode.series_title ? (
              <span className="text-faint/50"> · {episode.genre}</span>
            ) : null}
          </p>
          <span className="shrink-0 font-mono text-[0.52rem] uppercase tracking-[0.12em] text-faint">
            {relativeTime(episode.updated_at ?? episode.created_at)}
          </span>
        </div>
        <h3 className="display mt-2 line-clamp-1 text-[1.45rem] leading-tight text-cream transition-colors group-hover:text-amber-bright">
          {episode.title}
        </h3>
        <p className="pretty mt-1.5 line-clamp-2 min-h-[2.5rem] text-[0.8rem] leading-relaxed text-muted">
          {episode.logline || episode.brief?.goal || "No logline yet — the room is still reading."}
        </p>
        <div className="mt-4 flex items-center justify-between border-t border-white/[0.06] pt-3.5">
          <span className="flex items-center gap-3 font-mono text-[0.54rem] uppercase tracking-[0.12em] text-faint">
            {episode.word_count ? (
              <span className="flex items-center gap-1.5">
                <FileText className="size-3" />
                {formatNumber(episode.word_count)} words
              </span>
            ) : (
              <span>{episode.stage || "In the room"}</span>
            )}
            {episode.also_in?.length ? (
              <span className="text-amber/80">also in {episode.also_in.join(", ")}</span>
            ) : null}
          </span>
          <span className="font-mono text-[0.52rem] uppercase tracking-[0.14em] text-faint/70">
            {episode.episode_number
              ? `EP ${String(episode.episode_number).padStart(2, "0")}`
              : episode.id}
          </span>
        </div>
      </div>
    </Link>
  );
}
