"use client";

import {
  ArrowRight,
  Check,
  Layers3,
  Loader2,
  PenLine,
  Plus,
  Sparkles,
  X,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type FormEvent } from "react";

import { KeysNotice } from "@/components/settings/KeysNotice";
import { VoicePicker } from "@/components/voices/VoicePicker";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { useToast } from "@/components/ui/Toast";
import { api, errorMessage } from "@/lib/api";
import { syncAccountKeys } from "@/lib/account-keys";
import { keySources, loadKeys, withUserKeys } from "@/lib/keys";
import { cn, pluralize } from "@/lib/format";
import {
  SERIES_LANGUAGES,
  type Formula,
  type NarrationStyleId,
  type SeriesCard,
  type SeriesLanguage,
  type StorytellingId,
  type StudioConfig,
  type TTSProviderConfig,
  type TTSProviderId,
} from "@/lib/types";

const STORYTELLING: { id: StorytellingId; label: string; hint: string }[] = [
  {
    id: "immersive",
    label: "Immersive audio novel",
    hint: "The narrator describes every gesture, look and mood, so you see the scene with your eyes closed.",
  },
  {
    id: "cinema",
    label: "Audio cinema",
    hint: "Dialogue and sound lead. The narrator only sets the scene.",
  },
];

function providerFor(
  config: StudioConfig,
  id: TTSProviderId,
): TTSProviderConfig | null {
  return config.tts?.providers.find((item) => item.id === id) ?? null;
}

function defaultNarrator(provider: TTSProviderConfig): string {
  return provider.default_voice || provider.voices[0]?.id || "";
}

export function BriefComposer({
  seriesOptions,
  initialSeriesId,
}: {
  seriesOptions: SeriesCard[];
  initialSeriesId?: string;
}) {
  const router = useRouter();
  const { toast } = useToast();

  const [config, setConfig] = useState<StudioConfig | null>(null);
  const [loadingConfig, setLoadingConfig] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [seriesId, setSeriesId] = useState(initialSeriesId ?? "");
  const [formulaId, setFormulaId] = useState<string>("");
  const [customMode, setCustomMode] = useState(false);
  const [customFormula, setCustomFormula] = useState("");
  const [goal, setGoal] = useState("");
  const [tone, setTone] = useState("");
  const [length, setLength] = useState(15);
  const [threads, setThreads] = useState<string[]>([]);
  const [threadDraft, setThreadDraft] = useState("");
  const [titleHint, setTitleHint] = useState("");

  const [provider, setProvider] = useState<TTSProviderId>("elevenlabs");
  const [narratorVoice, setNarratorVoice] = useState("");
  const [narrationStyle, setNarrationStyle] = useState<NarrationStyleId>("documentary");
  const [announceSpeakers, setAnnounceSpeakers] = useState(true);
  const [storytelling, setStorytelling] = useState<StorytellingId>("immersive");
  const [alsoLanguages, setAlsoLanguages] = useState<SeriesLanguage[]>([]);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  function applySeries(series: SeriesCard, next: StudioConfig) {
    setSeriesId(series.id);
    setCustomMode(true);
    setFormulaId("");
    setCustomFormula(series.genre || series.engine_name);
    const nextBeat =
      series.season_arc[
        Math.min(series.episode_count, Math.max(0, series.season_arc.length - 1))
      ] ?? "";
    const nextNumber = series.episode_count + 1;
    setGoal(
      [
        nextBeat
          ? `Episode ${nextNumber} — ${nextBeat}`
          : `Episode ${nextNumber} — make the next turn unavoidable.`,
        series.season_question
          ? `Advance the season question: ${series.season_question}`
          : "",
      ]
        .filter(Boolean)
        .join("\n\n"),
    );
    setTone(series.tone || next.tones[0] || "");
    const preferredLength = next.lengths.includes(series.target_length_minutes)
      ? series.target_length_minutes
      : next.lengths.includes(15)
        ? 15
        : next.lengths[0] ?? 15;
    setLength(preferredLength);
    setThreads([]);
    setAlsoLanguages(series.also_languages ?? []);
  }

  function resetVoice(
    next: StudioConfig,
    providerId: TTSProviderId,
    series?: SeriesCard | null,
  ) {
    const active = providerFor(next, providerId);
    if (!active) return;
    // The series' own narrator first, so every episode sounds like the show.
    const saved = series?.narrator_voices?.[providerId];
    setNarratorVoice(
      saved && active.voices.some((voice) => voice.id === saved) ? saved : defaultNarrator(active),
    );
  }

  function resetSound(next: StudioConfig, series?: SeriesCard | null) {
    const providerId = next.tts?.default_provider ?? "elevenlabs";
    setProvider(providerId);
    resetVoice(next, providerId, series);
    setNarrationStyle(next.tts?.default_narration_style ?? "documentary");
  }

  async function loadConfig() {
    setLoadingConfig(true);
    setLoadError(null);
    try {
      await syncAccountKeys();
      const next = withUserKeys(await api.config());
      setConfig(next);
      const preferred =
        seriesOptions.find((series) => series.id === seriesId) ??
        seriesOptions.find((series) => series.id === initialSeriesId) ??
        seriesOptions[0];
      if (preferred) {
        applySeries(preferred, next);
      } else {
        const first = next.formulas[0];
        if (first) {
          setFormulaId(first.id);
          setGoal(first.default_goal);
          setTone(first.tone);
          setThreads(first.threads);
        }
        setLength(next.lengths.includes(15) ? 15 : next.lengths[0] ?? 15);
      }
      resetSound(next, preferred);
    } catch (error) {
      setLoadError(errorMessage(error));
    } finally {
      setLoadingConfig(false);
    }
  }

  useEffect(() => {
    void loadConfig();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selectedPreset: Formula | null =
    config?.formulas.find((preset) => preset.id === formulaId) ?? null;

  const resolvedFormula = customMode
    ? customFormula.trim()
    : selectedPreset
      ? selectedPreset.name
      : "";

  const selectedSeries = seriesOptions.find((series) => series.id === seriesId) ?? null;
  const words = Math.round(length * 150);
  const valid =
    Boolean(seriesId) &&
    resolvedFormula.length >= 2 &&
    goal.trim().length >= 8 &&
    tone.trim().length >= 2;

  const providers = config?.tts?.providers ?? [];
  const activeProvider = providers.find((item) => item.id === provider) ?? providers[0] ?? null;
  const narrationStyles = config?.tts?.narration_styles ?? [];
  const narrationStyleMeta = narrationStyles.find((item) => item.id === narrationStyle);
  const narratorMeta = activeProvider?.voices.find(
    (voice) => voice.id === narratorVoice,
  );

  function chooseSeries(series: SeriesCard) {
    if (!config) return;
    applySeries(series, config);
    resetVoice(config, provider, series);
  }

  function chooseProvider(next: TTSProviderId) {
    setProvider(next);
    if (config) resetVoice(config, next, selectedSeries);
  }

  function choosePreset(preset: Formula) {
    setCustomMode(false);
    setFormulaId(preset.id);
    setGoal(preset.default_goal);
    setTone(preset.tone);
    setThreads(preset.threads);
  }

  function addThread(value: string) {
    const clean = value.trim().replace(/^[-•]\s*/, "");
    if (!clean) return;
    setThreads((current) =>
      current.some((thread) => thread.toLowerCase() === clean.toLowerCase()) ||
      current.length >= 8
        ? current
        : [...current, clean],
    );
    setThreadDraft("");
  }

  function removeThread(value: string) {
    setThreads((current) => current.filter((thread) => thread !== value));
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!valid || submitting) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const result = await api.createEpisode({
        series_id: seriesId,
        formula: customMode ? customFormula.trim() : selectedPreset?.name ?? "",
        goal: goal.trim(),
        target_length_minutes: length,
        tone: tone.trim(),
        open_threads: threads,
        title_hint: titleHint.trim() || null,
        tts_provider: provider,
        narrator_voice: narratorVoice || null,
        narration_style: narrationStyle,
        announce_speakers: announceSpeakers,
        storytelling,
        also_languages: alsoLanguages.filter((id) => id !== (selectedSeries?.language ?? "en")),
      });
      toast({
        title: "Brief accepted.",
        description: "The room is opening. You will be paged at the outline gate.",
        tone: "success",
      });
      router.push(`/episodes/${result.id}`);
    } catch (error) {
      setSubmitting(false);
      setSubmitError(errorMessage(error));
      toast({ title: "The brief did not land.", description: errorMessage(error), tone: "error" });
    }
  }

  const suggestions = useMemo(() => {
    if (customMode || !selectedPreset) return [];
    return selectedPreset.threads.filter(
      (thread) => !threads.some((item) => item.toLowerCase() === thread.toLowerCase()),
    );
  }, [customMode, selectedPreset, threads]);

  if (loadError) {
    return (
      <div className="mx-auto max-w-2xl pt-10">
        <ErrorPanel message={loadError} onRetry={() => void loadConfig()} />
      </div>
    );
  }

  if (loadingConfig || !config) {
    return <BriefSkeleton />;
  }

  if (!seriesOptions.length) {
    return (
      <div className="pb-6">
        <div className="max-w-2xl">
          <p className="eyebrow text-amber/80">New episode</p>
          <h1 className="display mt-3 text-[2.7rem] leading-[0.98] text-cream sm:text-[3.4rem]">
            Every episode needs a <em className="italic text-amber-bright">world.</em>
          </h1>
          <p className="pretty mt-3 text-[0.88rem] leading-relaxed text-muted">
            Create a series first. Its genre engine, canon and cast carry into every episode.
          </p>
        </div>
        <div className="mt-8">
          <EmptyState
            icon={Layers3}
            title="No series to produce yet."
            description="Choose a genre engine, generate a concept and greenlight the world. Then the room can take a brief."
            action={
              <Link
                href="/series/new"
                className="inner-light inline-flex h-11 items-center gap-2 rounded-xl bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] px-5 text-[0.84rem] font-semibold text-ink"
              >
                <Sparkles className="size-4" />
                Create a series
              </Link>
            }
          />
        </div>
      </div>
    );
  }

  return (
    <div className="pb-6">
      <div className="max-w-2xl">
        <p className="eyebrow text-amber/80">New episode</p>
        <h1 className="display mt-3 text-[2.9rem] leading-[0.98] text-cream sm:text-[3.5rem]">
          Brief the <em className="italic text-amber-bright">room.</em>
        </h1>
        <p className="pretty mt-3 text-[0.88rem] leading-relaxed text-muted">
          Choose the world, shape the brief, and the room takes it from there: architect,
          plotter, writer, continuity, voice, picture. You hold every gate.
        </p>
      </div>

      <KeysNotice features={config.features} className="mt-6 max-w-3xl" />

      <form onSubmit={onSubmit} className="mt-9 grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_390px]">
        <div className="space-y-8">
          <section className="panel p-5 sm:p-6">
            <StepHeader
              index="01"
              title="The series"
              hint="The world this episode belongs to. Canon and cast stay inside it."
            />
            <div className="mt-5 grid gap-2.5 sm:grid-cols-2">
              {seriesOptions.map((series) => {
                const active = series.id === seriesId;
                return (
                  <button
                    key={series.id}
                    type="button"
                    onClick={() => chooseSeries(series)}
                    aria-pressed={active}
                    className={cn(
                      "rounded-xl border p-4 text-left transition-all duration-300",
                      active
                        ? "border-amber/40 bg-[linear-gradient(160deg,rgba(233,184,114,0.1),rgba(201,122,82,0.03))]"
                        : "border-white/[0.07] bg-white/[0.015] hover:border-white/15 hover:bg-white/[0.03]",
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="font-mono text-[0.44rem] uppercase tracking-[0.14em] text-amber/70">
                        {series.engine_name}
                      </span>
                      <span
                        className={cn(
                          "grid size-4 shrink-0 place-items-center rounded-full border",
                          active
                            ? "border-amber bg-amber text-ink"
                            : "border-white/15 text-transparent",
                        )}
                      >
                        <Check className="size-2.5" strokeWidth={3} />
                      </span>
                    </div>
                    <p className="display mt-1.5 text-[1.2rem] leading-tight text-cream">
                      {series.title}
                    </p>
                    <p className="mt-1 line-clamp-1 text-[0.64rem] text-faint">
                      {series.logline || series.season_question}
                    </p>
                    <p className="mt-2 font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">
                      {pluralize(series.episode_count, "episode")} ·{" "}
                      {series.target_length_minutes} min · {series.status}
                    </p>
                  </button>
                );
              })}
            </div>
            {selectedSeries ? (
              <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-white/[0.06] bg-black/20 px-3.5 py-2.5">
                <span className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-amber/75">
                  Season question
                </span>
                <span className="pretty text-[0.7rem] text-cream/70">
                  {selectedSeries.season_question || "The room is still finding it."}
                </span>
                <Link
                  href={`/series/${selectedSeries.id}/bibles`}
                  className="ml-auto font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint transition hover:text-amber"
                >
                  Open bibles →
                </Link>
              </div>
            ) : null}
          </section>

          <section className="panel p-5 sm:p-6">
            <StepHeader
              index="02"
              title="The formula"
              hint="The engine that generates the episode's pressure."
            />
            <div className="mt-5 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {config.formulas.map((preset) => {
                const active = !customMode && preset.id === formulaId;
                return (
                  <button
                    type="button"
                    key={preset.id}
                    onClick={() => choosePreset(preset)}
                    aria-pressed={active}
                    className={cn(
                      "group relative overflow-hidden rounded-xl border p-4 text-left transition-all duration-300",
                      active
                        ? "border-amber/40 bg-[linear-gradient(160deg,rgba(233,184,114,0.1),rgba(201,122,82,0.03))] shadow-[0_20px_40px_-30px_rgba(233,184,114,0.4)]"
                        : "border-white/[0.07] bg-white/[0.015] hover:border-white/15 hover:bg-white/[0.03]",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-faint">
                        {preset.genre}
                      </span>
                      <span
                        className={cn(
                          "grid size-4 place-items-center rounded-full border transition",
                          active
                            ? "border-amber bg-amber text-ink"
                            : "border-white/15 text-transparent",
                        )}
                      >
                        <Check className="size-2.5" strokeWidth={3} />
                      </span>
                    </div>
                    <p className="display mt-2 text-[1.18rem] leading-tight text-cream">
                      {preset.name}
                    </p>
                    <p className="mt-1 line-clamp-2 min-h-[2.1rem] text-[0.67rem] leading-relaxed text-muted">
                      {preset.tagline}
                    </p>
                    <div className="mt-3 flex items-center gap-3 border-t border-white/[0.06] pt-2.5">
                      <Meter label="Tension" value={preset.tension} tone="amber" />
                      <Meter label="Heat" value={preset.heat} tone="ember" />
                    </div>
                  </button>
                );
              })}
              <button
                type="button"
                onClick={() => {
                  setCustomMode(true);
                  setThreads([]);
                }}
                aria-pressed={customMode}
                className={cn(
                  "flex min-h-[128px] flex-col items-start justify-between rounded-xl border border-dashed p-4 text-left transition-all duration-300",
                  customMode
                    ? "border-amber/40 bg-amber/[0.06]"
                    : "border-white/12 bg-transparent hover:border-white/25 hover:bg-white/[0.02]",
                )}
              >
                <span className="grid size-7 place-items-center rounded-lg border border-white/10 bg-white/[0.03] text-muted">
                  <PenLine className="size-3.5" />
                </span>
                <div>
                  <p className="display text-[1.08rem] text-cream">Something else</p>
                  <p className="mt-0.5 text-[0.66rem] text-muted">Write your own formula.</p>
                </div>
              </button>
            </div>

            {customMode ? (
              <div className="mt-4">
                <label className="label" htmlFor="custom-formula">
                  Custom formula
                </label>
                <input
                  id="custom-formula"
                  className="field"
                  placeholder="e.g. Rival cartographers trapped by a storm, slow-burn literary suspense"
                  value={customFormula}
                  onChange={(event) => setCustomFormula(event.target.value)}
                  maxLength={160}
                  autoFocus
                />
              </div>
            ) : null}
          </section>

          <section className="panel p-5 sm:p-6">
            <StepHeader
              index="03"
              title="The brief"
              hint="What this episode must do — and how long it should take."
            />

            <div className="mt-5 grid gap-5 sm:grid-cols-2">
              <div>
                <span className="label">Target length</span>
                <div className="flex gap-1.5 rounded-xl border border-white/[0.08] bg-black/25 p-1">
                  {config.lengths.map((option) => (
                    <button
                      key={option}
                      type="button"
                      onClick={() => setLength(option)}
                      className={cn(
                        "flex-1 rounded-lg py-2 font-mono text-[0.62rem] uppercase tracking-[0.1em] transition",
                        option === length
                          ? "bg-gradient-to-b from-amber-bright to-amber text-ink shadow-[0_8px_20px_-12px_rgba(233,184,114,0.7)]"
                          : "text-muted hover:bg-white/[0.04] hover:text-cream",
                      )}
                    >
                      {option} min
                    </button>
                  ))}
                </div>
                <p className="mt-2 text-[0.64rem] text-faint">
                  ≈ {words.toLocaleString()} spoken words at 150 wpm
                </p>
              </div>

              <div>
                <label className="label" htmlFor="title-hint">
                  Working title <span className="normal-case tracking-normal">(optional)</span>
                </label>
                <input
                  id="title-hint"
                  className="field"
                  placeholder="Let the room name it"
                  value={titleHint}
                  onChange={(event) => setTitleHint(event.target.value)}
                  maxLength={120}
                />
                <p className="mt-2 text-[0.64rem] text-faint">
                  The plotter may overrule this, gently.
                </p>
              </div>
            </div>

            <div className="mt-5">
              <span className="label">How it is told</span>
              <div className="grid gap-2.5 sm:grid-cols-2">
                {STORYTELLING.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    aria-pressed={item.id === storytelling}
                    onClick={() => setStorytelling(item.id)}
                    className={cn(
                      "rounded-xl border p-4 text-left transition",
                      item.id === storytelling
                        ? "border-amber/40 bg-amber/[0.07]"
                        : "border-white/[0.07] bg-white/[0.015] hover:border-white/15",
                    )}
                  >
                    <span className="block text-[0.84rem] text-cream">{item.label}</span>
                    <span className="mt-1 block text-[0.68rem] leading-relaxed text-muted">
                      {item.hint}
                    </span>
                  </button>
                ))}
              </div>
            </div>

            <div className="mt-5">
              <span className="label">Tone</span>
              <div className="flex flex-wrap gap-1.5">
                {config.tones.map((option) => (
                  <button
                    key={option}
                    type="button"
                    onClick={() => setTone(option)}
                    className={cn(
                      "rounded-full border px-3 py-1.5 text-[0.7rem] transition",
                      option === tone
                        ? "border-amber/45 bg-amber/[0.1] text-amber-bright"
                        : "border-white/[0.08] text-muted hover:border-white/20 hover:text-cream",
                    )}
                  >
                    {option}
                  </button>
                ))}
              </div>
              <input
                className="field mt-2.5"
                aria-label="Custom tone"
                placeholder="Or write the tone in your own words"
                value={tone}
                onChange={(event) => setTone(event.target.value)}
                maxLength={120}
              />
            </div>

            <div className="mt-5">
              <div className="flex items-baseline justify-between">
                <label className="label" htmlFor="goal">
                  Episode goal
                </label>
                <span className="font-mono text-[0.55rem] tracking-[0.12em] text-faint">
                  {goal.trim().length}/2000
                </span>
              </div>
              <textarea
                id="goal"
                className="field min-h-[116px] resize-y"
                placeholder="What dramatic job does this episode do? Escalate, reveal, turn."
                value={goal}
                onChange={(event) => setGoal(event.target.value)}
                maxLength={2000}
              />
              {goal.trim().length > 0 && goal.trim().length < 8 ? (
                <p className="mt-1.5 text-[0.68rem] text-rose">
                  Give the room at least a sentence to work with.
                </p>
              ) : null}
            </div>

            <div className="mt-5">
              <span className="label">Open threads</span>
              <div className="rounded-xl border border-white/[0.08] bg-black/25 p-2.5">
                {threads.length ? (
                  <div className="mb-2.5 flex flex-wrap gap-1.5">
                    {threads.map((thread) => (
                      <span
                        key={thread}
                        className="flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] py-1 pl-2.5 pr-1.5 text-[0.68rem] text-cream/85"
                      >
                        {thread}
                        <button
                          type="button"
                          onClick={() => removeThread(thread)}
                          className="rounded-full p-0.5 text-faint transition hover:bg-white/10 hover:text-cream"
                          aria-label={`Remove ${thread}`}
                        >
                          <X className="size-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                ) : null}
                <div className="flex items-center gap-2">
                  <input
                    className="min-w-0 flex-1 bg-transparent px-2 py-1 text-[0.8rem] text-cream outline-none placeholder:text-faint/80"
                    placeholder="A question the season still owes the listener…"
                    value={threadDraft}
                    onChange={(event) => setThreadDraft(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === ",") {
                        event.preventDefault();
                        addThread(threadDraft);
                      }
                    }}
                    maxLength={160}
                  />
                  <button
                    type="button"
                    onClick={() => addThread(threadDraft)}
                    disabled={!threadDraft.trim() || threads.length >= 8}
                    className="flex items-center gap-1 rounded-lg border border-white/10 px-2.5 py-1.5 text-[0.65rem] text-muted transition hover:border-amber/30 hover:text-cream disabled:opacity-30"
                  >
                    <Plus className="size-3" />
                    Add
                  </button>
                </div>
              </div>
              {suggestions.length ? (
                <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                  <span className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
                    Suggested
                  </span>
                  {suggestions.map((thread) => (
                    <button
                      key={thread}
                      type="button"
                      onClick={() => addThread(thread)}
                      className="rounded-full border border-dashed border-white/12 px-2.5 py-1 text-[0.64rem] text-muted transition hover:border-amber/30 hover:text-amber"
                    >
                      + {thread}
                    </button>
                  ))}
                </div>
              ) : null}
              <p className="mt-2 text-[0.64rem] text-faint">
                Up to eight loose threads from previous episodes. The continuity checker
                will hold you to them.
              </p>
            </div>
          </section>

          <section className="panel p-5 sm:p-6">
            <StepHeader
              index="04"
              title="The sound"
              hint="Pick the narration engine, the one voice that performs the whole episode, and how it performs."
            />

            <div className="mt-5 grid gap-2.5 sm:grid-cols-2">
              {providers.map((item) => {
                const active = item.id === provider;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => chooseProvider(item.id)}
                    aria-pressed={active}
                    className={cn(
                      "rounded-xl border p-4 text-left transition-all duration-300",
                      active
                        ? "border-amber/40 bg-[linear-gradient(160deg,rgba(233,184,114,0.1),rgba(201,122,82,0.03))]"
                        : "border-white/[0.07] bg-white/[0.015] hover:border-white/15 hover:bg-white/[0.03]",
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="font-mono text-[0.44rem] uppercase tracking-[0.14em] text-amber/70">
                        {item.model}
                      </span>
                      <span
                        className={cn(
                          "grid size-4 shrink-0 place-items-center rounded-full border",
                          active
                            ? "border-amber bg-amber text-ink"
                            : "border-white/15 text-transparent",
                        )}
                      >
                        <Check className="size-2.5" strokeWidth={3} />
                      </span>
                    </div>
                    <p className="display mt-1.5 text-[1.2rem] leading-tight text-cream">
                      {item.label}
                    </p>
                    <p className="mt-1 line-clamp-3 text-[0.67rem] leading-relaxed text-muted">
                      {item.description}
                    </p>
                    <p
                      className={cn(
                        "mt-2 font-mono text-[0.44rem] uppercase tracking-[0.1em]",
                        item.available ? "text-sage/80" : "text-amber/70",
                      )}
                    >
                      {voiceLabel(config, item.id, item.available, item.env_var)}
                    </p>
                  </button>
                );
              })}
            </div>

            {activeProvider &&
            !activeProvider.available &&
            config.features.key_mode &&
            config.features.key_mode !== "server" ? (
              <p className="mt-3 rounded-lg border border-amber/20 bg-amber/[0.04] px-3 py-2 text-[0.66rem] leading-relaxed text-amber/80">
                You have no {activeProvider.label} key yet.{" "}
                <Link href="/settings" className="underline underline-offset-2 hover:text-amber">
                  Add it in Settings
                </Link>{" "}
                or pick the other narration engine.
              </p>
            ) : activeProvider && !activeProvider.available ? (
              <p className="mt-3 rounded-lg border border-amber/20 bg-amber/[0.04] px-3 py-2 text-[0.66rem] leading-relaxed text-amber/80">
                No <span className="font-mono">{activeProvider.env_var}</span> is set. The
                episode still runs end to end, but narration renders as timed silence until
                a key is added or you switch provider.
              </p>
            ) : null}

            {activeProvider ? (
              <div className="mt-5">
                <p className="label">Narrator</p>
                <p className="-mt-0.5 mb-2 text-[0.62rem] text-faint">
                  Performs every role; register shifts per character.
                  {selectedSeries?.narrator_voices?.[provider] === narratorVoice
                    ? " This is the series voice."
                    : ""}
                </p>
                <VoicePicker
                  provider={activeProvider}
                  value={narratorVoice}
                  onChange={setNarratorVoice}
                  language={selectedSeries?.language ?? "en"}
                />
              </div>
            ) : null}

            {narrationStyles.length ? (
              <div className="mt-5">
                <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-faint">
                  Narration style
                </p>
                <div className="mt-2 grid gap-2.5 sm:grid-cols-3">
                  {narrationStyles.map((item) => {
                    const active = item.id === narrationStyle;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => setNarrationStyle(item.id)}
                        aria-pressed={active}
                        className={cn(
                          "rounded-xl border p-3.5 text-left transition-all duration-300",
                          active
                            ? "border-amber/40 bg-[linear-gradient(160deg,rgba(233,184,114,0.1),rgba(201,122,82,0.03))]"
                            : "border-white/[0.07] bg-white/[0.015] hover:border-white/15 hover:bg-white/[0.03]",
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[0.82rem] text-cream/90">{item.label}</span>
                          <span
                            className={cn(
                              "grid size-4 shrink-0 place-items-center rounded-full border",
                              active
                                ? "border-amber bg-amber text-ink"
                                : "border-white/15 text-transparent",
                            )}
                          >
                            <Check className="size-2.5" strokeWidth={3} />
                          </span>
                        </div>
                        <p className="mt-1 text-[0.66rem] leading-relaxed text-muted">
                          {item.description}
                        </p>
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}

            <label className="mt-5 flex cursor-pointer items-start gap-3 rounded-xl border border-white/[0.07] bg-white/[0.015] p-3.5 transition hover:border-white/15">
              <input
                type="checkbox"
                className="mt-0.5 size-4 accent-[#e9b872]"
                checked={announceSpeakers}
                onChange={(event) => setAnnounceSpeakers(event.target.checked)}
              />
              <span>
                <span className="block text-[0.82rem] text-cream/90">
                  Narrator announces who speaks
                </span>
                <span className="mt-0.5 block text-[0.66rem] leading-relaxed text-muted">
                  Before a character&apos;s line, the narrator says their name (“Mara.”) whenever
                  the speaker changes — unless the narration just named them.
                </span>
              </span>
            </label>

            {SERIES_LANGUAGES.filter(
              (item) => item.id !== (selectedSeries?.language ?? "en"),
            ).map((item) => (
              <label
                key={item.id}
                className="mt-2.5 flex cursor-pointer items-start gap-3 rounded-xl border border-white/[0.07] bg-white/[0.015] p-3.5 transition hover:border-white/15"
              >
                <input
                  type="checkbox"
                  className="mt-0.5 size-4 accent-[#e9b872]"
                  checked={alsoLanguages.includes(item.id)}
                  onChange={(event) =>
                    setAlsoLanguages((current) =>
                      event.target.checked
                        ? [...current, item.id]
                        : current.filter((id) => id !== item.id),
                    )
                  }
                />
                <span>
                  <span className="block text-[0.82rem] text-cream/90">
                    Also make this episode in {item.label}
                  </span>
                  <span className="mt-0.5 block text-[0.66rem] leading-relaxed text-muted">
                    Once you approve the finished episode, the same script is translated and
                    recorded in {item.label}. This uses about twice the voice credits.
                  </span>
                </span>
              </label>
            ))}

            <p className="mt-3 text-[0.64rem] leading-relaxed text-faint">
              One voice narrates the whole episode. The voice director shifts pitch, pace and
              register between characters instead of casting separate voices.
            </p>
          </section>
        </div>

        <aside className="space-y-4 xl:sticky xl:top-24">
          <div className="panel overflow-hidden">
            <div className="relative overflow-hidden border-b border-white/[0.07] p-5 sm:p-6">
              <div className="pointer-events-none absolute -right-16 -top-20 size-56 rounded-full bg-amber/[0.09] blur-3xl" />
              <div className="relative">
                <div className="flex items-center justify-between">
                  <p className="eyebrow text-amber/80">The brief</p>
                  <span className="flex items-center gap-1.5 font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
                    <Sparkles className="size-3 text-amber/60" />
                    {config.features.demo ? "Demo engine" : config.engine.model}
                  </span>
                </div>
                <p className="mt-3 font-mono text-[0.48rem] uppercase tracking-[0.14em] text-amber/70">
                  {selectedSeries?.title || "No series selected"}
                </p>
                <h2 className="display mt-1 text-[2rem] leading-[1.05] text-cream">
                  {resolvedFormula || "Untitled formula"}
                </h2>
                <p className="mt-1.5 text-[0.72rem] text-muted">
                  {tone || "No tone set"} · {length} minutes · ≈{" "}
                  {words.toLocaleString()} words
                </p>
                <p className="mt-1 font-mono text-[0.48rem] uppercase tracking-[0.12em] text-faint">
                  {activeProvider?.short_label ?? "Narrator"} ·{" "}
                  {narratorMeta?.name ?? "default voice"}
                  {narrationStyleMeta ? ` · ${narrationStyleMeta.label}` : ""}
                </p>

                <div className="mt-5 rounded-xl border border-white/[0.07] bg-black/25 p-3.5">
                  <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-faint">
                    The job
                  </p>
                  <p className="pretty mt-1.5 line-clamp-5 text-[0.74rem] leading-relaxed text-cream/70">
                    {goal.trim() || "The room is waiting for a sentence about what this episode must do."}
                  </p>
                </div>

                {threads.length ? (
                  <div className="mt-4">
                    <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-faint">
                      Open threads
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {threads.map((thread) => (
                        <span
                          key={thread}
                          className="rounded border border-white/[0.08] px-1.5 py-0.5 text-[0.6rem] text-muted"
                        >
                          {thread}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>
            </div>

            <div className="p-5">
              <button
                type="submit"
                disabled={!valid || submitting}
                className="inner-light flex h-11 w-full items-center justify-center gap-2.5 rounded-xl bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] text-[0.84rem] font-semibold text-ink shadow-[0_18px_40px_-20px_rgba(233,184,114,0.6)] transition hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {submitting ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : (
                  <ArrowRight className="size-4" />
                )}
                {submitting ? "Opening the room…" : "Send to the room"}
              </button>
              {submitError ? (
                <p className="mt-3 text-center text-[0.7rem] text-rose">{submitError}</p>
              ) : (
                <p className="mt-3 text-center text-[0.64rem] leading-relaxed text-faint">
                  You will be paged at the outline gate. Nothing ships without you.
                </p>
              )}
            </div>
          </div>

          <div className="panel-soft p-4">
            <p className="eyebrow mb-3">The route</p>
            <ol className="space-y-2">
              {[
                ["Brief", "formula, tone, threads"],
                ["Outline", "two candidates, scored"],
                ["Script", "write · continuity · polish"],
                ["Sound & picture", "TTS, Flux frames, cut"],
                ["Final", "package & canon"],
              ].map(([title, detail], index) => (
                <li key={title} className="flex items-start gap-2.5">
                  <span className="mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border border-white/10 font-mono text-[0.45rem] text-faint">
                    {index + 1}
                  </span>
                  <span>
                    <span className="text-[0.7rem] text-cream/80">{title}</span>
                    <span className="ml-1.5 text-[0.62rem] text-faint">{detail}</span>
                  </span>
                </li>
              ))}
            </ol>
            <p className="mt-3 border-t border-white/[0.06] pt-2.5 text-[0.62rem] leading-relaxed text-faint">
              {pluralize(config.pipeline.outline_candidates, "outline candidate")} per
              pass · critic pass at {config.pipeline.script_threshold}/10 ·{" "}
              {config.pipeline.max_scenes} frames per cut.
            </p>
          </div>
        </aside>
      </form>
    </div>
  );
}

function StepHeader({
  index,
  title,
  hint,
}: {
  index: string;
  title: string;
  hint: string;
}) {
  return (
    <div className="flex items-start gap-3.5">
      <span className="grid size-8 shrink-0 place-items-center rounded-lg border border-amber/20 bg-amber/[0.05] font-mono text-[0.6rem] text-amber">
        {index}
      </span>
      <div>
        <h2 className="display text-[1.4rem] leading-none text-cream">{title}</h2>
        <p className="mt-1.5 text-[0.72rem] text-muted">{hint}</p>
      </div>
    </div>
  );
}

function Meter({ label, value, tone }: { label: string; value: number; tone: "amber" | "ember" }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
        {label}
      </span>
      <span className="flex gap-[2px]">
        {Array.from({ length: 5 }).map((_, index) => (
          <span
            key={index}
            className={cn(
              "h-2 w-[3px] rounded-full",
              index < value
                ? tone === "amber"
                  ? "bg-amber/80"
                  : "bg-ember/80"
                : "bg-white/10",
            )}
          />
        ))}
      </span>
    </span>
  );
}

function BriefSkeleton() {
  return (
    <div className="pb-6">
      <div className="skeleton h-3 w-24" />
      <div className="skeleton mt-4 h-12 w-80 max-w-full" />
      <div className="skeleton mt-3 h-4 w-full max-w-lg" />
      <div className="mt-9 grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_390px]">
        <div className="space-y-8">
          <div className="panel p-6">
            <div className="skeleton h-8 w-44" />
            <div className="mt-5 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {Array.from({ length: 6 }).map((_, index) => (
                <div key={index} className="skeleton h-[128px] rounded-xl" />
              ))}
            </div>
          </div>
          <div className="panel p-6">
            <div className="skeleton h-8 w-44" />
            <div className="mt-5 skeleton h-40 rounded-xl" />
            <div className="mt-5 skeleton h-28 rounded-xl" />
          </div>
        </div>
        <div className="panel p-6">
          <div className="skeleton h-56 rounded-xl" />
        </div>
      </div>
    </div>
  );
}

/** Whose key would narrate with this engine, in words. */
function voiceLabel(
  config: StudioConfig,
  id: TTSProviderId,
  available: boolean,
  envVar: string,
): string {
  const sources = keySources(config.features, loadKeys());
  if (sources.mode === "server") return available ? "Key detected" : `Needs ${envVar}`;
  const source = sources.voice(id);
  if (source === "yours") return "Your key is set";
  if (source === "shared") return "Shared studio key";
  return "Add your key in Settings";
}
