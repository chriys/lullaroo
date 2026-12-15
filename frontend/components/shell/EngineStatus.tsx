"use client";

import { useEffect, useState } from "react";

import { useUserKeys } from "@/hooks/useUserKeys";
import { api } from "@/lib/api";
import { keySources } from "@/lib/keys";
import type { EngineConfig, HealthReport } from "@/lib/types";
import { cn } from "@/lib/format";

export function EngineStatus({ engine }: { engine?: EngineConfig | null }) {
  const [health, setHealth] = useState<HealthReport | null>(null);
  const [online, setOnline] = useState<boolean | null>(engine ? true : null);
  const { keys } = useUserKeys();

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;

    async function check() {
      try {
        const report = await api.health();
        if (cancelled) return;
        setHealth(report);
        setOnline(true);
      } catch {
        if (cancelled) return;
        setOnline(false);
      } finally {
        if (!cancelled) timer = setTimeout(check, 20_000);
      }
    }

    void check();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  const sources = keySources(health?.features, keys);
  const ownLlm = sources.llm === "yours";
  const byok = sources.mode !== "server";
  const demo = !byok && (health?.features.demo ?? false);
  const provider = ownLlm
    ? "your keys"
    : sources.llm === "shared"
      ? `shared · ${health?.features.provider ?? "engine"}`
      : byok
        ? "your keys"
        : (health?.features.provider ?? engine?.provider ?? "engine");
  const model = ownLlm
    ? keys.llmModel
    : sources.llm === "shared"
      ? (health?.features.model ?? "")
      : byok
        ? "not set"
        : (health?.features.model ?? engine?.model ?? "offline");
  const flags = byok
    ? {
        llm: Boolean(sources.llm),
        tts: Boolean(sources.tts),
        images: Boolean(keys.falKey) || Boolean(health?.features.server_keys?.images),
      }
    : health?.features;
  const live = online === true;

  return (
    <div className="rounded-xl border border-white/[0.07] bg-black/20 p-3.5">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2">
          <span
            className={cn(
              "size-1.5 rounded-full",
              live
                ? "bg-sage shadow-[0_0_8px_rgba(163,184,146,0.7)]"
                : online === false
                  ? "bg-rose"
                  : "bg-faint animate-pulse",
            )}
          />
          <span className="font-mono text-[0.55rem] uppercase tracking-[0.2em] text-muted">
            {live ? "Engine live" : online === false ? "Engine offline" : "Connecting"}
          </span>
        </span>
        {demo ? (
          <span className="rounded-full border border-amber/25 bg-amber/[0.08] px-1.5 py-0.5 font-mono text-[0.46rem] uppercase tracking-[0.16em] text-amber">
            demo
          </span>
        ) : null}
      </div>
      <p className="mt-2 truncate font-mono text-[0.6rem] text-faint" title={`${provider} · ${model}`}>
        {provider} <span className="text-white/20">/</span> {model}
      </p>
      {health ? (
        <div className="mt-3 flex items-center gap-3 border-t border-white/[0.06] pt-2.5">
          <Feature on={Boolean(flags?.llm)} label="LLM" />
          <Feature on={Boolean(flags?.tts)} label="TTS" />
          <Feature on={Boolean(flags?.images)} label="Flux" />
        </div>
      ) : null}
    </div>
  );
}

function Feature({ on, label }: { on: boolean; label: string }) {
  return (
    <span className="flex items-center gap-1.5 font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
      <span className={cn("size-1 rounded-full", on ? "bg-amber/80" : "bg-white/15")} />
      {label}
    </span>
  );
}
