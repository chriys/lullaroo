"use client";

import {
  ArrowRight,
  Check,
  Loader2,
  PenLine,
  Plus,
  Sparkles,
  X,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type FormEvent } from "react";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { useToast } from "@/components/ui/Toast";
import { api, errorMessage } from "@/lib/api";
import { cn, pluralize } from "@/lib/format";
import type { Formula, StudioConfig } from "@/lib/types";

export function BriefComposer() {
  const router = useRouter();
  const { toast } = useToast();

  const [config, setConfig] = useState<StudioConfig | null>(null);
  const [loadingConfig, setLoadingConfig] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [formulaId, setFormulaId] = useState<string>("");
  const [customMode, setCustomMode] = useState(false);
  const [customFormula, setCustomFormula] = useState("");
  const [goal, setGoal] = useState("");
  const [tone, setTone] = useState("");
  const [length, setLength] = useState(15);
  const [threads, setThreads] = useState<string[]>([]);
  const [threadDraft, setThreadDraft] = useState("");
  const [titleHint, setTitleHint] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  async function loadConfig() {
    setLoadingConfig(true);
    setLoadError(null);
    try {
      const next = await api.config();
      setConfig(next);
      const first = next.formulas[0];
      if (first) {
        setFormulaId(first.id);
        setGoal(first.default_goal);
        setTone(first.tone);
        setThreads(first.threads);
      }
      setLength(next.lengths.includes(15) ? 15 : next.lengths[0] ?? 15);
    } catch (error) {
      setLoadError(errorMessage(error));
    } finally {
      setLoadingConfig(false);
    }
  }

  useEffect(() => {
    void loadConfig();
  }, []);

  const selectedPreset: Formula | null =
    config?.formulas.find((preset) => preset.id === formulaId) ?? null;

  const resolvedFormula = customMode
    ? customFormula.trim()
    : selectedPreset
      ? selectedPreset.name
      : "";

  const words = Math.round(length * 150);
  const valid = resolvedFormula.length >= 2 && goal.trim().length >= 8 && tone.trim().length >= 2;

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
        formula: customMode ? customFormula.trim() : selectedPreset?.name ?? "",
        goal: goal.trim(),
        target_length_minutes: length,
        tone: tone.trim(),
        open_threads: threads,
        title_hint: titleHint.trim() || null,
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

  return (
    <div className="pb-6">
      <div className="max-w-2xl">
        <p className="eyebrow text-amber/80">New episode</p>
        <h1 className="display mt-3 text-[2.9rem] leading-[0.98] text-cream sm:text-[3.5rem]">
          Brief the <em className="italic text-amber-bright">room.</em>
        </h1>
        <p className="pretty mt-3 text-[0.88rem] leading-relaxed text-muted">
          Five decisions and the room takes it from there: architect, plotter, writer,
          continuity, voice, picture. You hold every gate.
        </p>
      </div>

      <form onSubmit={onSubmit} className="mt-9 grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_390px]">
        <div className="space-y-8">
          <section className="panel p-5 sm:p-6">
            <StepHeader
              index="01"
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
              index="02"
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
                <h2 className="display mt-3 text-[2rem] leading-[1.05] text-cream">
                  {resolvedFormula || "Untitled formula"}
                </h2>
                <p className="mt-1.5 text-[0.72rem] text-muted">
                  {tone || "No tone set"} · {length} minutes · ≈{" "}
                  {words.toLocaleString()} words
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
