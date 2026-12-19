"use client";

import { AudioLines, Download, Mic2, VolumeX } from "lucide-react";
import { useRef, useState } from "react";

import { AudioPlayer, type PlayerControl } from "@/components/episodes/AudioPlayer";
import { Transcript } from "@/components/episodes/Transcript";
import { lineAt } from "@/lib/speakers";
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

function cueTime(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

export function VoiceView({ episode }: { episode: EpisodeSummary }) {
  const tts = episode.tts;
  const audio = episode.audio_url;
  const sfx = episode.sfx;
  const providerMissing = tts?.provider_available === false;
  const narrationNote = tts?.note?.trim();
  const timeline = tts?.timeline ?? [];
  const player = useRef<PlayerControl>(null);
  const [time, setTime] = useState(0);

  if (!tts && !audio) {
    return (
      <EmptyState
        icon={Mic2}
        title="The booth is dark."
        description="After the script clears its gate, the voice director casts every line and the narration is rendered here."
      />
    );
  }

  const mainPlayer = audio ? (
    <AudioPlayer
      src={mediaUrl(audio) ?? audio}
      title={sfx?.available ? "Episode mix" : "Episode narration"}
      subtitle={`${formatMinutes(episode.audio_duration)} · ${tts?.segment_count ?? 0} segments${
        sfx?.count ? ` · ${pluralize(sfx.count, "SFX cue")}` : ""
      }`}
      durationHint={episode.audio_duration}
      downloadHref={downloadUrl(episode.audio_url)}
      timeline={timeline}
      onTime={setTime}
      controlRef={player}
    />
  ) : null;

  return (
    <div className="space-y-4">
      {audio && timeline.length ? (
        // Listen and read side by side: the player stays in view while the
        // script beside it follows the audio line by line.
        <div className="grid gap-4 md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] md:items-start">
          <div className="space-y-3 md:sticky md:top-24">
            {mainPlayer}
            <p className="px-1 text-[0.64rem] leading-relaxed text-faint">
              The script on the right follows the audio. Click any line to hear it; the
              coloured bands show who speaks when.
            </p>
          </div>
          <Transcript
            timeline={timeline}
            active={lineAt(timeline, time)}
            onSeek={(seconds) => player.current?.playFrom(seconds)}
          />
        </div>
      ) : (
        mainPlayer
      )}

      {episode.narration_url && sfx?.available ? (
        <AudioPlayer
          src={mediaUrl(episode.narration_url) ?? episode.narration_url}
          title="Narration only"
          subtitle="Voice stems before the sound design"
          durationHint={episode.audio_duration}
          downloadHref={downloadUrl(episode.narration_url)}
        />
      ) : null}

      {sfx ? (
        <div className="panel p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="eyebrow text-amber/80">Sound design</p>
              <h3 className="display mt-1.5 text-[1.4rem] text-cream">
                {sfx.available
                  ? pluralize(sfx.count, "cue")
                  : "Narration only"}
              </h3>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone={sfx.available ? "ok" : "neutral"} dot={false}>
                {sfx.model || "Stable Audio 3"}
              </Badge>
              <Badge tone="gold" dot={false}>
                {sfx.available ? "SFX on" : "SFX off"}
              </Badge>
            </div>
          </div>

          {sfx.cues.length ? (
            <div className="mt-4 space-y-2.5">
              {sfx.cues.map((cue) => (
                <div
                  key={cue.id}
                  className="rounded-xl border border-white/[0.07] bg-white/[0.015] p-3.5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <p className="text-[0.8rem] leading-snug text-cream/90">
                        {cue.prompt}
                      </p>
                      <p className="mt-1 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-faint">
                        {cue.kind === "ambience" ? "ambience" : "one-shot"} ·{" "}
                        {cueTime(cue.start)} · {cue.duration.toFixed(1)}s
                      </p>
                    </div>
                    <audio
                      controls
                      preload="none"
                      src={mediaUrl(cue.url)}
                      className="h-8 w-full sm:w-56"
                      aria-label={`Preview ${cue.prompt}`}
                    />
                  </div>
                </div>
              ))}
            </div>
          ) : null}

          {sfx.notes.length ? (
            <ul className="mt-3 space-y-1">
              {sfx.notes.map((note) => (
                <li key={note} className="text-[0.68rem] leading-relaxed text-muted">
                  {note}
                </li>
              ))}
            </ul>
          ) : null}

          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.06] pt-3">
            <p className="text-[0.6rem] text-faint">
              {sfx.attribution} · {sfx.license}
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <a
                href={downloadUrl(sfx.plan_url)}
                className="rounded-lg border border-white/[0.08] px-2.5 py-1.5 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted transition hover:border-amber/25 hover:text-cream"
              >
                Plan JSON
              </a>
              <a
                href={downloadUrl(sfx.manifest_url)}
                className="rounded-lg border border-white/[0.08] px-2.5 py-1.5 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted transition hover:border-amber/25 hover:text-cream"
              >
                Manifest JSON
              </a>
            </div>
          </div>
        </div>
      ) : null}

      {episode.narration_available === false ? (
        <div className="flex items-start gap-3 rounded-xl border border-amber/20 bg-amber/[0.04] p-4">
          <VolumeX className="mt-0.5 size-4 shrink-0 text-amber" />
          <div>
            <p className="text-[0.76rem] text-cream/85">
              {providerMissing ? "Timed silence instead of speech" : "Narration is missing some lines"}
            </p>
            {providerMissing ? (
              <p className="mt-0.5 text-[0.68rem] leading-relaxed text-muted">
                No narration key is configured for{" "}
                {tts?.provider_label ?? "the selected provider"}, so the production line
                rendered a silent track at the scripted length. Add{" "}
                <span className="font-mono text-amber/80">
                  {tts?.provider_env ?? "ELEVENLABS_API_KEY"}
                </span>{" "}
                or choose the other provider on the next brief to hear the episode.
              </p>
            ) : (
              <p className="mt-0.5 text-[0.68rem] leading-relaxed text-muted">
                {narrationNote ||
                  "The narrator engine rejected some lines and they fell back to silence. Rebuild the narration to try again."}
              </p>
            )}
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
                {tts.provider_label ? (
                  <Badge tone="ok" dot={false}>
                    {tts.provider_label}
                  </Badge>
                ) : null}
                {tts.single_narrator ? (
                  <Badge tone="gold" dot={false}>
                    Single narrator
                  </Badge>
                ) : null}
                {tts.narration_style_label ? (
                  <Badge tone="gold" dot={false}>
                    {tts.narration_style_label}
                  </Badge>
                ) : null}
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
                      {member.voice_label || member.voice} ·{" "}
                      {pluralize(member.lines, "line")}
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
