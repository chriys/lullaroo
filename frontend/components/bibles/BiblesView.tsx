"use client";

import {
  ArrowLeft,
  BookOpenText,
  Check,
  Loader2,
  Plus,
  Quote,
  Save,
  ScrollText,
  Users,
  X,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import { VoicePicker } from "@/components/voices/VoicePicker";
import { Badge } from "@/components/ui/Badge";
import { useNarrationConfig } from "@/hooks/useNarrationConfig";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { useToast } from "@/components/ui/Toast";
import { api, errorMessage } from "@/lib/api";
import { cn, initials, pluralize, relativeTime } from "@/lib/format";
import {
  SERIES_LANGUAGES,
  type BiblesResponse,
  type Character,
  type SeriesBible,
  type SeriesLanguage,
  type TTSProviderId,
} from "@/lib/types";

type Tab = "series" | "cast";

const AVATARS = [
  "from-amber/25 to-ember/15 text-amber",
  "from-sage/25 to-amber/10 text-sage",
  "from-ember/25 to-rose/15 text-ember",
  "from-rose/20 to-amber/15 text-rose",
  "from-amber/20 to-sage/15 text-amber-bright",
];

export function BiblesView({ seriesId }: { seriesId: string }) {
  const { toast } = useToast();
  const [data, setData] = useState<BiblesResponse | null>(null);
  const [draft, setDraft] = useState<SeriesBible | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("series");
  const [saving, setSaving] = useState(false);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const next = await api.bibles(seriesId);
      setData(next);
      setDraft(next.series);
    } catch (loadError) {
      setError(errorMessage(loadError));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const dirty = useMemo(() => {
    if (!data || !draft) return false;
    return JSON.stringify(data.series) !== JSON.stringify(draft);
  }, [data, draft]);

  async function save() {
    if (!draft || saving) return;
    setSaving(true);
    try {
      const saved = await api.saveSeriesBible(seriesId, draft);
      setDraft(saved);
      setData((current) => (current ? { ...current, series: saved } : current));
      toast({
        title: "Series bible saved.",
        description: "Every future episode will read from this canon.",
        tone: "success",
      });
    } catch (saveError) {
      toast({
        title: "The bible did not save.",
        description: errorMessage(saveError),
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
        if (!dirty) return;
        event.preventDefault();
        void save();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  function patch(values: Partial<SeriesBible>) {
    setDraft((current) => (current ? { ...current, ...values } : current));
  }

  if (error) {
    return (
      <div className="mx-auto max-w-2xl pt-10">
        <ErrorPanel message={error} onRetry={() => void load()} />
      </div>
    );
  }

  if (loading || !draft || !data) {
    return <BiblesSkeleton />;
  }

  const characters = data.characters.characters;

  return (
    <div className="pb-4">
      <Link
        href={`/series/${seriesId}`}
        className="group mb-5 inline-flex items-center gap-1.5 font-mono text-[0.54rem] uppercase tracking-[0.16em] text-faint transition hover:text-cream"
      >
        <ArrowLeft className="size-3.5 transition-transform group-hover:-translate-x-0.5" />
        Back to the series
      </Link>
      <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow text-amber/80">The canon · {data.series.title}</p>
          <h1 className="display mt-3 text-[2.8rem] leading-[0.98] text-cream sm:text-[3.3rem]">
            What the room <em className="italic text-amber-bright">remembers.</em>
          </h1>
          <p className="pretty mt-3 max-w-xl text-[0.86rem] leading-relaxed text-muted">
            Two bibles carry the world between episodes. The architect and the character
            keeper tend them; you may edit the canon directly.
          </p>
        </div>
        <div className="flex shrink-0 gap-1 self-start rounded-xl border border-white/[0.08] bg-black/25 p-1">
          {(
            [
              ["series", "Series bible", BookOpenText, data.series.world_rules.length],
              ["cast", "Character bible", Users, characters.length],
            ] as Array<[Tab, string, typeof BookOpenText, number]>
          ).map(([id, label, Icon, count]) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={cn(
                "flex items-center gap-2 rounded-lg px-3.5 py-2 text-[0.74rem] transition",
                tab === id
                  ? "bg-white/[0.07] text-cream"
                  : "text-faint hover:text-muted",
              )}
            >
              <Icon className={cn("size-3.5", tab === id ? "text-amber" : "")} />
              {label}
              <span className="font-mono text-[0.5rem] text-faint">{count}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="mt-8">
        {tab === "series" ? (
          <div className="grid items-start gap-5 xl:grid-cols-[1.1fr_0.9fr]">
            <div className="panel p-5 sm:p-6">
              <div className="flex items-center justify-between">
                <div>
                  <p className="eyebrow text-amber/80">Series bible</p>
                  <h2 className="display mt-1.5 text-[1.5rem] text-cream">
                    {draft.title || "Untitled series"}
                  </h2>
                </div>
                <span className="font-mono text-[0.5rem] uppercase tracking-[0.12em] text-faint">
                  {draft.updated_at ? `saved ${relativeTime(draft.updated_at)}` : "unsaved"}
                </span>
              </div>

              <div className="mt-6 space-y-5">
                <div>
                  <label className="label" htmlFor="series-title">
                    Title
                  </label>
                  <input
                    id="series-title"
                    className="field display text-[1.5rem]"
                    value={draft.title}
                    onChange={(event) => patch({ title: event.target.value })}
                  />
                </div>
                <div>
                  <label className="label" htmlFor="series-logline">
                    Logline
                  </label>
                  <textarea
                    id="series-logline"
                    className="field min-h-[64px] resize-y"
                    value={draft.logline}
                    onChange={(event) => patch({ logline: event.target.value })}
                    placeholder="One sentence that makes the season inevitable."
                  />
                </div>
                {data.series.source_story ? (
                  <div>
                    <label className="label" htmlFor="series-story">
                      Your story
                    </label>
                    <textarea
                      id="series-story"
                      className="field min-h-[200px] resize-y"
                      value={draft.source_story ?? ""}
                      maxLength={12000}
                      onChange={(event) => patch({ source_story: event.target.value })}
                    />
                    <p className="mt-1 text-[0.62rem] text-faint">
                      Every episode follows it: people, events, order and ending.
                    </p>
                  </div>
                ) : null}
                <div>
                  <label className="label" htmlFor="series-premise">
                    Premise
                  </label>
                  <textarea
                    id="series-premise"
                    className="field min-h-[120px] resize-y"
                    value={draft.premise}
                    onChange={(event) => patch({ premise: event.target.value })}
                    placeholder="The world, the wound, and the promise."
                  />
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="label" htmlFor="series-genre">
                      Genre
                    </label>
                    <input
                      id="series-genre"
                      className="field"
                      value={draft.genre}
                      onChange={(event) => patch({ genre: event.target.value })}
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor="series-rating">
                      Rating
                    </label>
                    <input
                      id="series-rating"
                      className="field"
                      value={draft.rating}
                      onChange={(event) => patch({ rating: event.target.value })}
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="series-tone">
                      Tone
                    </label>
                    <input
                      id="series-tone"
                      className="field"
                      value={draft.tone}
                      onChange={(event) => patch({ tone: event.target.value })}
                    />
                  </div>
                </div>

                <div>
                  <label className="label" htmlFor="series-question">
                    Season question
                  </label>
                  <input
                    id="series-question"
                    className="field"
                    value={draft.season_question}
                    onChange={(event) => patch({ season_question: event.target.value })}
                    placeholder="The question the whole season must answer."
                  />
                </div>
                <div>
                  <label className="label" htmlFor="series-loop">
                    Episode loop
                  </label>
                  <textarea
                    id="series-loop"
                    className="field min-h-[72px] resize-y"
                    value={draft.episode_loop}
                    onChange={(event) => patch({ episode_loop: event.target.value })}
                    placeholder="The repeatable engine of every episode."
                  />
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="label" htmlFor="series-audience">
                      Audience
                    </label>
                    <input
                      id="series-audience"
                      className="field"
                      value={draft.audience}
                      onChange={(event) => patch({ audience: event.target.value })}
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor="series-platform">
                      Platform
                    </label>
                    <input
                      id="series-platform"
                      className="field"
                      value={draft.platform}
                      onChange={(event) => patch({ platform: event.target.value })}
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor="series-length">
                      Episode length
                    </label>
                    <input
                      id="series-length"
                      type="number"
                      min={3}
                      max={45}
                      className="field"
                      value={draft.target_length_minutes}
                      onChange={(event) =>
                        patch({ target_length_minutes: Number(event.target.value) || 15 })
                      }
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor="series-season-length">
                      Season length
                    </label>
                    <input
                      id="series-season-length"
                      type="number"
                      min={1}
                      max={52}
                      className="field"
                      value={draft.season_length}
                      onChange={(event) =>
                        patch({ season_length: Number(event.target.value) || 8 })
                      }
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor="series-language">
                      Language
                    </label>
                    <select
                      id="series-language"
                      className="field"
                      value={draft.language ?? "en"}
                      onChange={(event) =>
                        patch({ language: event.target.value as SeriesLanguage })
                      }
                    >
                      {SERIES_LANGUAGES.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.label}
                        </option>
                      ))}
                    </select>
                    <p className="mt-1 text-[0.62rem] text-faint">
                      Applies to the next episodes: writing and voices.
                    </p>
                    {SERIES_LANGUAGES.filter(
                      (item) => item.id !== (draft.language ?? "en"),
                    ).map((item) => (
                      <label
                        key={item.id}
                        className="mt-2 flex cursor-pointer items-center gap-2 text-[0.72rem] text-muted"
                      >
                        <input
                          type="checkbox"
                          className="accent-[#e9b872]"
                          checked={(draft.also_languages ?? []).includes(item.id)}
                          onChange={(event) =>
                            patch({ also_languages: event.target.checked ? [item.id] : [] })
                          }
                        />
                        Also make new episodes in {item.label}
                      </label>
                    ))}
                  </div>
                  <div>
                    <label className="label" htmlFor="series-cadence">
                      Cadence
                    </label>
                    <input
                      id="series-cadence"
                      className="field"
                      value={draft.release_cadence}
                      onChange={(event) => patch({ release_cadence: event.target.value })}
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor="series-format">
                      Format
                    </label>
                    <input
                      id="series-format"
                      className="field"
                      value={draft.format}
                      onChange={(event) => patch({ format: event.target.value })}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-3">
                  {(
                    [
                      ["heat", "Heat", draft.heat],
                      ["tension", "Tension", draft.tension],
                      ["humor", "Humour", draft.humor],
                    ] as const
                  ).map(([key, label, value]) => (
                    <label key={key} className="rounded-xl border border-white/[0.07] bg-black/20 p-3">
                      <span className="label">{label}</span>
                      <input
                        type="range"
                        min={0}
                        max={5}
                        value={value}
                        onChange={(event) => patch({ [key]: Number(event.target.value) })}
                        className="mt-2 w-full accent-[#e9b872]"
                      />
                      <span className="mt-1 block text-right font-mono text-[0.55rem] text-amber/80">
                        {value}/5
                      </span>
                    </label>
                  ))}
                </div>

                <SeriesNarrator
                  voices={draft.narrator_voices ?? {}}
                  language={draft.language ?? "en"}
                  onChange={(narrator_voices) => patch({ narrator_voices })}
                />
              </div>

              <div className="mt-6 flex items-center justify-between gap-3 border-t border-white/[0.07] pt-4">
                <span className="flex items-center gap-2 font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
                  {dirty ? (
                    <>
                      <span className="size-1.5 rounded-full bg-amber animate-pulse" />
                      Unsaved changes
                    </>
                  ) : (
                    <>
                      <Check className="size-3 text-sage" />
                      In sync with the room
                    </>
                  )}
                </span>
                <Button
                  variant="primary"
                  size="sm"
                  loading={saving}
                  disabled={!dirty}
                  onClick={() => void save()}
                  icon={<Save className="size-3.5" />}
                >
                  Save canon
                </Button>
              </div>
              <p className="mt-2 text-right font-mono text-[0.44rem] uppercase tracking-[0.12em] text-faint/60">
                ⌘S to save
              </p>
            </div>

            <div className="space-y-4">
              <ListCard
                title="World rules"
                hint="Physics, limits, promises the story cannot break."
                items={draft.world_rules}
                onChange={(world_rules) => patch({ world_rules })}
                placeholder="The tide only turns twice a night."
              />
              <ListCard
                title="Season arc"
                hint="The long turn of the season, one beat per line."
                items={draft.season_arc}
                onChange={(season_arc) => patch({ season_arc })}
                placeholder="Mara learns who paid for the silence."
              />
              <ListCard
                title="Motifs"
                hint="Recurring images and sounds the room can call back."
                items={draft.motifs}
                onChange={(motifs) => patch({ motifs })}
                placeholder="Salt on the windows, a stopped clock."
              />
              <ListCard
                title="Tropes"
                hint="The promises the audience came for. Use them; don't let them use you."
                items={draft.tropes}
                onChange={(tropes) => patch({ tropes })}
                placeholder="forced proximity, secret identity"
              />
              <div className="panel space-y-4 p-5">
                <div className="flex items-center gap-2">
                  <BookOpenText className="size-3.5 text-sage/70" />
                  <p className="eyebrow">Production signature</p>
                </div>
                {(
                  [
                    ["visual_signature", "Visual signature", "Palette, lens, recurring images."],
                    ["voice_signature", "Voice signature", "Narration, sound design, silence."],
                    ["content_notes", "Content notes", "Rating, warnings, audience guardrails."],
                  ] as const
                ).map(([key, label, hint]) => (
                  <div key={key}>
                    <label className="label" htmlFor={`series-${key}`}>
                      {label}
                    </label>
                    <textarea
                      id={`series-${key}`}
                      className="field min-h-[70px] resize-y"
                      value={draft[key]}
                      placeholder={hint}
                      onChange={(event) => patch({ [key]: event.target.value })}
                    />
                  </div>
                ))}
              </div>
              <div className="panel p-5">
                <div className="flex items-center gap-2">
                  <ScrollText className="size-3.5 text-amber/70" />
                  <p className="eyebrow">Canon ledger</p>
                  <span className="ml-auto font-mono text-[0.46rem] uppercase tracking-[0.1em] text-faint">
                    {pluralize(draft.continuity_ledger.length, "entry", "entries")}
                  </span>
                </div>
                {draft.continuity_ledger.length ? (
                  <ol className="mt-3 space-y-2.5">
                    {draft.continuity_ledger.map((entry, index) => (
                      <li key={`${index}-${entry.slice(0, 16)}`} className="flex gap-2.5">
                        <span className="mt-1.5 size-1 shrink-0 rounded-full bg-amber/70" />
                        <p className="pretty text-[0.68rem] leading-relaxed text-muted">
                          {entry}
                        </p>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="mt-2 text-[0.68rem] leading-relaxed text-faint">
                    Nothing is canon yet. Approved episodes are written here automatically.
                  </p>
                )}
              </div>
            </div>
          </div>
        ) : characters.length ? (
          <div>
            {data.characters.dynamics.length ? (
              <div className="panel mb-4 flex flex-wrap items-center gap-2 p-4">
                <span className="font-mono text-[0.48rem] uppercase tracking-[0.14em] text-faint">
                  Dynamics
                </span>
                {data.characters.dynamics.map((dynamic) => (
                  <span
                    key={dynamic}
                    className="rounded-full border border-amber/15 bg-amber/[0.04] px-2.5 py-1 text-[0.64rem] text-amber/80"
                  >
                    {dynamic}
                  </span>
                ))}
              </div>
            ) : null}
            <div className="grid gap-4 md:grid-cols-2">
              {characters.map((character, index) => (
                <CharacterCard
                  key={character.id}
                  character={character}
                  avatar={AVATARS[index % AVATARS.length]}
                  names={Object.fromEntries(
                    characters.map((item) => [item.id, item.name]),
                  )}
                />
              ))}
            </div>
          </div>
        ) : (
          <EmptyState
            icon={Users}
            title="The cast is empty."
            description="The character keeper will build the cast as soon as an episode starts. You can also seed the bible directly in the API."
          />
        )}
      </div>
    </div>
  );
}

function ListCard({
  title,
  hint,
  items,
  onChange,
  placeholder,
}: {
  title: string;
  hint: string;
  items: string[];
  onChange: (items: string[]) => void;
  placeholder: string;
}) {
  const [draft, setDraft] = useState("");

  function add() {
    const clean = draft.trim();
    if (!clean) return;
    onChange([...items, clean]);
    setDraft("");
  }

  return (
    <div className="panel p-5">
      <div className="flex items-center justify-between">
        <p className="eyebrow text-amber/80">{title}</p>
        <span className="font-mono text-[0.46rem] uppercase tracking-[0.1em] text-faint">
          {items.length}
        </span>
      </div>
      <p className="mt-1.5 text-[0.66rem] leading-relaxed text-faint">{hint}</p>
      <div className="mt-3 space-y-1.5">
        {items.map((item, index) => (
          <div key={index} className="flex items-start gap-2">
            <span className="mt-[9px] w-4 shrink-0 text-center font-mono text-[0.46rem] text-faint/60">
              {String(index + 1).padStart(2, "0")}
            </span>
            <AutoTextarea
              value={item}
              onChange={(value) => {
                const next = [...items];
                next[index] = value;
                onChange(next);
              }}
            />
            <button
              onClick={() => onChange(items.filter((_, itemIndex) => itemIndex !== index))}
              className="mt-[5px] shrink-0 rounded p-1 text-faint transition hover:bg-white/5 hover:text-rose"
              aria-label={`Remove ${title} entry`}
            >
              <X className="size-3" />
            </button>
          </div>
        ))}
      </div>
      <div className="mt-2 flex items-center gap-2">
        <input
          className="field py-1.5 text-[0.72rem]"
          value={draft}
          placeholder={placeholder}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              add();
            }
          }}
        />
        <button
          onClick={add}
          disabled={!draft.trim()}
          className="shrink-0 rounded-lg border border-white/[0.08] p-2 text-faint transition hover:border-amber/25 hover:text-amber disabled:opacity-30"
          aria-label={`Add to ${title}`}
        >
          <Plus className="size-3" />
        </button>
      </div>
    </div>
  );
}

function AutoTextarea({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    element.style.height = "0px";
    element.style.height = `${Math.max(34, element.scrollHeight)}px`;
  }, [value]);

  return (
    <textarea
      ref={ref}
      rows={1}
      className="field min-w-0 flex-1 resize-none overflow-hidden bg-transparent py-1.5 text-[0.74rem] leading-snug"
      value={value}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

function CharacterCard({
  character,
  avatar,
  names,
}: {
  character: Character;
  avatar: string;
  names: Record<string, string>;
}) {
  const rows = [
    { label: "Desire", value: character.desire },
    { label: "Fear", value: character.fear },
    { label: "Secret", value: character.secret },
  ].filter((row) => row.value);

  return (
    <article className="panel p-5">
      <div className="flex items-start gap-3.5">
        <span
          className={cn(
            "grid size-12 shrink-0 place-items-center rounded-full border border-white/10 bg-gradient-to-br font-mono text-[0.8rem]",
            avatar,
          )}
        >
          {initials(character.name)}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="display text-[1.35rem] leading-tight text-cream">
              {character.name}
            </h3>
            <Badge tone="gold" dot={false}>
              {character.voice.replaceAll("-", " ")}
            </Badge>
          </div>
          <p className="mt-0.5 font-mono text-[0.48rem] uppercase tracking-[0.12em] text-faint">
            {[character.role, character.archetype, character.age].filter(Boolean).join(" · ")}
          </p>
        </div>
      </div>

      {character.speech_patterns ? (
        <p className="pretty mt-3.5 flex gap-2 border-l border-amber/25 pl-3 text-[0.68rem] italic leading-relaxed text-muted">
          <Quote className="mt-0.5 size-3 shrink-0 text-amber/50" />
          {character.speech_patterns}
        </p>
      ) : null}

      {rows.length ? (
        <dl className="mt-3.5 space-y-1.5">
          {rows.map((row) => (
            <div key={row.label} className="flex gap-3">
              <dt className="w-12 shrink-0 font-mono text-[0.46rem] uppercase tracking-[0.1em] text-faint">
                {row.label}
              </dt>
              <dd
                className={cn(
                  "text-[0.68rem] leading-relaxed",
                  row.label === "Secret" ? "text-amber/70" : "text-cream/70",
                )}
              >
                {row.value}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}

      {Object.keys(character.relationships).length ? (
        <div className="mt-3.5 border-t border-white/[0.06] pt-3">
          <p className="mb-1.5 font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
            Dynamics
          </p>
          <div className="space-y-1">
            {Object.entries(character.relationships).map(([id, dynamic]) => (
              <p key={id} className="text-[0.66rem] leading-relaxed text-muted">
                <span className="text-cream/80">{names[id] ?? id}</span>{" "}
                <span className="text-faint">— {dynamic}</span>
              </p>
            ))}
          </div>
        </div>
      ) : null}

      {character.arc_state ? (
        <p className="mt-3 border-t border-white/[0.06] pt-2.5 text-[0.62rem] leading-relaxed text-faint">
          <span className="font-mono text-[0.44rem] uppercase tracking-[0.1em]">
            Arc state ·{" "}
          </span>
          {character.arc_state}
        </p>
      ) : null}
    </article>
  );
}

function BiblesSkeleton() {
  return (
    <div>
      <div className="skeleton h-3 w-24" />
      <div className="skeleton mt-4 h-12 w-96 max-w-full" />
      <div className="skeleton mt-3 h-4 w-full max-w-lg" />
      <div className="mt-8 grid gap-5 xl:grid-cols-[1.1fr_0.9fr]">
        <div className="panel p-6">
          <div className="skeleton h-8 w-48" />
          <div className="mt-6 space-y-4">
            {Array.from({ length: 4 }).map((_, index) => (
              <div key={index} className="skeleton h-12 rounded-xl" />
            ))}
          </div>
        </div>
        <div className="space-y-4">
          {Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="panel p-5">
              <div className="skeleton h-6 w-36" />
              <div className="mt-3 skeleton h-16 rounded-xl" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/** The series' narrator, per narration engine, chosen by ear. */
function SeriesNarrator({
  voices,
  language,
  onChange,
}: {
  voices: Partial<Record<TTSProviderId, string>>;
  language: SeriesLanguage;
  onChange: (voices: Partial<Record<TTSProviderId, string>>) => void;
}) {
  const { providers, defaultProvider, loading } = useNarrationConfig();
  const [providerId, setProviderId] = useState<TTSProviderId | null>(null);
  const active =
    providers.find((item) => item.id === (providerId ?? defaultProvider)) ?? providers[0];
  if (loading || !active) return null;
  const value = voices[active.id] ?? active.default_voice;
  return (
    <div className="rounded-xl border border-white/[0.07] bg-black/20 p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="label">Series narrator</span>
          <p className="text-[0.62rem] text-faint">
            Heard in every new episode. Press play to compare voices; save to keep.
          </p>
        </div>
        {providers.length > 1 ? (
          <div className="flex gap-1">
            {providers.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setProviderId(item.id)}
                aria-pressed={item.id === active.id}
                className={cn(
                  "rounded-full border px-2.5 py-1 font-mono text-[0.5rem] uppercase tracking-[0.1em] transition",
                  item.id === active.id
                    ? "border-amber/40 text-amber"
                    : "border-white/10 text-faint hover:text-cream",
                )}
              >
                {item.short_label}
              </button>
            ))}
          </div>
        ) : null}
      </div>
      <VoicePicker
        className="mt-3"
        provider={active}
        value={value}
        language={language}
        onChange={(voiceId) => onChange({ ...voices, [active.id]: voiceId })}
      />
    </div>
  );
}
