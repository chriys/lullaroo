"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Flame,
  Heart,
  PenLine,
  RefreshCw,
  Sparkles,
  Wand2,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { KeysNotice } from "@/components/settings/KeysNotice";
import { VoicePicker } from "@/components/voices/VoicePicker";
import { useNarrationConfig } from "@/hooks/useNarrationConfig";
import { Button } from "@/components/ui/Button";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { ScoreRing } from "@/components/ui/ScoreRing";
import { useToast } from "@/components/ui/Toast";
import { api, errorMessage } from "@/lib/api";
import { cn, pluralize } from "@/lib/format";
import { SERIES_LANGUAGES, type GenreEngine, type SeriesConcept, type SeriesLanguage } from "@/lib/types";

const STEPS = ["Engine", "Shape", "Concepts", "Greenlight"];
const STORY_STEPS = ["Your story", "Shape", "Check", "Greenlight"];

const STORY_MIN = 80;
const STORY_MAX = 12000;

const LENGTHS = [10, 12, 15, 18, 20, 25];
const SEASONS = [6, 8, 10, 12];
const STORY_SEASONS = [1, 2, 3, 4, 6, 8];

export function SeriesWizard() {
  const router = useRouter();
  const { toast } = useToast();
  const [genres, setGenres] = useState<GenreEngine[]>([]);
  const [lastReviewed, setLastReviewed] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [step, setStep] = useState(0);
  const [mode, setMode] = useState<"engine" | "story">("engine");
  const own = mode === "story";
  const [story, setStory] = useState("");
  const [storyTitle, setStoryTitle] = useState("");
  const [engineId, setEngineId] = useState("");
  const [audience, setAudience] = useState("Gen Z · 18–24");
  const [platform, setPlatform] = useState("Serialized audio drama");
  const [length, setLength] = useState(15);
  const [seasonLength, setSeasonLength] = useState(8);
  const [heat, setHeat] = useState(3);
  const [tension, setTension] = useState(4);
  const [humor, setHumor] = useState(1);
  const [notes, setNotes] = useState("");
  const [language, setLanguage] = useState<SeriesLanguage>("en");

  const [concepts, setConcepts] = useState<SeriesConcept[]>([]);
  const [selected, setSelected] = useState(0);
  const [generating, setGenerating] = useState(false);
  const [creating, setCreating] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const narration = useNarrationConfig();
  const narrationProvider =
    narration.providers.find((item) => item.id === narration.defaultProvider) ??
    narration.providers[0] ??
    null;
  const [narratorVoice, setNarratorVoice] = useState("");
  const chosenVoice =
    narratorVoice || narrationProvider?.default_voice || narrationProvider?.voices[0]?.id || "";

  async function load() {
    setLoading(true);
    setLoadError(null);
    try {
      const result = await api.genres();
      setGenres(result.genres);
      setLastReviewed(result.last_reviewed);
      if (result.genres[0] && !engineId) {
        const first = result.genres[0];
        setEngineId(first.id);
        applyEngineDefaults(first);
      }
    } catch (error) {
      setLoadError(errorMessage(error));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const engine = useMemo(
    () => genres.find((item) => item.id === engineId) ?? null,
    [genres, engineId],
  );
  const concept = concepts[selected] ?? null;

  function applyEngineDefaults(next: GenreEngine) {
    setLength(next.target_length_minutes);
    setSeasonLength(next.season_length);
    setHeat(next.heat);
    setTension(next.tension);
    setHumor(next.humor);
  }

  function chooseEngine(next: GenreEngine) {
    setEngineId(next.id);
    applyEngineDefaults(next);
    setConcepts([]);
  }

  function chooseMode(next: "engine" | "story") {
    if (next === mode) return;
    setMode(next);
    setConcepts([]);
    setActionError(null);
    if (next === "story") {
      setAudience("Everyone");
      setLength(10);
      setSeasonLength(1);
    } else {
      setAudience("Gen Z · 18–24");
      if (engine) applyEngineDefaults(engine);
    }
  }

  async function shapeStory() {
    setGenerating(true);
    setActionError(null);
    try {
      const result = await api.shapeOwnStory({
        story: story.trim(),
        title: storyTitle.trim(),
        audience,
        platform,
        target_length_minutes: length,
        season_length: seasonLength,
        notes: notes.trim(),
        language,
      });
      setConcepts([result.concept]);
      setSelected(0);
      setStep(2);
    } catch (error) {
      setActionError(errorMessage(error));
    } finally {
      setGenerating(false);
    }
  }

  async function generate() {
    if (own) return shapeStory();
    if (!engine) return;
    setGenerating(true);
    setActionError(null);
    try {
      const result = await api.generateSeriesIdeas({
        engine_ids: [engine.id],
        audience,
        platform,
        target_length_minutes: length,
        season_length: seasonLength,
        heat,
        tension,
        humor,
        notes: notes.trim(),
        language,
      });
      setConcepts(result.concepts);
      setSelected(0);
      setStep(2);
    } catch (error) {
      setActionError(errorMessage(error));
    } finally {
      setGenerating(false);
    }
  }

  async function greenlight() {
    if (!concept) return;
    setCreating(true);
    setActionError(null);
    try {
      const result = await api.createSeries(
        concept,
        narrationProvider && chosenVoice
          ? { tts_provider: narrationProvider.id, narrator_voice: chosenVoice }
          : null,
      );
      toast({
        title: "Series greenlit.",
        description: `${result.series.title} is in the room. Brief its first episode next.`,
        tone: "success",
      });
      router.push(`/series/${result.series.id}`);
    } catch (error) {
      setCreating(false);
      setActionError(errorMessage(error));
      toast({ title: "The greenlight did not land.", description: errorMessage(error), tone: "error" });
    }
  }

  if (loadError) {
    return (
      <div className="mx-auto max-w-2xl pt-10">
        <ErrorPanel message={loadError} onRetry={() => void load()} />
      </div>
    );
  }
  if (loading) return <WizardSkeleton />;

  return (
    <div className="pb-6">
      <div className="max-w-3xl">
        <p className="eyebrow text-amber/80">New series · the greenlight room</p>
        <h1 className="display mt-3 text-[2.7rem] leading-[0.98] text-cream sm:text-[3.5rem]">
          {own ? "Tell your story." : "Pick the engine."}{" "}
          <em className="italic text-amber-bright">
            {own ? "We keep it yours." : "Build the world."}
          </em>
        </h1>
        <p className="pretty mt-3 max-w-2xl text-[0.88rem] leading-relaxed text-muted">
          {own
            ? "Write something you lived or imagined, in your own words. The room turns it into episodes and keeps its people, events and ending as you tell them."
            : "A genre engine gives the room a promise, a season question and a repeatable episode loop. Choose one, shape it, then greenlight a concept into bibles."}
        </p>
      </div>

      <KeysNotice needs={{ llm: true }} className="mt-6 max-w-3xl" />

      <div className="mt-8 flex items-center gap-1 overflow-x-auto rounded-2xl border border-white/[0.07] bg-white/[0.018] p-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {(own ? STORY_STEPS : STEPS).map((label, index) => {
          const active = index === step;
          const done = index < step;
          return (
            <button
              key={label}
              type="button"
              onClick={() => {
                if (index < step) setStep(index);
              }}
              disabled={index > step}
              className={cn(
                "flex shrink-0 items-center gap-2 rounded-xl px-3 py-2 text-[0.72rem] transition",
                active
                  ? "bg-white/[0.07] text-cream"
                  : done
                    ? "text-muted hover:bg-white/[0.03]"
                    : "text-faint/60",
              )}
            >
              <span
                className={cn(
                  "grid size-5 place-items-center rounded-full border font-mono text-[0.44rem]",
                  active
                    ? "border-amber/40 bg-amber/[0.08] text-amber"
                    : done
                      ? "border-sage/30 text-sage"
                      : "border-white/10 text-faint",
                )}
              >
                {done ? <Check className="size-2.5" /> : index + 1}
              </span>
              {label}
            </button>
          );
        })}
      </div>

      <div className="mt-6 grid items-start gap-7 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0">
          <AnimatePresence mode="wait">
            <motion.div
              key={step}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.22 }}
            >
              {step === 0 ? (
                <div className="mb-4 grid gap-2.5 sm:grid-cols-2">
                  {(
                    [
                      ["engine", "Start from a genre", "The room invents a world for you.", Wand2],
                      ["story", "Tell my own story", "Lived or imagined, in your words.", PenLine],
                    ] as const
                  ).map(([id, title, hint, Icon]) => (
                    <button
                      key={id}
                      type="button"
                      aria-pressed={mode === id}
                      onClick={() => chooseMode(id)}
                      className={cn(
                        "flex items-center gap-3 rounded-xl border p-4 text-left transition",
                        mode === id
                          ? "border-amber/40 bg-amber/[0.07]"
                          : "border-white/[0.07] bg-white/[0.015] hover:border-white/15",
                      )}
                    >
                      <Icon className="size-4 shrink-0 text-amber" />
                      <span>
                        <span className="block text-[0.86rem] text-cream">{title}</span>
                        <span className="mt-0.5 block text-[0.68rem] text-muted">{hint}</span>
                      </span>
                    </button>
                  ))}
                </div>
              ) : null}

              {step === 0 && own ? (
                <section className="panel p-5 sm:p-6">
                  <StepHeader
                    index="01"
                    title="Your story"
                    hint="Tell it as you would to a friend: who, where, what happened, how it ends. No need to write it well."
                  />
                  <div className="mt-6">
                    <Choice
                      label="Language of the episodes"
                      options={SERIES_LANGUAGES.map((item) => ({ value: item.id, label: item.label }))}
                      value={language}
                      onChange={setLanguage}
                    />
                  </div>
                  <div className="mt-5">
                    <label className="label" htmlFor="own-title">
                      Title <span className="normal-case tracking-normal">(optional)</span>
                    </label>
                    <input
                      id="own-title"
                      className="field"
                      value={storyTitle}
                      onChange={(event) => setStoryTitle(event.target.value)}
                      maxLength={140}
                      placeholder="Leave empty and the room proposes one"
                    />
                  </div>
                  <div className="mt-5">
                    <div className="flex items-baseline justify-between">
                      <label className="label" htmlFor="own-story">
                        The story
                      </label>
                      <span className="font-mono text-[0.55rem] text-faint">
                        {story.trim().length.toLocaleString()}/{STORY_MAX.toLocaleString()}
                      </span>
                    </div>
                    <textarea
                      id="own-story"
                      className="field min-h-[280px] resize-y leading-relaxed"
                      value={story}
                      onChange={(event) => setStory(event.target.value)}
                      maxLength={STORY_MAX}
                      placeholder="The summer I turned twelve, my grandfather took me to the lighthouse…"
                    />
                    {story.trim() && story.trim().length < STORY_MIN ? (
                      <p className="mt-1.5 text-[0.68rem] text-muted">
                        Add a few more sentences so the room has something to follow.
                      </p>
                    ) : null}
                  </div>
                  <div className="mt-6 flex justify-end border-t border-white/[0.07] pt-4">
                    <Button
                      variant="primary"
                      size="md"
                      disabled={story.trim().length < STORY_MIN}
                      onClick={() => setStep(1)}
                      icon={<ArrowRight className="size-4" />}
                    >
                      Choose the length
                    </Button>
                  </div>
                </section>
              ) : null}

              {step === 0 && !own ? (
                <section className="panel p-5 sm:p-6">
                  <div className="flex items-start justify-between gap-4">
                    <StepHeader
                      index="01"
                      title="Choose a genre engine"
                      hint="Each engine is a repeatable machine, not a label. Pick the promise you want to keep."
                    />
                  </div>
                  <div className="mt-5 grid gap-2.5 sm:grid-cols-2">
                    {genres.map((item) => {
                      const active = item.id === engineId;
                      return (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => chooseEngine(item)}
                          aria-pressed={active}
                          className={cn(
                            "group rounded-xl border p-4 text-left transition-all duration-300",
                            active
                              ? "border-amber/40 bg-[linear-gradient(160deg,rgba(233,184,114,0.1),rgba(201,122,82,0.03))] shadow-[0_20px_40px_-30px_rgba(233,184,114,0.4)]"
                              : "border-white/[0.07] bg-white/[0.015] hover:border-white/15 hover:bg-white/[0.03]",
                          )}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-mono text-[0.46rem] uppercase tracking-[0.14em] text-amber/70">
                              {item.genre}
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
                          <p className="display mt-2 text-[1.16rem] leading-tight text-cream">
                            {item.name}
                          </p>
                          <p className="pretty mt-1.5 text-[0.7rem] leading-relaxed text-cream/60">
                            {item.promise}
                          </p>
                          <p className="mt-2 line-clamp-2 text-[0.62rem] leading-relaxed text-faint">
                            {item.tagline}
                          </p>
                          <div className="mt-3 flex items-center gap-3 border-t border-white/[0.06] pt-2.5">
                            <MiniMeter label="Heat" value={item.heat} />
                            <MiniMeter label="Tension" value={item.tension} />
                            <span className="ml-auto font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">
                              {item.season_length} eps
                            </span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                  {engine ? (
                    <div className="mt-5 rounded-xl border border-amber/15 bg-amber/[0.035] p-4">
                      <p className="eyebrow text-amber/80">Why this engine can travel</p>
                      <p className="pretty mt-1.5 text-[0.76rem] leading-relaxed text-cream/70">
                        {engine.why_now}
                      </p>
                      <p className="mt-2 text-[0.68rem] leading-relaxed text-faint">
                        Season question: {engine.season_question}
                      </p>
                    </div>
                  ) : null}

                  <div className="mt-6 flex items-center justify-between gap-3 border-t border-white/[0.07] pt-4">
                    <span className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
                      {genres.length} engines · curated
                    </span>
                    <Button
                      variant="primary"
                      size="md"
                      disabled={!engine}
                      onClick={() => setStep(1)}
                      icon={<ArrowRight className="size-4" />}
                    >
                      Shape the season
                    </Button>
                  </div>
                </section>
              ) : null}

              {step === 1 ? (
                <section className="panel p-5 sm:p-6">
                  <StepHeader
                    index="02"
                    title={own ? "Choose the length" : "Shape the audience and the format"}
                    hint="These are defaults for every episode. The bible can change later."
                  />
                  {own ? null : (
                    <div className="mt-6">
                      <Choice
                        label="Language — the story, dialogue and voices"
                        options={SERIES_LANGUAGES.map((item) => ({ value: item.id, label: item.label }))}
                        value={language}
                        onChange={(value) => {
                          setLanguage(value);
                          setConcepts([]);
                        }}
                      />
                    </div>
                  )}
                  <div className="mt-5 grid gap-5 sm:grid-cols-2">
                    <div>
                      <label className="label" htmlFor="series-audience">
                        Audience
                      </label>
                      <input
                        id="series-audience"
                        className="field"
                        value={audience}
                        onChange={(event) => setAudience(event.target.value)}
                        maxLength={120}
                      />
                    </div>
                    <div>
                      <label className="label" htmlFor="series-platform">
                        Platform
                      </label>
                      <input
                        id="series-platform"
                        className="field"
                        value={platform}
                        onChange={(event) => setPlatform(event.target.value)}
                        maxLength={120}
                      />
                    </div>
                  </div>

                  <div className="mt-5 grid gap-5 sm:grid-cols-2">
                    <Choice
                      label="Episode length"
                      options={LENGTHS.map((value) => ({ value, label: `${value} min` }))}
                      value={length}
                      onChange={setLength}
                    />
                    <Choice
                      label={own ? "Told in" : "Season length"}
                      options={(own ? STORY_SEASONS : SEASONS).map((value) => ({
                        value,
                        label: value === 1 ? "1 ep" : `${value} eps`,
                      }))}
                      value={seasonLength}
                      onChange={setSeasonLength}
                    />
                  </div>

                  {own ? null : (
                    <div className="mt-6 grid gap-3 sm:grid-cols-3">
                      <Slider label="Heat" value={heat} onChange={setHeat} icon={<Flame className="size-3" />} />
                      <Slider label="Tension" value={tension} onChange={setTension} icon={<Sparkles className="size-3" />} />
                      <Slider label="Humour" value={humor} onChange={setHumor} icon={<Heart className="size-3" />} />
                    </div>
                  )}

                  <div className="mt-6">
                    <label className="label" htmlFor="series-notes">
                      Director notes <span className="normal-case tracking-normal">(optional)</span>
                    </label>
                    <textarea
                      id="series-notes"
                      className="field min-h-[108px] resize-y"
                      value={notes}
                      onChange={(event) => setNotes(event.target.value)}
                      maxLength={2000}
                      placeholder={
                        own
                          ? "What matters most to you, what to keep discreet, the mood you want…"
                          : "A setting, a lead dynamic, a thing you are tired of seeing…"
                      }
                    />
                  </div>

                  <div className="mt-6 flex items-center justify-between gap-3 border-t border-white/[0.07] pt-4">
                    <button
                      type="button"
                      onClick={() => setStep(0)}
                      className="flex items-center gap-1.5 text-[0.72rem] text-muted transition hover:text-cream"
                    >
                      <ArrowLeft className="size-3.5" />
                      Back
                    </button>
                    <Button
                      variant="primary"
                      size="md"
                      loading={generating}
                      onClick={() => void generate()}
                      icon={!generating ? <Wand2 className="size-4" /> : undefined}
                    >
                      {own
                        ? generating
                          ? "The room is reading…"
                          : "Prepare my story"
                        : generating
                          ? "The room is imagining…"
                          : "Generate three concepts"}
                    </Button>
                  </div>
                  {actionError ? (
                    <p className="mt-3 text-right text-[0.7rem] text-rose">{actionError}</p>
                  ) : null}
                </section>
              ) : null}

              {step === 2 ? (
                <section className="panel p-5 sm:p-6">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <StepHeader
                      index="03"
                      title={own ? "Is this your story?" : "Choose the concept"}
                      hint={
                        own
                          ? "Check the people, the facts and how it is split into episodes. Go back to correct the story, or edit everything later in the bibles."
                          : "Three different angles on the same engine. Pick the one with the sharpest promise."
                      }
                    />
                    <Button
                      variant="ghost"
                      size="sm"
                      loading={generating}
                      onClick={() => void generate()}
                      icon={<RefreshCw className="size-3.5" />}
                    >
                      Another pass
                    </Button>
                  </div>

                  <div className="mt-5 space-y-2.5">
                    {concepts.map((item, index) => {
                      const active = index === selected;
                      return (
                        <button
                          key={`${item.title}-${index}`}
                          type="button"
                          onClick={() => setSelected(index)}
                          className={cn(
                            "w-full rounded-xl border p-4 text-left transition-all duration-300",
                            active
                              ? "border-amber/40 bg-[linear-gradient(160deg,rgba(233,184,114,0.1),rgba(201,122,82,0.03))]"
                              : "border-white/[0.07] bg-white/[0.015] hover:border-white/15",
                          )}
                        >
                          <div className="flex items-start justify-between gap-4">
                            <div className="min-w-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-mono text-[0.44rem] uppercase tracking-[0.14em] text-amber/70">
                                  {own ? "Your story" : `Concept ${index + 1}`}
                                </span>
                                <span className="font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">
                                  {own ? item.genre : item.engine_id}
                                </span>
                              </div>
                              <p className="display mt-1.5 text-[1.45rem] leading-tight text-cream">
                                {item.title}
                              </p>
                              <p className="pretty mt-1 text-[0.76rem] leading-relaxed text-cream/65">
                                {item.promise}
                              </p>
                              <p className="mt-1.5 line-clamp-2 text-[0.68rem] leading-relaxed text-faint">
                                {item.premise}
                              </p>
                            </div>
                            {item.scores ? (
                              <ScoreRing score={item.scores.overall} size={58} label="fit" />
                            ) : null}
                          </div>
                          <div className="mt-3 flex flex-wrap gap-1.5 border-t border-white/[0.06] pt-2.5">
                            {item.tropes.slice(0, 5).map((trope) => (
                              <span
                                key={trope}
                                className="rounded-full border border-white/[0.08] px-2 py-0.5 font-mono text-[0.42rem] uppercase tracking-[0.06em] text-faint"
                              >
                                {trope}
                              </span>
                            ))}
                          </div>
                        </button>
                      );
                    })}
                  </div>

                  {concept ? <ConceptDetail concept={concept} /> : null}

                  <div className="mt-6 flex items-center justify-between gap-3 border-t border-white/[0.07] pt-4">
                    <button
                      type="button"
                      onClick={() => setStep(1)}
                      className="flex items-center gap-1.5 text-[0.72rem] text-muted transition hover:text-cream"
                    >
                      <ArrowLeft className="size-3.5" />
                      Back
                    </button>
                    <Button
                      variant="primary"
                      size="md"
                      disabled={!concept}
                      onClick={() => setStep(3)}
                      icon={<ArrowRight className="size-4" />}
                    >
                      {own ? "Yes, that is my story" : "Greenlight this world"}
                    </Button>
                  </div>
                </section>
              ) : null}

              {step === 3 && concept ? (
                <section className="panel p-5 sm:p-6">
                  <StepHeader
                    index="04"
                    title="Greenlight"
                    hint="The bibles are assembled from this concept. You can edit every field after."
                  />
                  <div className="mt-6 rounded-2xl border border-amber/20 bg-[linear-gradient(160deg,rgba(233,184,114,0.09),rgba(201,122,82,0.02))] p-5 sm:p-6">
                    <div className="flex flex-wrap items-start justify-between gap-4">
                      <div>
                        <p className="eyebrow text-amber/80">{concept.genre}</p>
                        <h2 className="display mt-2 text-[2rem] leading-[1] text-cream">
                          {concept.title}
                        </h2>
                        <p className="pretty mt-2 max-w-xl text-[0.84rem] leading-relaxed text-cream/65">
                          {concept.promise}
                        </p>
                      </div>
                      {concept.scores ? (
                        <ScoreRing score={concept.scores.overall} size={78} label="fit" />
                      ) : null}
                    </div>
                    <div className="mt-5 grid gap-4 border-t border-white/[0.08] pt-4 sm:grid-cols-2">
                      <div>
                        <p className="eyebrow">Season question</p>
                        <p className="pretty mt-1.5 text-[0.78rem] leading-relaxed text-cream/70">
                          {concept.season_question}
                        </p>
                      </div>
                      <div>
                        <p className="eyebrow">Episode loop</p>
                        <p className="pretty mt-1.5 text-[0.78rem] leading-relaxed text-cream/70">
                          {concept.episode_loop}
                        </p>
                      </div>
                    </div>
                    <div className="mt-4 grid gap-2 sm:grid-cols-2">
                      {concept.leads.map((lead) => (
                        <div
                          key={lead.name}
                          className="rounded-xl border border-white/[0.07] bg-black/20 p-3"
                        >
                          <p className="text-[0.8rem] text-cream">{lead.name}</p>
                          <p className="mt-0.5 font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">
                            {[lead.archetype, lead.age].filter(Boolean).join(" · ")}
                          </p>
                          <p className="pretty mt-1.5 line-clamp-2 text-[0.66rem] leading-relaxed text-muted">
                            {lead.chemistry}
                          </p>
                        </div>
                      ))}
                    </div>
                    <div className="mt-4 flex flex-wrap gap-1.5">
                      {concept.tropes.map((trope) => (
                        <span
                          key={trope}
                          className="rounded-full border border-amber/15 bg-amber/[0.04] px-2 py-0.5 font-mono text-[0.44rem] uppercase tracking-[0.06em] text-amber/70"
                        >
                          {trope}
                        </span>
                      ))}
                    </div>
                  </div>

                  {narrationProvider ? (
                    <div className="mt-6">
                      <p className="eyebrow">Series narrator</p>
                      <p className="mt-1 mb-3 text-[0.7rem] leading-relaxed text-muted">
                        One voice tells every episode. Press play to hear each one read a line
                        in {concept.language === "fr" ? "French" : "English"}, then pick yours.
                        You can change it later in the bibles.
                      </p>
                      <VoicePicker
                        provider={narrationProvider}
                        value={chosenVoice}
                        onChange={setNarratorVoice}
                        language={concept.language ?? language}
                      />
                    </div>
                  ) : null}

                  {actionError ? (
                    <p className="mt-4 text-[0.72rem] text-rose">{actionError}</p>
                  ) : null}

                  <div className="mt-6 flex items-center justify-between gap-3 border-t border-white/[0.07] pt-4">
                    <button
                      type="button"
                      onClick={() => setStep(2)}
                      className="flex items-center gap-1.5 text-[0.72rem] text-muted transition hover:text-cream"
                    >
                      <ArrowLeft className="size-3.5" />
                      Back
                    </button>
                    <Button
                      variant="primary"
                      size="lg"
                      loading={creating}
                      onClick={() => void greenlight()}
                      icon={!creating ? <Sparkles className="size-4" /> : undefined}
                    >
                      {creating ? "Writing the bibles…" : "Greenlight the series"}
                    </Button>
                  </div>
                </section>
              ) : null}
            </motion.div>
          </AnimatePresence>
        </div>

        <aside className="space-y-4 xl:sticky xl:top-24">
          <div className="panel overflow-hidden">
            <div className="relative overflow-hidden border-b border-white/[0.07] p-5">
              <div className="pointer-events-none absolute -right-16 -top-20 size-56 rounded-full bg-amber/[0.09] blur-3xl" />
              <div className="relative">
                <p className="eyebrow text-amber/80">The greenlight</p>
                <h2 className="display mt-2 text-[1.5rem] leading-tight text-cream">
                  {concept?.title || (own ? storyTitle || "Your story" : engine?.name || "Choose an engine")}
                </h2>
                <p className="mt-1.5 text-[0.7rem] text-muted">
                  {own ? "Own story" : engine?.genre || "The room is waiting"} · {length} min ·{" "}
                  {pluralize(seasonLength, "episode")}
                </p>
                <div className={cn("mt-4 flex flex-wrap gap-2", own && "hidden")}>
                  <MiniPill icon={<Flame className="size-2.5" />} label={`Heat ${heat}`} />
                  <MiniPill icon={<Sparkles className="size-2.5" />} label={`Tension ${tension}`} />
                  <MiniPill icon={<Heart className="size-2.5" />} label={`Humour ${humor}`} />
                </div>
                <p className="pretty mt-4 text-[0.72rem] leading-relaxed text-cream/60">
                  {concept?.promise ||
                    (own
                      ? "Its people, events, order and ending stay as you tell them."
                      : engine?.promise || "Pick the promise you want to keep.")}
                </p>
              </div>
            </div>
            <div className="p-4">
              <p className="font-mono text-[0.46rem] uppercase leading-relaxed tracking-[0.12em] text-faint/70">
                {own
                  ? "The story is sent to your writing model to prepare the episodes. If it is about real people, change the names they would not want to hear."
                  : "Genre engines are curated hypotheses, not viral guarantees. The room still has to earn the hook, the chemistry and the cliffhanger."}
              </p>
              {lastReviewed && !own ? (
                <p className="mt-2 font-mono text-[0.42rem] uppercase tracking-[0.12em] text-faint/50">
                  Catalog reviewed {lastReviewed}
                </p>
              ) : null}
            </div>
          </div>

          <div className="panel-soft p-4">
            <p className="eyebrow mb-3">What happens next</p>
            <ol className="space-y-2.5">
              {[
                ["Bibles", "series, cast, world rules and season arc"],
                ["First brief", "a season-aware episode goal"],
                ["The room", "outline, script, sound, picture"],
                ["You", "four gates. nothing ships without you"],
              ].map(([title, detail], index) => (
                <li key={title} className="flex items-start gap-2.5">
                  <span className="mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border border-white/10 font-mono text-[0.44rem] text-faint">
                    {index + 1}
                  </span>
                  <span>
                    <span className="text-[0.7rem] text-cream/80">{title}</span>
                    <span className="ml-1.5 text-[0.62rem] text-faint">{detail}</span>
                  </span>
                </li>
              ))}
            </ol>
          </div>
        </aside>
      </div>
    </div>
  );
}

function StepHeader({ index, title, hint }: { index: string; title: string; hint: string }) {
  return (
    <div className="flex items-start gap-3.5">
      <span className="grid size-8 shrink-0 place-items-center rounded-lg border border-amber/20 bg-amber/[0.05] font-mono text-[0.6rem] text-amber">
        {index}
      </span>
      <div>
        <h2 className="display text-[1.4rem] leading-none text-cream">{title}</h2>
        <p className="mt-1.5 max-w-xl text-[0.72rem] leading-relaxed text-muted">{hint}</p>
      </div>
    </div>
  );
}

function MiniMeter({ label, value }: { label: string; value: number }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className="font-mono text-[0.42rem] uppercase tracking-[0.1em] text-faint">
        {label}
      </span>
      <span className="flex gap-[2px]">
        {Array.from({ length: 5 }).map((_, index) => (
          <span
            key={index}
            className={cn(
              "h-1.5 w-[3px] rounded-full",
              index < value ? "bg-amber/75" : "bg-white/10",
            )}
          />
        ))}
      </span>
    </span>
  );
}

function MiniPill({ icon, label }: { icon: ReactNode; label: string }) {
  return (
    <span className="flex items-center gap-1.5 rounded-full border border-white/10 px-2 py-1 font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">
      <span className="text-amber/70">{icon}</span>
      {label}
    </span>
  );
}

function Choice<T extends string | number>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: Array<{ value: T; label: string }>;
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div>
      <span className="label">{label}</span>
      <div className="flex gap-1.5 rounded-xl border border-white/[0.08] bg-black/25 p-1">
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            onClick={() => onChange(option.value)}
            className={cn(
              "flex-1 rounded-lg py-2 font-mono text-[0.58rem] uppercase tracking-[0.06em] transition",
              option.value === value
                ? "bg-gradient-to-b from-amber-bright to-amber text-ink"
                : "text-muted hover:bg-white/[0.04] hover:text-cream",
            )}
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  );
}

function Slider({
  label,
  value,
  onChange,
  icon,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  icon: ReactNode;
}) {
  return (
    <label className="rounded-xl border border-white/[0.07] bg-black/20 p-3">
      <span className="flex items-center gap-1.5 font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
        <span className="text-amber/60">{icon}</span>
        {label}
      </span>
      <input
        type="range"
        min={0}
        max={5}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        className="mt-2 w-full accent-[#e9b872]"
      />
      <span className="mt-1 block text-right font-mono text-[0.52rem] text-amber/80">
        {value}/5
      </span>
    </label>
  );
}

function ConceptDetail({ concept }: { concept: SeriesConcept }) {
  return (
    <div className="mt-4 space-y-4 rounded-2xl border border-white/[0.08] bg-black/20 p-4 sm:p-5">
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <p className="eyebrow text-amber/80">The promise</p>
          <p className="pretty mt-1.5 text-[0.8rem] leading-relaxed text-cream/75">
            {concept.promise}
          </p>
          <p className="pretty mt-2 text-[0.7rem] leading-relaxed text-muted">
            {concept.premise}
          </p>
        </div>
        <div>
          <p className="eyebrow text-amber/80">
            {concept.source_story ? "Tone and audience" : "Why it can travel"}
          </p>
          <p className="pretty mt-1.5 text-[0.74rem] leading-relaxed text-cream/70">
            {concept.source_story ? concept.tone : concept.why_now}
          </p>
          <p className="mt-2 font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">
            {concept.audience} · {concept.platform}
            {concept.language === "fr" ? " · Français" : ""}
          </p>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        {concept.leads.map((lead) => (
          <div key={lead.name} className="rounded-xl border border-white/[0.07] bg-white/[0.015] p-3">
            <p className="text-[0.8rem] text-cream">{lead.name}</p>
            <p className="mt-0.5 font-mono text-[0.42rem] uppercase tracking-[0.1em] text-faint">
              {[lead.role, lead.age, lead.archetype].filter(Boolean).join(" · ")}
            </p>
            <p className="mt-1.5 text-[0.66rem] leading-relaxed text-muted">{lead.chemistry}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-4 border-t border-white/[0.07] pt-4 sm:grid-cols-2">
        <div>
          <p className="eyebrow">Season arc</p>
          <ol className="mt-2 space-y-1.5">
            {concept.season_arc.map((beat, index) => (
              <li key={`${index}-${beat.slice(0, 10)}`} className="flex gap-2 text-[0.66rem] leading-relaxed text-muted">
                <span className="font-mono text-[0.44rem] text-amber/60">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span>{beat}</span>
              </li>
            ))}
          </ol>
        </div>
        <div>
          <p className="eyebrow">{concept.source_story ? "Facts to respect" : "World rules"}</p>
          <ul className="mt-2 space-y-1.5">
            {concept.world_rules.map((rule) => (
              <li key={rule} className="flex gap-2 text-[0.66rem] leading-relaxed text-muted">
                <span className="mt-[5px] size-1 shrink-0 rounded-full bg-amber/50" />
                <span>{rule}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 border-t border-white/[0.07] pt-3">
        <span className="font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">
          {pluralize(concept.target_length_minutes, "minute")} · {concept.season_length} eps ·{" "}
          {concept.rating}
        </span>
        <span className="ml-auto flex flex-wrap gap-1.5">
          {concept.tropes.slice(0, 6).map((trope) => (
            <span
              key={trope}
              className="rounded-full border border-white/[0.08] px-2 py-0.5 font-mono text-[0.4rem] uppercase tracking-[0.06em] text-faint"
            >
              {trope}
            </span>
          ))}
        </span>
      </div>
    </div>
  );
}

function WizardSkeleton() {
  return (
    <div className="pb-6">
      <div className="skeleton h-3 w-40" />
      <div className="skeleton mt-4 h-12 w-2/3" />
      <div className="skeleton mt-3 h-4 w-1/2" />
      <div className="mt-8 skeleton h-12 w-full rounded-xl" />
      <div className="mt-6 grid gap-2.5 sm:grid-cols-2">
        {Array.from({ length: 6 }).map((_, index) => (
          <div key={index} className="skeleton h-40 rounded-xl" />
        ))}
      </div>
    </div>
  );
}
