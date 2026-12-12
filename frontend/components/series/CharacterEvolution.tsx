"use client";

import { History, Loader2, PenLine, RefreshCcw, RotateCcw, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { useToast } from "@/components/ui/Toast";
import { api, errorMessage } from "@/lib/api";
import { cn, relativeTime } from "@/lib/format";
import type {
  Character,
  CharacterEvolution as Evolution,
  CharacterSnapshot,
} from "@/lib/types";

const KIND_TONE = { episode: "gold", edit: "review", rollback: "neutral" } as const;

const EDIT_FIELDS = [
  { key: "arc_state", label: "Arc state", hint: "Where they stand now" },
  { key: "desire", label: "Desire", hint: "What they want" },
  { key: "fear", label: "Fear", hint: "What they dread" },
  { key: "secret", label: "Secret", hint: "What they hide" },
] as const;

type EditKey = (typeof EDIT_FIELDS)[number]["key"];

function snapshotTitle(snapshot: CharacterSnapshot): string {
  if (snapshot.kind === "episode") {
    return `Ep ${snapshot.episode_number ?? "?"}${snapshot.note ? ` · ${snapshot.note}` : ""}`;
  }
  return snapshot.note || (snapshot.kind === "edit" ? "Director edit" : "Rollback");
}

export function CharacterEvolution({ seriesId }: { seriesId: string }) {
  const router = useRouter();
  const { toast } = useToast();
  const [evolution, setEvolution] = useState<Evolution | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string>("");
  const [busy, setBusy] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<EditKey, string>>({
    arc_state: "",
    desire: "",
    fear: "",
    secret: "",
  });
  const [note, setNote] = useState("");

  async function load() {
    try {
      const next = await api.characterEvolution(seriesId);
      setEvolution(next);
      setError(null);
      setSelectedId((current) =>
        next.characters.characters.some((character) => character.id === current)
          ? current
          : next.characters.characters[0]?.id ?? "",
      );
    } catch (loadError) {
      setError(errorMessage(loadError));
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seriesId]);

  const characters = evolution?.characters.characters ?? [];
  const selected: Character | undefined = characters.find((item) => item.id === selectedId);
  const names = useMemo(
    () => Object.fromEntries(characters.map((item) => [item.id, item.name])),
    [characters],
  );
  const timeline = useMemo(
    () => [...(evolution?.snapshots ?? [])].reverse(),
    [evolution],
  );

  function startEdit() {
    if (!selected) return;
    setDraft({
      arc_state: selected.arc_state ?? "",
      desire: selected.desire ?? "",
      fear: selected.fear ?? "",
      secret: selected.secret ?? "",
    });
    setNote("");
    setEditing(true);
  }

  async function saveEdit() {
    if (!selected) return;
    const body: Record<string, string> = {};
    for (const field of EDIT_FIELDS) {
      if (draft[field.key].trim() !== (selected[field.key] ?? "").trim()) {
        body[field.key] = draft[field.key];
      }
    }
    if (!Object.keys(body).length) {
      setEditing(false);
      return;
    }
    setBusy("edit");
    try {
      await api.editCharacter(seriesId, selected.id, { ...body, note });
      toast({
        title: `${selected.name} updated.`,
        description: "The next episode is written from this state.",
        tone: "success",
      });
      setEditing(false);
      await load();
      router.refresh();
    } catch (editError) {
      toast({ title: "The edit did not land.", description: errorMessage(editError), tone: "error" });
    } finally {
      setBusy(null);
    }
  }

  async function rollback(snapshot: CharacterSnapshot) {
    const label = snapshotTitle(snapshot);
    if (!window.confirm(`Restore the whole cast to how it stood at "${label}"?`)) return;
    setBusy(`rollback-${snapshot.id}`);
    try {
      await api.rollbackCharacters(seriesId, snapshot.id);
      toast({
        title: "Cast rolled back.",
        description: `Every character is back to ${label}. The rollback is on the timeline.`,
        tone: "info",
      });
      await load();
      router.refresh();
    } catch (rollbackError) {
      toast({ title: "Rollback failed.", description: errorMessage(rollbackError), tone: "error" });
    } finally {
      setBusy(null);
    }
  }

  async function rerun(snapshot: CharacterSnapshot) {
    if (!snapshot.episode_id) return;
    const label = `Ep ${snapshot.episode_number ?? "?"}`;
    if (
      !window.confirm(
        `Produce ${label} again as a new episode, starting from the cast as it stood going into it? ` +
          "This uses LLM and voice credits.",
      )
    ) {
      return;
    }
    setBusy(`rerun-${snapshot.id}`);
    try {
      const result = await api.rerunEpisode(snapshot.episode_id);
      toast({
        title: `${label} is being re-run.`,
        description: "The room is opening. You will be paged at the outline gate.",
        tone: "success",
      });
      router.push(`/episodes/${result.id}`);
    } catch (rerunError) {
      setBusy(null);
      toast({ title: "The re-run did not start.", description: errorMessage(rerunError), tone: "error" });
    }
  }

  return (
    <section className="panel p-5 sm:p-6">
      <div className="flex items-center justify-between gap-3">
        <div>
          <p className="eyebrow text-amber/80">Character evolution</p>
          <h2 className="display mt-1.5 text-[1.55rem] text-cream">
            How the cast has moved
          </h2>
        </div>
        <History className="size-4 text-sage/60" />
      </div>

      {error ? (
        <p className="mt-3 text-[0.72rem] text-rose">{error}</p>
      ) : !evolution ? (
        <p className="mt-3 flex items-center gap-2 text-[0.72rem] text-faint">
          <Loader2 className="size-3.5 animate-spin" /> Reading the record…
        </p>
      ) : !characters.length ? (
        <p className="mt-3 text-[0.76rem] text-faint">
          No cast yet. Evolution is recorded once an episode&apos;s script is approved.
        </p>
      ) : (
        <>
          <div className="mt-4 flex flex-wrap gap-1.5">
            {characters.map((character) => (
              <button
                key={character.id}
                type="button"
                onClick={() => {
                  setSelectedId(character.id);
                  setEditing(false);
                }}
                aria-pressed={character.id === selectedId}
                className={cn(
                  "rounded-full border px-3 py-1 text-[0.7rem] transition",
                  character.id === selectedId
                    ? "border-amber/40 bg-amber/[0.08] text-cream"
                    : "border-white/[0.08] text-muted hover:border-white/20 hover:text-cream",
                )}
              >
                {character.name}
              </button>
            ))}
          </div>

          {selected ? (
            <div className="mt-4 rounded-xl border border-white/[0.07] bg-black/20 p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-[0.86rem] text-cream">{selected.name}</p>
                  <p className="mt-0.5 font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">
                    {selected.role} · now
                  </p>
                </div>
                {editing ? (
                  <button
                    type="button"
                    onClick={() => setEditing(false)}
                    className="inline-flex items-center gap-1 text-[0.66rem] text-faint hover:text-cream"
                  >
                    <X className="size-3" /> Cancel
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={startEdit}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 px-2.5 py-1 text-[0.66rem] text-muted transition hover:border-amber/30 hover:text-cream"
                  >
                    <PenLine className="size-3" /> Edit state
                  </button>
                )}
              </div>

              {editing ? (
                <div className="mt-3 space-y-2.5">
                  {EDIT_FIELDS.map((field) => (
                    <label key={field.key} className="block">
                      <span className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
                        {field.label} · {field.hint}
                      </span>
                      <textarea
                        value={draft[field.key]}
                        onChange={(event) =>
                          setDraft((current) => ({ ...current, [field.key]: event.target.value }))
                        }
                        rows={2}
                        className="mt-1 w-full resize-y rounded-lg border border-white/10 bg-black/30 px-3 py-2 text-[0.74rem] text-cream outline-none focus:border-amber/40"
                      />
                    </label>
                  ))}
                  <label className="block">
                    <span className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
                      Why · optional note for the timeline
                    </span>
                    <input
                      value={note}
                      onChange={(event) => setNote(event.target.value)}
                      maxLength={500}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-black/30 px-3 py-2 text-[0.74rem] text-cream outline-none focus:border-amber/40"
                    />
                  </label>
                  <button
                    type="button"
                    onClick={() => void saveEdit()}
                    disabled={busy === "edit"}
                    className="inline-flex h-9 items-center gap-2 rounded-lg bg-amber px-4 text-[0.74rem] text-ink transition disabled:opacity-50"
                  >
                    {busy === "edit" ? <Loader2 className="size-3.5 animate-spin" /> : null}
                    Save state
                  </button>
                </div>
              ) : (
                <dl className="mt-3 grid gap-2 sm:grid-cols-2">
                  {EDIT_FIELDS.map((field) => (
                    <div key={field.key}>
                      <dt className="font-mono text-[0.44rem] uppercase tracking-[0.12em] text-faint">
                        {field.label}
                      </dt>
                      <dd className="pretty mt-0.5 text-[0.7rem] leading-relaxed text-muted">
                        {selected[field.key] || "—"}
                      </dd>
                    </div>
                  ))}
                </dl>
              )}
            </div>
          ) : null}

          {timeline.length ? (
            <ol className="mt-4 space-y-2">
              {timeline.map((snapshot) => {
                const change = snapshot.changes.find(
                  (item) => item.character_id === selectedId,
                );
                const then = snapshot.data.characters.find((item) => item.id === selectedId);
                return (
                  <li
                    key={snapshot.id}
                    className="rounded-xl border border-white/[0.06] bg-white/[0.015] p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Badge tone={KIND_TONE[snapshot.kind]} dot={false}>
                          {snapshot.kind}
                        </Badge>
                        <span className="text-[0.74rem] text-cream/90">
                          {snapshotTitle(snapshot)}
                        </span>
                      </div>
                      <span className="font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">
                        {relativeTime(snapshot.created_at)}
                      </span>
                    </div>
                    <p className="pretty mt-1.5 text-[0.7rem] leading-relaxed text-muted">
                      {change?.summary ??
                        (then
                          ? `No change recorded for ${then.name}.`
                          : `${names[selectedId] ?? "This character"} was not in the cast yet.`)}
                    </p>
                    {change?.revealed?.length ? (
                      <p className="mt-1 text-[0.66rem] text-amber/80">
                        Revealed: {change.revealed.join("; ")}
                      </p>
                    ) : null}
                    {then?.arc_state ? (
                      <p className="mt-1 text-[0.64rem] leading-relaxed text-faint">
                        Arc then: {then.arc_state}
                      </p>
                    ) : null}
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        onClick={() => void rollback(snapshot)}
                        disabled={busy !== null}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 px-2.5 py-1 text-[0.64rem] text-muted transition hover:border-white/25 hover:text-cream disabled:opacity-40"
                      >
                        {busy === `rollback-${snapshot.id}` ? (
                          <Loader2 className="size-3 animate-spin" />
                        ) : (
                          <RotateCcw className="size-3" />
                        )}
                        Roll back here
                      </button>
                      {snapshot.kind === "episode" && snapshot.episode_id ? (
                        <button
                          type="button"
                          onClick={() => void rerun(snapshot)}
                          disabled={busy !== null}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 px-2.5 py-1 text-[0.64rem] text-muted transition hover:border-amber/30 hover:text-cream disabled:opacity-40"
                        >
                          {busy === `rerun-${snapshot.id}` ? (
                            <Loader2 className="size-3 animate-spin" />
                          ) : (
                            <RefreshCcw className="size-3" />
                          )}
                          Re-run Ep {snapshot.episode_number ?? "?"}
                        </button>
                      ) : null}
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : (
            <p className="mt-4 text-[0.72rem] text-faint">
              Nothing recorded yet. The first snapshot lands when an episode&apos;s script is
              approved.
            </p>
          )}
        </>
      )}
    </section>
  );
}
