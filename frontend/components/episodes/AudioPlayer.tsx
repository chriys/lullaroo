"use client";

import { Download, Pause, Play, Volume2, VolumeX } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Waveform } from "@/components/ui/Waveform";
import { cn, formatClock } from "@/lib/format";

export function AudioPlayer({
  src,
  title = "Narration",
  subtitle,
  durationHint,
  downloadHref,
  compact = false,
}: {
  src: string;
  title?: string;
  subtitle?: string;
  durationHint?: number | null;
  downloadHref?: string;
  compact?: boolean;
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState(durationHint ?? 0);
  const [current, setCurrent] = useState(0);
  const [muted, setMuted] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    const onTime = () => setCurrent(audio.currentTime);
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
        {failed ? (
          <p className="mt-2 text-[0.64rem] text-rose">
            The audio could not be loaded. The file may still be rendering.
          </p>
        ) : null}
      </div>
    </div>
  );
}
