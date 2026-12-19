"use client";

import { Download, Pause, Play, Volume2, VolumeX } from "lucide-react";
import { useEffect, useImperativeHandle, useMemo, useRef, useState, type Ref } from "react";

import { Waveform } from "@/components/ui/Waveform";
import { cn, formatClock } from "@/lib/format";
import { lineAt, speakerColours, speakerName } from "@/lib/speakers";
import type { TimelineLine } from "@/lib/types";

import { SpeakerTimeline } from "./SpeakerTimeline";

export interface PlayerControl {
  /** Jump to ``seconds`` and play from there. */
  playFrom: (seconds: number) => void;
}

export function AudioPlayer({
  src,
  title = "Narration",
  subtitle,
  durationHint,
  downloadHref,
  compact = false,
  timeline,
  onTime,
  controlRef,
}: {
  src: string;
  title?: string;
  subtitle?: string;
  durationHint?: number | null;
  downloadHref?: string;
  compact?: boolean;
  /** Who speaks when: shows speaker bands and the current speaker. */
  timeline?: TimelineLine[];
  onTime?: (seconds: number) => void;
  controlRef?: Ref<PlayerControl>;
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState(durationHint ?? 0);
  const [current, setCurrent] = useState(0);
  const [muted, setMuted] = useState(false);
  const [failed, setFailed] = useState(false);
  const onTimeRef = useRef(onTime);
  onTimeRef.current = onTime;

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    const onTime = () => {
      setCurrent(audio.currentTime);
      onTimeRef.current?.(audio.currentTime);
    };
    const onMeta = () => {
      if (Number.isFinite(audio.duration) && audio.duration > 0) {
        setDuration(audio.duration);
      }
    };
    const onEnd = () => {
      setPlaying(false);
      setCurrent(0);
    };
    const onPlay = () => setPlaying(true);
    const onPause = () => setPlaying(false);
    const onError = () => {
      setFailed(true);
      setPlaying(false);
    };
    audio.addEventListener("timeupdate", onTime);
    audio.addEventListener("loadedmetadata", onMeta);
    audio.addEventListener("durationchange", onMeta);
    audio.addEventListener("ended", onEnd);
    audio.addEventListener("play", onPlay);
    audio.addEventListener("pause", onPause);
    audio.addEventListener("error", onError);
    return () => {
      audio.removeEventListener("timeupdate", onTime);
      audio.removeEventListener("loadedmetadata", onMeta);
      audio.removeEventListener("durationchange", onMeta);
      audio.removeEventListener("ended", onEnd);
      audio.removeEventListener("play", onPlay);
      audio.removeEventListener("pause", onPause);
      audio.removeEventListener("error", onError);
    };
  }, []);

  useEffect(() => {
    if (durationHint && durationHint > 0) setDuration(durationHint);
  }, [durationHint]);

  async function toggle() {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) {
      try {
        await audio.play();
      } catch {
        setFailed(true);
      }
    } else {
      audio.pause();
    }
  }

  function seek(ratio: number) {
    const audio = audioRef.current;
    if (!audio) return;
    const total = duration || audio.duration || 0;
    if (!total) return;
    audio.currentTime = Math.max(0, Math.min(total, ratio * total));
    setCurrent(audio.currentTime);
  }

  useImperativeHandle(controlRef, () => ({
    playFrom(seconds: number) {
      const audio = audioRef.current;
      if (!audio) return;
      audio.currentTime = Math.max(0, seconds);
      setCurrent(audio.currentTime);
      onTimeRef.current?.(audio.currentTime);
      if (audio.paused) void audio.play().catch(() => setFailed(true));
    },
  }));

  const lines = useMemo(() => timeline ?? [], [timeline]);
  const colours = useMemo(() => speakerColours(lines), [lines]);
  const active = lines.length ? lineAt(lines, current) : -1;
  const speaking = active >= 0 ? lines[active].speaker : null;

  function toggleMute() {
    const audio = audioRef.current;
    if (!audio) return;
    audio.muted = !audio.muted;
    setMuted(audio.muted);
  }

  const progress = duration > 0 ? current / duration : 0;

  return (
    <div className={cn("panel overflow-hidden", compact && "rounded-xl")}>
      <audio ref={audioRef} src={src} preload="metadata" />
      <div className={cn("relative p-5", compact && "p-4")}>
        <div className="pointer-events-none absolute -right-10 -top-14 size-40 rounded-full bg-amber/[0.06] blur-2xl" />
        <div className="relative flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="eyebrow text-amber/80">{title}</p>
            {subtitle ? (
              <p className="mt-1.5 truncate text-[0.72rem] text-muted">{subtitle}</p>
            ) : null}
          </div>
          {lines.length ? (
            <span
              className={cn(
                "ml-auto flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[0.55rem] uppercase tracking-[0.14em] transition",
                speaking ? "border-white/10 text-cream" : "border-transparent text-faint",
              )}
              aria-live="polite"
            >
              <span
                className="size-1.5 rounded-full"
                style={{ backgroundColor: speaking ? colours.get(speaking) : "transparent" }}
              />
              {speaking ? speakerName(speaking) : playing ? "…" : ""}
            </span>
          ) : null}
          {downloadHref ? (
            <a
              href={downloadHref}
              className="rounded-lg p-1.5 text-faint transition hover:bg-white/5 hover:text-cream"
              aria-label="Download audio"
            >
              <Download className="size-3.5" />
            </a>
          ) : null}
        </div>

        <div className="relative mt-3 flex items-center gap-3.5">
          <button
            onClick={() => void toggle()}
            disabled={failed}
            className="grid size-11 shrink-0 place-items-center rounded-full bg-gradient-to-b from-amber-bright to-amber text-ink shadow-[0_10px_30px_-10px_rgba(233,184,114,0.7)] transition hover:brightness-105 disabled:opacity-40"
            aria-label={playing ? "Pause narration" : "Play narration"}
          >
            {playing ? (
              <Pause className="size-4 fill-current" />
            ) : (
              <Play className="ml-0.5 size-4 fill-current" />
            )}
          </button>
          <div className="min-w-0 flex-1">
            <Waveform
              active={playing}
              progress={progress}
              bars={compact ? 44 : 56}
              onSeek={seek}
              className="h-9"
            />
            <div className="mt-1 flex items-center justify-between font-mono text-[0.52rem] tracking-[0.08em] text-faint">
              <span>{formatClock(current)}</span>
              <span>{duration ? formatClock(duration) : "--:--"}</span>
            </div>
          </div>
          <button
            onClick={toggleMute}
            className="hidden rounded-lg p-1.5 text-faint transition hover:text-cream sm:block"
            aria-label={muted ? "Unmute" : "Mute"}
          >
            {muted ? <VolumeX className="size-4" /> : <Volume2 className="size-4" />}
          </button>
        </div>
        {lines.length && !compact ? (
          <SpeakerTimeline
            timeline={lines}
            duration={duration}
            current={current}
            active={active}
            onSeek={(seconds) => {
              const audio = audioRef.current;
              if (!audio) return;
              audio.currentTime = seconds;
              setCurrent(seconds);
              onTimeRef.current?.(seconds);
            }}
          />
        ) : null}
        {failed ? (
          <p className="mt-2 text-[0.64rem] text-rose">
            The audio could not be loaded. The file may still be rendering.
          </p>
        ) : null}
      </div>
    </div>
  );
}
