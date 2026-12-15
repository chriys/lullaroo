"use client";

import { KeyRound } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useUserKeys } from "@/hooks/useUserKeys";
import { api } from "@/lib/api";
import { keySources } from "@/lib/keys";
import { cn } from "@/lib/format";
import type { FeatureFlags } from "@/lib/types";

/**
 * Tells the director which keys an action still needs: ones they have not
 * entered and the studio does not share.  Renders nothing otherwise.
 */
export function KeysNotice({
  needs = { llm: true, tts: true },
  features,
  className,
}: {
  needs?: { llm?: boolean; tts?: boolean };
  /** Pass when the page already has the config; fetched otherwise. */
  features?: FeatureFlags;
  className?: string;
}) {
  const { keys, ready } = useUserKeys();
  const [flags, setFlags] = useState<FeatureFlags | undefined>(features);

  useEffect(() => {
    if (features !== undefined) {
      setFlags(features);
      return;
    }
    let cancelled = false;
    api
      .config()
      .then((config) => {
        if (!cancelled) setFlags(config.features);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [features]);

  if (!ready || !flags) return null;
  const sources = keySources(flags, keys);
  if (sources.mode === "server") return null;
  const missing: string[] = [];
  if (needs.llm && !sources.llm) missing.push("a writing model key");
  if (needs.tts && !sources.tts) missing.push("a narration key");
  if (!missing.length) return null;

  return (
    <div
      className={cn(
        "flex flex-wrap items-center gap-3 rounded-xl border border-amber/25 bg-amber/[0.05] px-4 py-3",
        className,
      )}
    >
      <KeyRound className="size-4 shrink-0 text-amber" />
      <p className="min-w-0 flex-1 text-[0.76rem] leading-relaxed text-cream/90">
        {sources.mode === "fallback"
          ? `This studio has no shared ${missing.length > 1 ? "keys" : "key"} for that. Add ${missing.join(" and ")} of your own before you start.`
          : `This studio runs on your own API keys. Add ${missing.join(" and ")} before you start.`}
      </p>
      <Link
        href="/settings"
        className="rounded-lg border border-amber/30 px-3 py-1.5 font-mono text-[0.55rem] uppercase tracking-[0.14em] text-amber transition hover:bg-amber/10"
      >
        Add keys
      </Link>
    </div>
  );
}
