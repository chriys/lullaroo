"use client";

import { AudioLines, Download, Mic2, VolumeX } from "lucide-react";

import { AudioPlayer } from "@/components/episodes/AudioPlayer";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { downloadUrl, episodeArtifact, mediaUrl } from "@/lib/api";
import { cn, formatMinutes, initials, pluralize } from "@/lib/format";
import type { EpisodeSummary } from "@/lib/types";

const AVATARS = [
  "from-amber/30 to-ember/20 text-amber",
  "from-sage/25 to-amber/15 text-sage",
  "from-ember/30 to-rose/20 text-ember",
  "from-rose/25 to-amber/20 text-rose",
  "from-amber/25 to-sage/15 text-amber-bright",
];

export function VoiceView({ episode }: { episode: EpisodeSummary }) {
  const tts = episode.tts;
  const audio = episode.audio_url;

  if (!tts && !audio) {
    return (
      <EmptyState
        icon={Mic2}
        title="The booth is dark."
        description="After the script clears its gate, the voice director casts every line and the narration is rendered here."
      />
    );
  }

  return (
    <div className="space-y-4">
      {audio ? (
        <AudioPlayer
          src={mediaUrl(audio) ?? audio}
          title="Episode narration"
          subtitle={`${formatMinutes(episode.audio_duration)} · ${tts?.segment_count ?? 0} segments`}
          durationHint={episode.audio_duration}
          downloadHref={downloadUrl(episode.audio_url)}
        />
      ) : null}

      {episode.narration_available === false ? (
        <div className="flex items-start gap-3 rounded-xl border border-amber/20 bg-amber/[0.04] p-4">
          <VolumeX className="mt-0.5 size-4 shrink-0 text-amber" />
          <div>
            <p className="text-[0.76rem] text-cream/85">Timed silence instead of speech</p>
            <p className="mt-0.5 text-[0.68rem] leading-relaxed text-muted">
              No OpenAI key is configured, so the production line rendered a silent
              track at the scripted length. Add <span className="font-mono text-amber/80">OPENAI_API_KEY</span>{" "}
              to hear the episode.
            </p>
          </div>
        </div>
      ) : null}

      {tts ? (
        <>
          <div className="panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="eyebrow text-amber/80">The cast</p>
                <h3 className="display mt-1.5 text-[1.4rem] text-cream">
                  {pluralize(tts.cast.length, "speaking role")}
                </h3>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {tts.voices.map((voice) => (
                  <Badge key={voice} tone="gold" dot={false}>
                    {voice}
                  </Badge>
                ))}
              </div>
            </div>

            <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
              {tts.cast.map((member, index) => (
                <div
                  key={member.speaker}
                  className="flex items-center gap-3 rounded-xl border border-white/[0.07] bg-white/[0.015] p-3.5"
                >
                  <span
                    className={cn(
                      "grid size-10 shrink-0 place-items-center rounded-full border border-white/10 bg-gradient-to-br font-mono text-[0.68rem]",
                      AVATARS[index % AVATARS.length],
                    )}
                  >
                    {initials(member.speaker)}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[0.82rem] text-cream/90">{member.speaker}</p>
                    <p className="mt-0.5 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-faint">
                      {member.voice} · {pluralize(member.lines, "line")}
                    </p>
                  </div>
                  <div className="flex h-6 items-end gap-[2px] opacity-50">
                    {[0.4, 0.8, 0.55, 1, 0.65, 0.35].map((height, barIndex) => (
                      <span
                        key={barIndex}
                        className="w-[2px] rounded-full bg-amber/80"
                        style={{ height: `${height * 100}%` }}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="panel flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="flex items-center gap-2.5">
              <span className="grid size-8 place-items-center rounded-lg border border-white/10 text-amber/70">
                <AudioLines className="size-3.5" />
              </span>
              <div>
                <p className="text-[0.74rem] text-cream/80">Voice script</p>
                <p className="font-mono text-[0.48rem] uppercase tracking-[0.12em] text-faint">
                  {pluralize(tts.segment_count, "segment")} · delivery directions included
                </p>
              </div>
            </div>
            <a
              href={episodeArtifact(episode.id, "tts-script", true)}
              className="flex items-center gap-1.5 rounded-lg border border-white/[0.08] px-2.5 py-1.5 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted transition hover:border-amber/25 hover:text-cream"
            >
              <Download className="size-3" />
              JSON
            </a>
          </div>
        </>
      ) : null}
    </div>
  );
}
