"use client";

import { AlertTriangle, FileText, Languages, Loader2, Plus, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { AudioPlayer, type PlayerControl } from "@/components/episodes/AudioPlayer";
import { Transcript } from "@/components/episodes/Transcript";
import { Button } from "@/components/ui/Button";
import { api, downloadUrl, errorMessage, mediaUrl } from "@/lib/api";
import { cn, formatMinutes, pluralize } from "@/lib/format";
import { lineAt } from "@/lib/speakers";
import {
  SERIES_LANGUAGES,
  type EpisodeVersion,
  type EpisodeVersions,
  type SeriesLanguage,
} from "@/lib/types";

const WORKING: Partial<Record<EpisodeVersion["status"], string>> = {
  queued: "Waiting for its turn",
  translating: "Translating the script",
  voicing: "Recording the narration",
  mixing: "Mixing the sound effects",
};

/** The same episode in each language; `children` is the original version. */
export function LanguageVersions({
  episodeId,
  children,
}: {
  episodeId: string;
  children: ReactNode;
}) {
  const [data, setData] = useState<EpisodeVersions | null>(null);
  const [selected, setSelected] = useState<SeriesLanguage | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setData(await api.episodeVersions(episodeId));
      setError("");
    } catch (loadError) {
      setError(errorMessage(loadError));
    }
  }, [episodeId]);

  useEffect(() => {
    void load();
  }, [load]);

  const working = data?.versions.some((version) => WORKING[version.status]) ?? false;
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(() => void load(), 3000);
    return () => clearInterval(timer);
  }, [working, load]);

  async function make(language: SeriesLanguage) {
    setStarting(true);
    setError("");
    try {
      await api.createEpisodeVersion(episodeId, language);
      await load();
    } catch (startError) {
      // It may already be under way (asked for in the brief): show that instead.
      await load();
      setError(errorMessage(startError));
    } finally {
      setStarting(false);
    }
  }

  if (!data) {
    return (
      <>
        {error ? <p className="text-[0.7rem] text-rose">{error}</p> : null}
        {children}
      </>
    );
  }

  const current = selected ?? data.original;
  const version = data.versions.find((item) => item.language === current);
  const label = SERIES_LANGUAGES.find((item) => item.id === current)?.label ?? current;

  return (
    <div className="space-y-4">
      <div className="panel flex flex-wrap items-center gap-3 p-4">
        <span className="flex items-center gap-2 text-[0.74rem] text-cream/80">
          <Languages className="size-4 text-amber/70" />
          Language
        </span>
        <div className="flex flex-wrap gap-1.5">
          {SERIES_LANGUAGES.map((item) => {
            const made = data.versions.find((entry) => entry.language === item.id);
            const original = item.id === data.original;
            return (
              <button
                key={item.id}
                type="button"
                aria-pressed={item.id === current}
                onClick={() => setSelected(item.id)}
                className={cn(
                  "flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[0.7rem] transition",
                  item.id === current
                    ? "border-amber/45 bg-amber/[0.1] text-amber-bright"
                    : "border-white/[0.08] text-muted hover:border-white/20 hover:text-cream",
                )}
              >
                {made && WORKING[made.status] ? (
                  <Loader2 className="size-3 animate-spin" />
                ) : !original && !made ? (
                  <Plus className="size-3" />
                ) : null}
                {item.label}
                {original ? <span className="text-faint">· original</span> : null}
              </button>
            );
          })}
        </div>
      </div>

      {error ? (
        <p role="alert" className="rounded-xl border border-rose/25 bg-rose/[0.06] p-3 text-[0.72rem] text-rose">
          {error}
        </p>
      ) : null}

      {current === data.original ? (
        children
      ) : version ? (
        <VersionPanel
          key={version.language}
          version={version}
          busy={starting}
          onRemake={() => void make(version.language)}
        />
      ) : (
        <div className="panel p-6">
          <h3 className="display text-[1.4rem] text-cream">This episode in {label}</h3>
          <p className="mt-2 max-w-xl text-[0.76rem] leading-relaxed text-muted">
            The script is translated line by line and read by the same narrator, with the same
            sound effects. The original does not change. The recording uses your voice credits,
            about as many as the original episode.
          </p>
          <Button
            className="mt-4"
            variant="primary"
            size="sm"
            loading={starting}
            onClick={() => void make(current)}
          >
            Make the {label} version
          </Button>
        </div>
      )}
    </div>
  );
}

function VersionPanel({
  version,
  busy,
  onRemake,
}: {
  version: EpisodeVersion;
  busy: boolean;
  onRemake: () => void;
}) {
  const player = useRef<PlayerControl>(null);
  const [time, setTime] = useState(0);
  const step = WORKING[version.status];

  if (step) {
    return (
      <div className="panel flex items-center gap-3 p-6" role="status">
        <Loader2 className="size-5 animate-spin text-amber" />
        <div>
          <p className="text-[0.84rem] text-cream">{step}…</p>
          <p className="mt-0.5 text-[0.68rem] text-muted">
            You can leave this page; the {version.label} version keeps going.
          </p>
        </div>
      </div>
    );
  }

  const failed = version.status === "failed";
  const remake = failed || version.outdated || !version.audio_url;
  const message = failed
    ? version.error || "The version could not be made."
    : version.outdated
      ? "The original script changed after this version was made."
      : version.note;

  return (
    <div className="space-y-4">
      {message || remake ? (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-amber/20 bg-amber/[0.04] p-4">
          <AlertTriangle className="size-4 shrink-0 text-amber" />
          <p className="min-w-0 flex-1 text-[0.74rem] leading-relaxed text-cream/85">
            {message || "This version has no recording yet."}
            {failed && version.script_url ? (
              <span className="block text-muted">
                The translated script is kept: trying again only redoes the recording.
              </span>
            ) : null}
          </p>
          {remake ? (
            <Button
              size="sm"
              loading={busy}
              icon={<RefreshCw className="size-3.5" />}
              onClick={onRemake}
            >
              {failed ? "Try again" : version.outdated ? "Update it" : "Record it"}
            </Button>
          ) : null}
        </div>
      ) : null}

      <div>
        <h3 className="display text-[1.6rem] text-cream">{version.title}</h3>
        {version.logline ? (
          <p className="mt-1 max-w-2xl text-[0.78rem] leading-relaxed text-muted">
            {version.logline}
          </p>
        ) : null}
      </div>

      {version.audio_url ? (
        <div className="grid gap-4 md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] md:items-start">
          <div className="md:sticky md:top-24">
            <AudioPlayer
              key={version.audio_url}
              src={mediaUrl(version.audio_url) ?? version.audio_url}
              title={version.label}
              subtitle={`${formatMinutes(version.duration)}${
                version.sfx_count ? ` · ${pluralize(version.sfx_count, "SFX cue")}` : ""
              }`}
              durationHint={version.duration}
              downloadHref={downloadUrl(version.audio_url)}
              timeline={version.timeline}
              onTime={setTime}
              controlRef={player}
            />
          </div>
          <Transcript
            timeline={version.timeline}
            active={lineAt(version.timeline, time)}
            onSeek={(seconds) => player.current?.playFrom(seconds)}
          />
        </div>
      ) : null}

      {version.script_url ? (
        <a
          href={downloadUrl(version.script_url)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.08] px-3 py-2 text-[0.7rem] text-muted transition hover:border-amber/25 hover:text-cream"
        >
          <FileText className="size-3.5" />
          Download the {version.label} script
        </a>
      ) : null}
    </div>
  );
}
