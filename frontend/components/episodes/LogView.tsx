"use client";

import { ScrollText } from "lucide-react";
import { useMemo, useState } from "react";

import { EmptyState } from "@/components/ui/EmptyState";
import { cn } from "@/lib/format";
import type { LogEntry } from "@/lib/types";

type Filter = "all" | "human" | "attention";

const LEVEL_COLORS: Record<string, string> = {
  info: "bg-sage/70",
  warn: "bg-amber",
  error: "bg-rose",
  human: "bg-amber-bright",
};

function timeOf(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "--:--";
  return date.toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

export function LogView({ logs }: { logs: LogEntry[] }) {
  const [filter, setFilter] = useState<Filter>("all");

  const ordered = useMemo(() => [...logs].reverse(), [logs]);
  const filtered = useMemo(() => {
    if (filter === "human") return ordered.filter((entry) => entry.level === "human");
    if (filter === "attention")
      return ordered.filter((entry) => ["warn", "error"].includes(entry.level));
    return ordered;
  }, [ordered, filter]);

  const counts = useMemo(
    () => ({
      all: logs.length,
      human: logs.filter((entry) => entry.level === "human").length,
      attention: logs.filter((entry) => ["warn", "error"].includes(entry.level)).length,
    }),
    [logs],
  );

  if (!logs.length) {
    return (
      <EmptyState
        icon={ScrollText}
        title="The room is silent."
        description="Agent activity, scoring decisions and human approvals will be logged here as the production line moves."
      />
    );
  }

  return (
    <div className="panel overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] px-5 py-3.5">
        <p className="eyebrow text-amber/80">Room log</p>
        <div className="flex rounded-lg border border-white/[0.08] bg-black/25 p-0.5">
          {(
            [
              ["all", `All ${counts.all}`],
              ["human", `Human ${counts.human}`],
              ["attention", `Attention ${counts.attention}`],
            ] as Array<[Filter, string]>
          ).map(([id, label]) => (
            <button
              key={id}
              onClick={() => setFilter(id)}
              className={cn(
                "rounded-md px-2.5 py-1.5 font-mono text-[0.48rem] uppercase tracking-[0.1em] transition",
                filter === id
                  ? "bg-white/[0.08] text-cream"
                  : "text-faint hover:text-muted",
              )}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <ol className="px-5 py-2">
        {filtered.map((entry, index) => {
          const human = entry.level === "human";
          const error = entry.level === "error";
          const warn = entry.level === "warn";
          return (
            <li
              key={`${entry.ts}-${index}`}
              className={cn(
                "relative flex gap-3.5 border-b border-white/[0.045] py-3 last:border-0",
                human && "-mx-2 rounded-lg bg-amber/[0.025] px-2",
              )}
            >
              <span
                className={cn(
                  "mt-1.5 size-1.5 shrink-0 rounded-full",
                  LEVEL_COLORS[entry.level] ?? "bg-white/20",
                  error && "shadow-[0_0_8px_rgba(217,138,120,0.6)]",
                )}
              />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                  <span
                    className={cn(
                      "font-mono text-[0.5rem] uppercase tracking-[0.14em]",
                      human ? "text-amber" : warn ? "text-amber/80" : error ? "text-rose" : "text-faint",
                    )}
                  >
                    {entry.node.replaceAll("_", " ")}
                  </span>
                  <span
                    className="font-mono text-[0.48rem] tracking-[0.08em] text-faint/50"
                    suppressHydrationWarning
                  >
                    {timeOf(entry.ts)}
                  </span>
                  {human ? (
                    <span className="rounded border border-amber/20 px-1 py-px font-mono text-[0.4rem] uppercase tracking-[0.12em] text-amber/80">
                      director
                    </span>
                  ) : null}
                </div>
                <p
                  className={cn(
                    "pretty mt-1 text-[0.76rem] leading-relaxed",
                    human ? "text-cream/85" : error ? "text-rose/90" : "text-cream/65",
                  )}
                >
                  {entry.message}
                </p>
              </div>
            </li>
          );
        })}
      </ol>
      {filtered.length === 0 ? (
        <p className="px-5 py-8 text-center text-[0.72rem] text-faint">
          Nothing in this filter yet.
        </p>
      ) : null}
    </div>
  );
}
