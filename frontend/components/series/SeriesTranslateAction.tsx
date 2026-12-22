"use client";

import { Languages, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { useToast } from "@/components/ui/Toast";
import { api, errorMessage } from "@/lib/api";
import {
  SERIES_LANGUAGES,
  type SeriesCard,
  type SeriesLanguage,
} from "@/lib/types";

/** Make a copy of the series in the other language; the original is untouched. */
export function SeriesTranslateAction({ series }: { series: SeriesCard }) {
  const router = useRouter();
  const { toast } = useToast();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) setOpen(false);
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open, busy]);

  const current: SeriesLanguage = series.language ?? "en";
  const target = SERIES_LANGUAGES.find((item) => item.id !== current);
  if (!target) return null;

  async function translate() {
    if (!target) return;
    setBusy(true);
    setError(null);
    try {
      const { series: copy } = await api.translateSeries(series.id, target.id);
      toast({
        title: "Series translated.",
        description: `${copy.title} is ready in ${target.label}. Its episodes will be written and voiced in ${target.label}.`,
        tone: "success",
      });
      router.push(`/series/${copy.id}`);
    } catch (translateError) {
      setError(errorMessage(translateError));
      setBusy(false);
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        disabled={busy}
        aria-expanded={open}
        className="inline-flex h-10 items-center gap-2 rounded-lg border border-white/10 px-4 text-[0.78rem] text-muted transition hover:border-amber/25 hover:text-cream disabled:opacity-40"
      >
        <Languages className="size-3.5" />
        Translate to {target.label}
      </button>
      {open
        ? createPortal(
            // On the page body, above everything: the series header clips its children.
            <div
              className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4 backdrop-blur-sm"
              onClick={() => !busy && setOpen(false)}
            >
              <div
                role="dialog"
                aria-modal="true"
                aria-labelledby="translate-title"
                onClick={(event) => event.stopPropagation()}
                className="w-[min(24rem,100%)] rounded-xl border border-white/10 bg-surface p-5 shadow-[0_30px_60px_-30px_rgba(0,0,0,0.9)]"
              >
                <p id="translate-title" className="text-[0.85rem] text-cream">
                  Make a {target.label} copy of this series?
                </p>
                <p className="pretty mt-1.5 text-[0.68rem] leading-relaxed text-muted">
                  The bible, characters and story so far are translated into a
                  new series. Names stay the same. This series and its episodes
                  are not changed; new episodes in the copy are written and
                  voiced in {target.label}. Uses your writing model (a few
                  calls).
                </p>
                {error ? (
                  <p className="mt-2 text-[0.66rem] text-rose">{error}</p>
                ) : null}
                <div className="mt-3 flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setOpen(false)}
                    disabled={busy}
                    className="h-8 rounded-lg px-3 text-[0.72rem] text-muted transition hover:text-cream"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => void translate()}
                    disabled={busy}
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-amber px-3 text-[0.72rem] font-semibold text-ink transition hover:brightness-105 disabled:opacity-60"
                  >
                    {busy ? (
                      <Loader2 className="size-3.5 animate-spin" />
                    ) : null}
                    {busy ? "Translating…" : "Translate"}
                  </button>
                </div>
              </div>
            </div>,
            document.body,
          )
        : null}
    </>
  );
}
