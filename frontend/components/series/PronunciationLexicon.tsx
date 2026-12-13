"use client";

import {
  Check,
  Loader2,
  Lock,
  LockOpen,
  Play,
  Plus,
  Sparkles,
  SpellCheck,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { useToast } from "@/components/ui/Toast";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/format";
import type { PronunciationEntry } from "@/lib/types";

const INPUT =
  "w-full rounded-lg border border-white/10 bg-black/30 px-3 py-2 text-[0.74rem] text-cream outline-none focus:border-amber/40";

export function PronunciationLexicon({ seriesId }: { seriesId: string }) {
  const { toast } = useToast();
  const [entries, setEntries] = useState<PronunciationEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [term, setTerm] = useState("");
  const [sayAs, setSayAs] = useState("");
  const [sample, setSample] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [heard, setHeard] = useState<string | null>(null);
  const audioUrl = useRef<string | null>(null);
  const suggestions = (entries ?? []).filter(
    (entry) => entry.source === "suggested",
  );
  const directed = (entries ?? []).filter(
    (entry) => entry.source !== "suggested",
  );

  async function load() {
    try {
      const result = await api.pronunciations(seriesId);
      setEntries(result.pronunciations);
      setError(null);
    } catch (loadError) {
      setError(errorMessage(loadError));
    }
  }

  useEffect(() => {
    void load();
    return () => {
      if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seriesId]);

  async function play(
    body: { term: string; say_as?: string; sample?: string },
    key: string,
  ) {
    setBusy(key);
    try {
      const { url, spoken } = await api.previewPronunciation(seriesId, body);
      if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
      audioUrl.current = url;
      setHeard(spoken);
      await new Audio(url).play();
    } catch (previewError) {
      toast({
        title: "Preview failed.",
        description: errorMessage(previewError),
        tone: "error",
      });
    } finally {
      setBusy(null);
    }
  }

  async function save() {
    if (!term.trim() || !sayAs.trim()) return;
    setBusy("save");
    try {
      await api.savePronunciation(seriesId, term.trim(), sayAs.trim());
      toast({
        title: `"${term.trim()}" saved.`,
        description:
          "Every new episode says it this way. Lock it once it sounds right.",
        tone: "success",
      });
      setTerm("");
      setSayAs("");
      setSample("");
      setHeard(null);
      await load();
    } catch (saveError) {
      toast({
        title: "Not saved.",
        description: errorMessage(saveError),
        tone: "error",
      });
    } finally {
      setBusy(null);
    }
  }

  async function toggleLock(entry: PronunciationEntry) {
    if (
      entry.locked &&
      !window.confirm(
        `Unlock "${entry.term}"? Its pronunciation could then be changed.`,
      )
    ) {
      return;
    }
    setBusy(`lock-${entry.term}`);
    try {
      await api.lockPronunciation(seriesId, entry.term, !entry.locked);
      await load();
    } catch (lockError) {
      toast({
        title: "Could not change the lock.",
        description: errorMessage(lockError),
        tone: "error",
      });
    } finally {
      setBusy(null);
    }
  }

  async function remove(entry: PronunciationEntry) {
    if (!window.confirm(`Remove the pronunciation for "${entry.term}"?`))
      return;
    setBusy(`delete-${entry.term}`);
    try {
      await api.deletePronunciation(seriesId, entry.term);
      await load();
    } catch (deleteError) {
      toast({
        title: "Not removed.",
        description: errorMessage(deleteError),
        tone: "error",
      });
    } finally {
      setBusy(null);
    }
  }

  async function accept(entry: PronunciationEntry) {
    setBusy(`accept-${entry.term}`);
    try {
      await api.acceptPronunciation(seriesId, entry.term);
      toast({
        title: `"${entry.term}" accepted.`,
        description: "New episodes say it this way. Lock it once you are sure.",
        tone: "success",
      });
      await load();
    } catch (acceptError) {
      toast({
        title: "Not accepted.",
        description: errorMessage(acceptError),
        tone: "error",
      });
    } finally {
      setBusy(null);
    }
  }

  async function dismiss(entry: PronunciationEntry) {
    setBusy(`delete-${entry.term}`);
    try {
      await api.deletePronunciation(seriesId, entry.term);
      await load();
    } catch (dismissError) {
      toast({
        title: "Not dismissed.",
        description: errorMessage(dismissError),
        tone: "error",
      });
    } finally {
      setBusy(null);
    }
  }

  async function scan() {
    setBusy("scan");
    try {
      const result = await api.suggestPronunciations(seriesId);
      toast({
        title: result.count
          ? `${result.count} suggestion(s) to review.`
          : "Nothing new to suggest.",
        description: `Scanned the script of ${result.episode_id}.`,
        tone: result.count ? "success" : "info",
      });
      await load();
    } catch (scanError) {
      toast({
        title: "Scan failed.",
        description: errorMessage(scanError),
        tone: "error",
      });
    } finally {
      setBusy(null);
    }
  }

  function edit(entry: PronunciationEntry) {
    setTerm(entry.term);
    setSayAs(entry.say_as);
    setHeard(null);
  }

  return (
    <section className="panel p-5 sm:p-6">
      <div className="flex items-center justify-between gap-3">
        <div>
          <p className="eyebrow text-amber/80">Pronunciation</p>
          <h2 className="display mt-1.5 text-[1.55rem] text-cream">
            How the narrator says it
          </h2>
        </div>
        <SpellCheck className="size-4 text-sage/60" />
      </div>
      <p className="mt-2 text-[0.68rem] leading-relaxed text-muted">
        Write a word as it should sound, try it out loud, then lock it. Locked
        pronunciations are applied to every future episode and can&apos;t change
        unless you unlock them. Scripts keep the real spelling. Each new episode
        also suggests risky words for you to review — suggestions are not used
        until you accept them.
      </p>
      <button
        type="button"
        onClick={() => void scan()}
        disabled={busy !== null}
        className="mt-3 inline-flex h-8 items-center gap-1.5 rounded-lg border border-white/10 px-3 text-[0.68rem] text-muted transition hover:border-amber/30 hover:text-cream disabled:opacity-40"
      >
        {busy === "scan" ? (
          <Loader2 className="size-3 animate-spin" />
        ) : (
          <Sparkles className="size-3" />
        )}
        Suggest from latest episode
      </button>

      <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
        <label className="block">
          <span className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
            Word as written
          </span>
          <input
            value={term}
            onChange={(event) => setTerm(event.target.value)}
            placeholder="Thorne"
            maxLength={80}
            className={cn(INPUT, "mt-1")}
          />
        </label>
        <label className="block">
          <span className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
            Say it as
          </span>
          <input
            value={sayAs}
            onChange={(event) => setSayAs(event.target.value)}
            placeholder="Thorn"
            maxLength={160}
            className={cn(INPUT, "mt-1")}
          />
        </label>
        <label className="block sm:col-span-2">
          <span className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
            Test sentence · optional
          </span>
          <input
            value={sample}
            onChange={(event) => setSample(event.target.value)}
            placeholder="Elias Thorne waited on the pier."
            maxLength={300}
            className={cn(INPUT, "mt-1")}
          />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={!term.trim() || busy !== null}
          onClick={() =>
            void play(
              {
                term: term.trim(),
                say_as: sayAs.trim() || undefined,
                sample: sample.trim() || undefined,
              },
              "try",
            )
          }
          className="inline-flex h-9 items-center gap-2 rounded-lg border border-white/10 px-3.5 text-[0.72rem] text-muted transition hover:border-amber/30 hover:text-cream disabled:opacity-40"
        >
          {busy === "try" ? (
            <Loader2 className="size-3.5 animate-spin" />
          ) : (
            <Play className="size-3.5" />
          )}
          Try it
        </button>
        <button
          type="button"
          disabled={!term.trim() || !sayAs.trim() || busy !== null}
          onClick={() => void save()}
          className="inline-flex h-9 items-center gap-2 rounded-lg bg-amber px-3.5 text-[0.72rem] text-ink transition disabled:opacity-40"
        >
          {busy === "save" ? (
            <Loader2 className="size-3.5 animate-spin" />
          ) : (
            <Plus className="size-3.5" />
          )}
          Save
        </button>
        {heard ? (
          <span className="text-[0.64rem] text-faint">
            Voice read: <span className="text-cream/80">“{heard}”</span>
          </span>
        ) : null}
      </div>

      {error ? (
        <p className="mt-4 text-[0.72rem] text-rose">{error}</p>
      ) : entries === null ? (
        <p className="mt-4 flex items-center gap-2 text-[0.72rem] text-faint">
          <Loader2 className="size-3.5 animate-spin" /> Loading the lexicon…
        </p>
      ) : entries.length ? (
        <>
          {suggestions.length ? (
            <div className="mt-4">
              <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-amber/80">
                Suggested · review before they are used
              </p>
              <ul className="mt-2 space-y-2">
                {suggestions.map((entry) => (
                  <li
                    key={entry.term}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber/20 bg-amber/[0.03] px-3.5 py-2.5"
                  >
                    <div className="min-w-0">
                      <p className="text-[0.78rem] text-cream">
                        {entry.term} <span className="text-faint">→</span>{" "}
                        <span className="text-amber/90">{entry.say_as}</span>
                      </p>
                      {entry.note ? (
                        <p className="mt-0.5 text-[0.62rem] text-faint">
                          {entry.note}
                        </p>
                      ) : null}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        title="Hear the suggestion"
                        disabled={busy !== null}
                        onClick={() =>
                          void play(
                            { term: entry.term, say_as: entry.say_as },
                            `play-${entry.term}`,
                          )
                        }
                        className="grid size-7 place-items-center rounded-md border border-white/10 text-muted hover:text-cream disabled:opacity-40"
                      >
                        {busy === `play-${entry.term}` ? (
                          <Loader2 className="size-3 animate-spin" />
                        ) : (
                          <Play className="size-3" />
                        )}
                      </button>
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => void accept(entry)}
                        className="inline-flex items-center gap-1 rounded-md border border-sage/30 px-2 py-1 text-[0.62rem] text-sage hover:border-sage/60 disabled:opacity-40"
                      >
                        <Check className="size-3" /> Accept
                      </button>
                      <button
                        type="button"
                        title="Accept and lock"
                        disabled={busy !== null}
                        onClick={() => void toggleLock(entry)}
                        className="grid size-7 place-items-center rounded-md border border-white/10 text-muted hover:text-cream disabled:opacity-40"
                      >
                        <Lock className="size-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => edit(entry)}
                        className="rounded-md border border-white/10 px-2 py-1 text-[0.62rem] text-muted hover:text-cream"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        title="Dismiss — never suggested again"
                        disabled={busy !== null}
                        onClick={() => void dismiss(entry)}
                        className="grid size-7 place-items-center rounded-md border border-white/10 text-muted hover:border-rose/30 hover:text-rose disabled:opacity-40"
                      >
                        <X className="size-3" />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {directed.length ? (
            <ul className="mt-4 space-y-2">
              {directed.map((entry) => (
                <li
                  key={entry.term}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.06] bg-white/[0.015] px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="text-[0.78rem] text-cream">
                      {entry.term} <span className="text-faint">→</span>{" "}
                      <span className="text-amber/90">{entry.say_as}</span>
                    </p>
                    {entry.note ? (
                      <p className="mt-0.5 text-[0.62rem] text-faint">
                        {entry.note}
                      </p>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Badge tone={entry.locked ? "ok" : "neutral"} dot={false}>
                      {entry.locked ? "Locked" : "Trial"}
                    </Badge>
                    <button
                      type="button"
                      title="Hear it"
                      disabled={busy !== null}
                      onClick={() =>
                        void play({ term: entry.term }, `play-${entry.term}`)
                      }
                      className="grid size-7 place-items-center rounded-md border border-white/10 text-muted hover:text-cream disabled:opacity-40"
                    >
                      {busy === `play-${entry.term}` ? (
                        <Loader2 className="size-3 animate-spin" />
                      ) : (
                        <Play className="size-3" />
                      )}
                    </button>
                    <button
                      type="button"
                      title={
                        entry.locked
                          ? "Unlock to change"
                          : "Lock this pronunciation"
                      }
                      disabled={busy !== null}
                      onClick={() => void toggleLock(entry)}
                      className="grid size-7 place-items-center rounded-md border border-white/10 text-muted hover:text-cream disabled:opacity-40"
                    >
                      {entry.locked ? (
                        <LockOpen className="size-3" />
                      ) : (
                        <Lock className="size-3" />
                      )}
                    </button>
                    {!entry.locked ? (
                      <>
                        <button
                          type="button"
                          onClick={() => edit(entry)}
                          className="rounded-md border border-white/10 px-2 py-1 text-[0.62rem] text-muted hover:text-cream"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          title="Remove"
                          disabled={busy !== null}
                          onClick={() => void remove(entry)}
                          className="grid size-7 place-items-center rounded-md border border-white/10 text-muted hover:border-rose/30 hover:text-rose disabled:opacity-40"
                        >
                          <Trash2 className="size-3" />
                        </button>
                      </>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          ) : null}
        </>
      ) : (
        <p className="mt-4 text-[0.72rem] text-faint">
          No pronunciations yet. Add a name the narrator gets wrong, or ask for
          suggestions.
        </p>
      )}
    </section>
  );
}
