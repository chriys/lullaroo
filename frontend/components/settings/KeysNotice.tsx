"use client";

import { KeyRound } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useUserKeys } from "@/hooks/useUserKeys";
import { api } from "@/lib/api";
import { hasLlmKey, hasVoiceKey } from "@/lib/keys";
import { cn } from "@/lib/format";

/**
 * Tells the director which of their own keys an action still needs, when the
 * studio runs on each director's keys.  Renders nothing otherwise.
 */
export function KeysNotice({
  needs = { llm: true, tts: true },
  userKeys,
  className,
}: {
  needs?: { llm?: boolean; tts?: boolean };
  /** Pass when the page already knows the mode; fetched otherwise. */
  userKeys?: boolean;
  className?: string;
}) {
  const { keys, ready } = useUserKeys();
  const [mode, setMode] = useState<boolean | undefined>(userKeys);

  useEffect(() => {
    if (userKeys !== undefined) {
      setMode(userKeys);
      return;
    }
    let cancelled = false;
    api
      .config()
      .then((config) => {
        if (!cancelled) setMode(Boolean(config.features.user_keys));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [userKeys]);

  if (!ready || !mode) return null;
  const missing: string[] = [];
  if (needs.llm && !hasLlmKey(keys)) missing.push("a writing model key");
  if (needs.tts && !hasVoiceKey(keys)) missing.push("a narration key");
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
        This studio runs on your own API keys. Add {missing.join(" and ")} before you start.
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
