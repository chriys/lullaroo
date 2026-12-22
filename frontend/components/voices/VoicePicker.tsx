"use client";

import { Check, Loader2, Play, Square } from "lucide-react";
import { useEffect, useState } from "react";

import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/format";
import type { SeriesLanguage, TTSProviderConfig } from "@/lib/types";

// One player for the whole page, so starting a voice stops the last one,
// and the samples already fetched this session, so a replay never refetches.
let player: HTMLAudioElement | null = null;
const fetched = new Map<string, string>();
const listeners = new Set<(key: string | null) => void>();

function announce(key: string | null) {
  listeners.forEach((listener) => listener(key));
}

function stop() {
  if (player) {
    player.pause();
    player.currentTime = 0;
  }
  announce(null);
}

async function play(key: string, url: string) {
  stop();
  player = player ?? new Audio();
  player.src = url;
  player.onended = () => announce(null);
  announce(key);
  await player.play();
}

/**
 * Pick a narrator by ear: every voice has a play button that speaks a short
 * sample in the series' language. The first play of a voice is spoken by the
 * provider (a few credits); the server keeps it, so replays are free.
 */
export function VoicePicker({
  provider,
  value,
  onChange,
  language = "en",
  className,
}: {
  provider: TTSProviderConfig;
  value: string;
  onChange: (voiceId: string) => void;
  language?: SeriesLanguage;
  className?: string;
}) {
  const [playing, setPlaying] = useState<string | null>(null);
  const [loading, setLoading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listeners.add(setPlaying);
    return () => {
      listeners.delete(setPlaying);
    };
  }, []);

  useEffect(() => () => stop(), []);

  async function toggle(voiceId: string) {
    const key = `${provider.id}|${voiceId}|${language}`;
    if (playing === key) {
      stop();
      return;
    }
    setError(null);
    try {
      let url = fetched.get(key);
      if (!url) {
        setLoading(key);
        url = (await api.previewVoice({ voice: voiceId, tts_provider: provider.id, language }))
          .url;
        fetched.set(key, url);
      }
      await play(key, url);
    } catch (previewError) {
      setError(errorMessage(previewError));
      stop();
    } finally {
      setLoading(null);
    }
  }

  return (
    <div className={className}>
      <div className="grid gap-2 sm:grid-cols-2">
        {provider.voices.map((voice) => {
          const key = `${provider.id}|${voice.id}|${language}`;
          const selected = voice.id === value;
          const isPlaying = playing === key;
          const isLoading = loading === key;
          return (
            <div
              key={voice.id}
              className={cn(
                "flex items-center gap-2.5 rounded-xl border p-2.5 transition-all duration-300",
                selected
                  ? "border-amber/40 bg-[linear-gradient(160deg,rgba(233,184,114,0.1),rgba(201,122,82,0.03))]"
                  : "border-white/[0.07] bg-white/[0.015] hover:border-white/15",
              )}
            >
              <button
                type="button"
                onClick={() => void toggle(voice.id)}
                disabled={!provider.available || (Boolean(loading) && !isLoading)}
                aria-label={isPlaying ? `Stop ${voice.name}` : `Hear ${voice.name}`}
                title={
                  provider.available
                    ? isPlaying
                      ? "Stop"
                      : "Hear a short sample"
                    : `Add a ${provider.short_label} key to hear voices`
                }
                className={cn(
                  "grid size-9 shrink-0 place-items-center rounded-full border transition disabled:opacity-35",
                  isPlaying
                    ? "border-amber/50 bg-amber/15 text-amber"
                    : "border-white/10 text-cream/70 hover:border-amber/30 hover:text-amber",
                )}
              >
                {isLoading ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : isPlaying ? (
                  <Square className="size-3 fill-current" />
                ) : (
                  <Play className="ml-0.5 size-3.5 fill-current" />
                )}
              </button>
              <button
                type="button"
                onClick={() => onChange(voice.id)}
                aria-pressed={selected}
                className="min-w-0 flex-1 text-left"
              >
                <span className="flex items-center gap-1.5 text-[0.78rem] text-cream">
                  {voice.name}
                  {selected ? <Check className="size-3 text-amber" /> : null}
                </span>
                <span className="block truncate text-[0.62rem] text-muted">
                  {voice.descriptor}
                </span>
              </button>
            </div>
          );
        })}
      </div>
      {error ? (
        <p className="mt-2 text-[0.66rem] leading-relaxed text-rose">{error}</p>
      ) : (
        <p className="mt-2 text-[0.6rem] text-faint">
          The first play of each voice uses a few voice credits; replays are free.
        </p>
      )}
    </div>
  );
}
