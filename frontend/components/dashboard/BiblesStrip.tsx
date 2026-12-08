import { ArrowUpRight, BookOpenText, Cpu, Users } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/Badge";
import { pluralize } from "@/lib/format";
import type { BiblesResponse, StudioConfig } from "@/lib/types";

export function BiblesStrip({
  bibles,
  config,
  seriesId,
}: {
  bibles: BiblesResponse | null;
  config: StudioConfig | null;
  seriesId?: string;
}) {
  if (!bibles && !config) return null;
  const series = bibles?.series;
  const characters = bibles?.characters?.characters ?? [];
  const biblesHref = seriesId ? `/series/${seriesId}/bibles` : "/series";

  return (
    <section className="mt-12">
      <div className="mb-5 flex items-end justify-between">
        <div>
          <p className="eyebrow mb-2.5 text-amber/80">The canon</p>
          <h2 className="display text-[1.9rem] leading-tight text-cream">
            Memory between episodes
          </h2>
        </div>
        <Link
          href={biblesHref}
          className="group flex items-center gap-2 text-[0.76rem] text-muted transition hover:text-cream"
        >
          Open the bibles
          <ArrowUpRight className="size-3.5 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
        </Link>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {series ? (
          <Link href={biblesHref} className="panel panel-hover group p-5">
            <div className="flex items-start justify-between">
              <span className="grid size-9 place-items-center rounded-lg border border-amber/15 bg-amber/[0.05] text-amber">
                <BookOpenText className="size-4" strokeWidth={1.6} />
              </span>
              <ArrowUpRight className="size-4 text-faint transition group-hover:text-amber" />
            </div>
            <p className="eyebrow mt-4">Series bible</p>
            <h3 className="display mt-1.5 line-clamp-1 text-[1.32rem] text-cream">
              {series.title}
            </h3>
            <p className="pretty mt-1.5 line-clamp-2 min-h-[2.2rem] text-[0.75rem] leading-relaxed text-muted">
              {series.logline || series.premise || "The world is still being written."}
            </p>
            <p className="mt-4 border-t border-white/[0.06] pt-3 font-mono text-[0.52rem] uppercase tracking-[0.13em] text-faint">
              {pluralize(series.world_rules.length, "world rule")} ·{" "}
              {pluralize(series.season_arc.length, "arc beat")} ·{" "}
              {pluralize(series.continuity_ledger.length, "entry", "entries")}
            </p>
          </Link>
        ) : null}

        {characters.length ? (
          <Link href={biblesHref} className="panel panel-hover group p-5">
            <div className="flex items-start justify-between">
              <span className="grid size-9 place-items-center rounded-lg border border-sage/15 bg-sage/[0.05] text-sage">
                <Users className="size-4" strokeWidth={1.6} />
              </span>
              <ArrowUpRight className="size-4 text-faint transition group-hover:text-amber" />
            </div>
            <p className="eyebrow mt-4">Character bible</p>
            <h3 className="display mt-1.5 text-[1.32rem] text-cream">
              {pluralize(characters.length, "voice", "voices")} in the cast
            </h3>
            <div className="mt-3 space-y-1.5">
              {characters.slice(0, 3).map((character) => (
                <div
                  key={character.id}
                  className="flex items-center justify-between gap-3 text-[0.72rem]"
                >
                  <span className="truncate text-cream/80">{character.name}</span>
                  <span className="shrink-0 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-faint">
                    {character.voice.replaceAll("-", " ")}
                  </span>
                </div>
              ))}
            </div>
            <p className="mt-4 border-t border-white/[0.06] pt-3 font-mono text-[0.52rem] uppercase tracking-[0.13em] text-faint">
              {pluralize(bibles?.characters.dynamics.length ?? 0, "relationship")} mapped
            </p>
          </Link>
        ) : null}

        {config ? (
          <div className="panel p-5">
            <div className="flex items-start justify-between">
              <span className="grid size-9 place-items-center rounded-lg border border-white/10 bg-white/[0.03] text-muted">
                <Cpu className="size-4" strokeWidth={1.6} />
              </span>
              {config.features.demo ? <Badge tone="gold">Demo engine</Badge> : null}
            </div>
            <p className="eyebrow mt-4">The engine</p>
            <h3 className="display mt-1.5 truncate text-[1.32rem] text-cream">
              {config.engine.provider} <span className="text-faint/50">/</span>{" "}
              {config.engine.model}
            </h3>
            <dl className="mt-3 space-y-1.5 text-[0.7rem]">
              <div className="flex justify-between gap-3">
                <dt className="text-faint">Narration</dt>
                <dd className="truncate text-cream/75">
                  {config.features.tts
                    ? `${
                        config.engine.tts_provider === "google_chirp3"
                          ? "Chirp 3 HD"
                          : "ElevenLabs"
                      } · ${config.engine.tts_model}`
                    : "timed silence"}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-faint">Frames</dt>
                <dd className="truncate text-cream/75">
                  {config.features.images ? config.engine.image_model : "procedural"}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-faint">Cut</dt>
                <dd className="text-cream/75">{config.engine.video}</dd>
              </div>
            </dl>
            <p className="mt-4 border-t border-white/[0.06] pt-3 font-mono text-[0.52rem] uppercase tracking-[0.13em] text-faint">
              Gates at outline · script · media · final
            </p>
          </div>
        ) : null}
      </div>
    </section>
  );
}
