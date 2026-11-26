"use client";

import { Download, Film, ImageIcon, Play } from "lucide-react";

import { EmptyState } from "@/components/ui/EmptyState";
import { downloadUrl, mediaUrl } from "@/lib/api";
import { formatMinutes } from "@/lib/format";
import type { EpisodeSummary } from "@/lib/types";

const MOTION: Record<string, string> = {
  zoom_in: "Push in",
  zoom_out: "Pull out",
  pan_left: "Pan left",
  pan_right: "Pan right",
};

export function PictureView({ episode }: { episode: EpisodeSummary }) {
  const images = episode.images ?? [];
  const video = episode.video_url;

  if (!video && !images.length) {
    return (
      <EmptyState
        icon={Film}
        title="No frames yet."
        description="After narration, the animation composer designs a shot list, Flux renders the stills, and the cut is assembled with Ken Burns motion."
      />
    );
  }

  return (
    <div className="space-y-4">
      {video ? (
        <div className="panel overflow-hidden">
          <div className="relative bg-black">
            <video
              controls
              preload="metadata"
              poster={mediaUrl(episode.cover_url) ?? undefined}
              className="aspect-video w-full"
              src={mediaUrl(video) ?? video}
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.07] px-5 py-3.5">
            <div className="flex items-center gap-3">
              <span className="grid size-8 place-items-center rounded-lg border border-white/10 text-amber/70">
                <Play className="size-3.5" />
              </span>
              <div>
                <p className="text-[0.76rem] text-cream/85">Animated cut</p>
                <p className="font-mono text-[0.48rem] uppercase tracking-[0.12em] text-faint">
                  {formatMinutes(episode.audio_duration)} · {images.length} frames · Ken Burns
                </p>
              </div>
            </div>
            <a
              href={downloadUrl(video)}
              className="flex items-center gap-1.5 rounded-lg border border-white/[0.08] px-2.5 py-1.5 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted transition hover:border-amber/25 hover:text-cream"
            >
              <Download className="size-3" />
              MP4
            </a>
          </div>
        </div>
      ) : null}

      {images.length ? (
        <div>
          <div className="mb-3 flex items-end justify-between">
            <div>
              <p className="eyebrow text-amber/80">The shot list</p>
              <h3 className="display mt-1.5 text-[1.4rem] text-cream">
                {images.length} frames
              </h3>
            </div>
            <span className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
              Flux · 16:9
            </span>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {images.map((image) => (
              <figure
                key={`${image.id}-${image.title}`}
                className="group relative overflow-hidden rounded-xl border border-white/[0.07] bg-raised"
              >
                <img
                  src={mediaUrl(image.url)}
                  alt={image.title}
                  loading="lazy"
                  className="aspect-video w-full object-cover transition-transform duration-700 group-hover:scale-[1.04]"
                />
                <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent opacity-80" />
                <figcaption className="absolute inset-x-0 bottom-0 p-3.5">
                  <div className="flex items-end justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-[0.74rem] text-cream">{image.title}</p>
                      <p className="mt-0.5 font-mono text-[0.44rem] uppercase tracking-[0.12em] text-cream/50">
                        {MOTION[image.motion] ?? image.motion}
                      </p>
                    </div>
                    <span className="grid size-6 shrink-0 place-items-center rounded-full border border-white/15 bg-black/40 text-cream/60">
                      <ImageIcon className="size-2.5" />
                    </span>
                  </div>
                </figcaption>
                {image.prompt ? (
                  <div className="absolute inset-0 flex items-center bg-black/85 p-4 opacity-0 transition-opacity duration-300 group-hover:opacity-100">
                    <p className="line-clamp-6 text-[0.64rem] leading-relaxed text-cream/70">
                      {image.prompt}
                    </p>
                  </div>
                ) : null}
              </figure>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
