"use client";

import {
  AudioLines,
  BookOpenText,
  Check,
  ImageIcon,
  Loader2,
  PencilLine,
  RefreshCw,
  Undo2,
  Volume2,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { ScoreRing } from "@/components/ui/ScoreRing";
import { GATE_TAB, type TabId } from "@/lib/tabs";
import type { EpisodeSummary, GateAction, ResumeInput } from "@/lib/types";

const ACTION_ICONS: Record<GateAction, ReactNode> = {
  approve: <Check className="size-4" strokeWidth={2.4} />,
  edit: <PencilLine className="size-4" />,
  regenerate: <RefreshCw className="size-4" />,
  regenerate_visuals: <ImageIcon className="size-4" />,
  regenerate_audio: <Volume2 className="size-4" />,
  regenerate_sound: <AudioLines className="size-4" />,
  revise: <Undo2 className="size-4" />,
  reject: <X className="size-4" />,
};

const ACTION_TEXT: Record<GateAction, string> = {
  approve: "Approve",
  edit: "Edit & approve",
  regenerate: "Another pass",
  regenerate_visuals: "Cut new visuals",
  regenerate_audio: "Rebuild narration",
  regenerate_sound: "Regenerate sound",
  revise: "Revise script",
  reject: "Reject episode",
};

const INSPECT_LABEL: Record<string, string> = {
  outline: "Read the outline",
  script: "Read the script",
  media: "Review picture & sound",
  final: "Open the final cut",
};

export function GatePanel({
  episode,
  busy,
  onResume,
  onInspect,
}: {
  episode: EpisodeSummary;
  busy: boolean;
  onResume: (input: ResumeInput) => Promise<void>;
  onInspect?: (tab: TabId) => void;
}) {
  const review = episode.review;
  const [notes, setNotes] = useState("");
  const [editing, setEditing] = useState(false);
  const [editedContent, setEditedContent] = useState("");
  const [pending, setPending] = useState<GateAction | null>(null);
  const [confirmReject, setConfirmReject] = useState(false);

  const gate = review?.gate;

  useEffect(() => {
    setNotes("");
    setEditing(false);
    setConfirmReject(false);
    setPending(null);
  }, [gate, episode.id]);

  const initialContent = useMemo(
    () => (gate === "outline" ? episode.outline_markdown : episode.script),
    [gate, episode.outline_markdown, episode.script],
  );

  if (!review) return null;

  const actions = review.actions ?? [];
  const approve = actions.includes("approve");
  const canEdit = actions.includes("edit");
  const reject = actions.includes("reject");
  const secondary = actions.filter(
    (action) => action !== "approve" && action !== "edit" && action !== "reject",
  );
  const inspectTab = GATE_TAB[gate ?? ""] ?? null;
  const working = busy || pending !== null;

  async function submit(action: GateAction, content?: string) {
    setPending(action);
    try {
      await onResume({
        action,
        notes: notes.trim() ? notes.trim() : null,
        content: action === "edit" ? content ?? editedContent : null,
      });
      setConfirmReject(false);
      setEditing(false);
    } finally {
      setPending(null);
    }
  }

  function beginEdit() {
    setEditedContent(initialContent);
    setEditing(true);
  }

  return (
    <div className="panel relative overflow-hidden">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-24 bg-[radial-gradient(80%_100%_at_50%_0%,rgba(233,184,114,0.12),transparent_70%)]" />
      <div className="relative border-b border-white/[0.07] p-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="eyebrow text-amber/80">{review.eyebrow}</p>
            <h2 className="display mt-1.5 text-[1.5rem] leading-tight text-cream">
              {review.title}
            </h2>
          </div>
          {typeof review.score === "number" ? (
            <ScoreRing score={review.score} size={68} />
          ) : null}
        </div>
        <p className="display mt-4 text-[1.2rem] leading-snug text-cream/90">
          {review.headline}
        </p>
        <p className="pretty mt-1.5 text-[0.76rem] leading-relaxed text-muted">
          {review.note}
        </p>
        {inspectTab && onInspect ? (
          <button
            onClick={() => onInspect(inspectTab)}
            className="mt-3 inline-flex items-center gap-1.5 font-mono text-[0.54rem] uppercase tracking-[0.14em] text-amber/80 transition hover:text-amber-bright"
          >
            <BookOpenText className="size-3" />
            {INSPECT_LABEL[gate ?? ""] ?? "Inspect the work"}
          </button>
        ) : null}
      </div>

      <div className="p-5">
        {editing ? (
          <div>
            <div className="mb-2 flex items-center justify-between">
              <label
                htmlFor="gate-editor"
                className="font-mono text-[0.54rem] uppercase tracking-[0.16em] text-amber/80"
              >
                Editing the {gate === "outline" ? "outline" : "script"}
              </label>
              <span className="font-mono text-[0.5rem] text-faint">
                {editedContent.length.toLocaleString()} chars
              </span>
            </div>
            <textarea
              id="gate-editor"
              value={editedContent}
              onChange={(event) => setEditedContent(event.target.value)}
              className="field min-h-[360px] resize-y font-mono text-[0.72rem] leading-relaxed"
              spellCheck={false}
            />
            <div className="mt-3 flex items-center gap-2">
              <Button
                variant="primary"
                size="sm"
                className="flex-1"
                loading={pending === "edit"}
                disabled={!editedContent.trim() || working}
                onClick={() => void submit("edit")}
                icon={<Check className="size-3.5" strokeWidth={2.6} />}
              >
                Save edits & approve
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setEditing(false)}
                disabled={working}
              >
                Cancel
              </Button>
            </div>
            <p className="mt-2 text-[0.62rem] leading-relaxed text-faint">
              Your edit becomes the approved version. The media engine will use it
              as-is.
            </p>
          </div>
        ) : (
          <>
            <label className="label" htmlFor="gate-notes">
              Director&apos;s note <span className="normal-case tracking-normal">(optional)</span>
            </label>
            <textarea
              id="gate-notes"
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              className="field min-h-[74px] resize-y text-[0.78rem]"
              placeholder={
                gate === "media"
                  ? "Warmer light. Let the rain carry the last line."
                  : "A note to carry into the next pass…"
              }
              maxLength={4000}
              disabled={working}
            />

            <div className="mt-4 space-y-2">
              {approve ? (
                <Button
                  variant="primary"
                  size="md"
                  className="w-full"
                  loading={pending === "approve"}
                  disabled={working}
                  onClick={() => void submit("approve")}
                  icon={ACTION_ICONS.approve}
                >
                  Approve{gate === "final" ? " & ship to canon" : " & continue"}
                </Button>
              ) : null}

              {canEdit ? (
                <Button
                  variant="secondary"
                  size="md"
                  className="w-full"
                  disabled={working}
                  onClick={beginEdit}
                  icon={ACTION_ICONS.edit}
                >
                  Edit & approve
                </Button>
              ) : null}

              {secondary.length ? (
                <div className="grid grid-cols-2 gap-2">
                  {secondary.map((action) => (
                    <Button
                      key={action}
                      variant="secondary"
                      size="sm"
                      className="w-full"
                      loading={pending === action}
                      disabled={working}
                      onClick={() => void submit(action)}
                      icon={ACTION_ICONS[action]}
                    >
                      {ACTION_TEXT[action]}
                    </Button>
                  ))}
                </div>
              ) : null}

              {reject ? (
                confirmReject ? (
                  <div className="rounded-xl border border-rose/25 bg-rose/[0.05] p-3">
                    <p className="text-[0.7rem] leading-relaxed text-cream/75">
                      This closes the episode without shipping it to canon. It cannot be
                      resumed.
                    </p>
                    <div className="mt-2.5 flex items-center gap-2">
                      <Button
                        variant="danger"
                        size="sm"
                        className="flex-1"
                        loading={pending === "reject"}
                        disabled={working}
                        onClick={() => void submit("reject")}
                      >
                        Yes, reject
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setConfirmReject(false)}
                        disabled={working}
                      >
                        Keep working
                      </Button>
                    </div>
                  </div>
                ) : (
                  <button
                    onClick={() => setConfirmReject(true)}
                    disabled={working}
                    className="w-full rounded-lg py-2 text-center font-mono text-[0.54rem] uppercase tracking-[0.16em] text-faint transition hover:text-rose disabled:opacity-40"
                  >
                    Reject episode
                  </button>
                )
              ) : null}
            </div>

            {pending ? (
              <p className="mt-3 flex items-center justify-center gap-2 font-mono text-[0.52rem] uppercase tracking-[0.14em] text-amber/80">
                <Loader2 className="size-3 animate-spin" />
                Sending the decision…
              </p>
            ) : (
              <p className="mt-3 text-center text-[0.6rem] leading-relaxed text-faint">
                The room stays exactly here until you decide.
              </p>
            )}
          </>
        )}
      </div>
    </div>
  );
}
