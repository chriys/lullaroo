import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Gauge,
  Info,
  ScrollText,
  Sparkles,
  X,
} from "lucide-react";

import { Badge } from "@/components/ui/Badge";
import { cn, formatNumber, relativeTime } from "@/lib/format";
import { actionLabel, gateLabel } from "@/lib/stages";
import type { ApprovalRecord, EpisodeSummary, UsageRecord } from "@/lib/types";

const METRICS: Array<{ key: keyof NonNullable<EpisodeSummary["qc"]>; label: string }> = [
  { key: "pacing", label: "Pacing" },
  { key: "tension", label: "Tension" },
  { key: "dialogue", label: "Dialogue" },
  { key: "emotional_payoff", label: "Payoff" },
  { key: "continuity", label: "Continuity" },
  { key: "cliffhanger", label: "Cliffhanger" },
];

export function CriticCard({ episode }: { episode: EpisodeSummary }) {
  const qc = episode.qc;
  const continuity = episode.continuity;
  if (!qc && !continuity) return null;

  return (
    <div className="panel overflow-hidden">
      {qc ? (
        <>
          <div className="flex items-center justify-between border-b border-white/[0.07] px-5 py-3.5">
            <span className="flex items-center gap-2 font-mono text-[0.52rem] uppercase tracking-[0.16em] text-faint">
              <Sparkles className="size-3 text-amber/70" />
              The critic
            </span>
            <Badge tone={qc.passed ? "ok" : "warn"}>
              {qc.passed ? "passing" : "below bar"}
            </Badge>
          </div>
          <div className="p-5">
            <div className="flex items-end justify-between">
              <p className="display text-[2.3rem] leading-none text-cream">
                {qc.overall.toFixed(1)}
                <span className="ml-1 font-mono text-[0.55rem] uppercase tracking-[0.14em] text-faint">
                  / 10
                </span>
              </p>
              <span className="font-mono text-[0.48rem] uppercase tracking-[0.14em] text-faint">
                final pass
              </span>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2.5">
              {METRICS.map((metric) => {
                const value = Number(qc[metric.key] ?? 0);
                return (
                  <div key={metric.key}>
                    <div className="flex items-baseline justify-between">
                      <span className="font-mono text-[0.46rem] uppercase tracking-[0.1em] text-faint">
                        {metric.label}
                      </span>
                      <span className="font-mono text-[0.5rem] text-cream/60">
                        {value.toFixed(1)}
                      </span>
                    </div>
                    <div className="mt-1 h-[3px] overflow-hidden rounded-full bg-white/[0.07]">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-amber/70 to-amber-bright"
                        style={{ width: `${Math.max(3, value * 10)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            {qc.strengths.length ? (
              <div className="mt-4 border-t border-white/[0.06] pt-3">
                <p className="mb-1.5 font-mono text-[0.46rem] uppercase tracking-[0.14em] text-sage/80">
                  Keeping
                </p>
                <ul className="space-y-1">
                  {qc.strengths.slice(0, 3).map((item) => (
                    <li key={item} className="flex gap-2 text-[0.66rem] leading-relaxed text-muted">
                      <Check className="mt-0.5 size-2.5 shrink-0 text-sage" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {qc.improvements.length ? (
              <div className="mt-3">
                <p className="mb-1.5 font-mono text-[0.46rem] uppercase tracking-[0.14em] text-amber/80">
                  Pushing on
                </p>
                <ul className="space-y-1">
                  {qc.improvements.slice(0, 3).map((item) => (
                    <li key={item} className="flex gap-2 text-[0.66rem] leading-relaxed text-muted">
                      <span className="mt-[5px] size-1 shrink-0 rounded-full bg-amber/70" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        </>
      ) : null}

      {continuity ? (
        <div className={cn("px-5 py-4", qc && "border-t border-white/[0.07]")}>
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
              <CheckCircle2
                className={cn("size-3", continuity.passed ? "text-sage" : "text-amber")}
              />
              Continuity
            </span>
            <span className="font-mono text-[0.48rem] uppercase tracking-[0.12em] text-faint">
              {continuity.issues.length
                ? `${continuity.issues.length} flagged`
                : "clear"}
            </span>
          </div>
          {continuity.summary ? (
            <p className="pretty mt-1.5 text-[0.66rem] leading-relaxed text-muted">
              {continuity.summary}
            </p>
          ) : null}
          {continuity.issues.slice(0, 3).map((issue, index) => (
            <div
              key={`${issue.where}-${index}`}
              className="mt-2 rounded-lg border border-white/[0.06] bg-black/20 p-2.5"
            >
              <div className="flex items-center gap-2">
                <span
                  className={cn(
                    "font-mono text-[0.42rem] uppercase tracking-[0.12em]",
                    issue.severity === "high"
                      ? "text-rose"
                      : issue.severity === "medium"
                        ? "text-amber"
                        : "text-faint",
                  )}
                >
                  {issue.severity}
                </span>
                <span className="truncate font-mono text-[0.45rem] uppercase tracking-[0.08em] text-faint">
                  {issue.where}
                </span>
              </div>
              <p className="mt-1 text-[0.64rem] leading-relaxed text-cream/70">{issue.issue}</p>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export function NotesCard({ episode }: { episode: EpisodeSummary }) {
  const notes = [...(episode.media_notes ?? [])];
  if (
    episode.narration_available === false &&
    !notes.some((note) => /silence|openai|tts/i.test(note))
  ) {
    notes.push(
      episode.tts?.provider_available === false
        ? "Narration rendered as timed silence (no TTS key)."
        : "Narration fell back to silence on some lines.",
    );
  }
  if (episode.error) notes.push(episode.error);
  if (!notes.length) return null;

  return (
    <div className="panel p-5">
      <div className="flex items-center gap-2">
        <AlertTriangle className="size-3.5 text-amber/70" />
        <p className="eyebrow">Production notes</p>
      </div>
      <ul className="mt-3 space-y-2">
        {notes.map((note, index) => (
          <li
            key={`${index}-${note.slice(0, 20)}`}
            className="flex gap-2 text-[0.68rem] leading-relaxed text-muted"
          >
            <Info className="mt-0.5 size-3 shrink-0 text-faint" />
            <span>{note}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ApprovalsCard({ approvals }: { approvals: ApprovalRecord[] }) {
  if (!approvals.length) return null;
  return (
    <div className="panel p-5">
      <div className="flex items-center gap-2">
        <ScrollText className="size-3.5 text-amber/70" />
        <p className="eyebrow">Director&apos;s decisions</p>
      </div>
      <ol className="mt-3 space-y-3">
        {approvals.map((approval, index) => {
          const rejected = approval.action === "reject";
          const approve = approval.action === "approve";
          return (
            <li key={`${approval.at}-${index}`} className="flex gap-2.5">
              <span
                className={cn(
                  "mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border",
                  rejected
                    ? "border-rose/30 text-rose"
                    : approve
                      ? "border-sage/30 text-sage"
                      : "border-amber/30 text-amber",
                )}
              >
                {rejected ? (
                  <X className="size-2.5" />
                ) : (
                  <Check className="size-2.5" />
                )}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-[0.7rem] text-cream/80">
                  {actionLabel(approval.action as never)}
                  <span className="text-faint"> · {gateLabel(approval.gate as never)}</span>
                </p>
                {approval.notes ? (
                  <p className="pretty mt-0.5 text-[0.64rem] italic leading-relaxed text-faint">
                    “{approval.notes}”
                  </p>
                ) : null}
                <p className="mt-0.5 font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint/60">
                  {relativeTime(approval.at)}
                </p>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

export function UsageCard({ usage }: { usage: Partial<UsageRecord> }) {
  if (!usage.calls) return null;
  const nodes = Object.entries(usage.by_node ?? {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3);
  return (
    <div className="panel p-5">
      <div className="flex items-center justify-between">
        <span className="flex items-center gap-2">
          <Gauge className="size-3.5 text-amber/60" />
          <p className="eyebrow">Model usage</p>
        </span>
        <span className="font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
          this episode
        </span>
      </div>
      <div className="mt-3 grid grid-cols-3 gap-2">
        <div>
          <p className="font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">Calls</p>
          <p className="mt-0.5 text-[0.85rem] text-cream/85">{usage.calls}</p>
        </div>
        <div>
          <p className="font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">Tokens</p>
          <p className="mt-0.5 text-[0.85rem] text-cream/85">
            {formatNumber((usage.prompt_tokens ?? 0) + (usage.completion_tokens ?? 0))}
          </p>
        </div>
        <div>
          <p className="font-mono text-[0.44rem] uppercase tracking-[0.1em] text-faint">Time</p>
          <p className="mt-0.5 text-[0.85rem] text-cream/85">
            {usage.latency_s ? `${Math.round(usage.latency_s)}s` : "—"}
          </p>
        </div>
      </div>
      {nodes.length ? (
        <div className="mt-3 space-y-1 border-t border-white/[0.06] pt-2.5">
          {nodes.map(([node, tokens]) => (
            <div key={node} className="flex items-center justify-between gap-2">
              <span className="truncate font-mono text-[0.46rem] uppercase tracking-[0.08em] text-faint">
                {node.replaceAll("_", " ")}
              </span>
              <span className="font-mono text-[0.46rem] text-faint/70">
                {formatNumber(tokens)}
              </span>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
