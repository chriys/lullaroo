"use client";

import {
  ArrowUpRight,
  Download,
  FileText,
  Headphones,
  Loader2,
  Package,
  RotateCcw,
  Video,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Waveform } from "@/components/ui/Waveform";
import { downloadUrl, episodeArtifact, mediaUrl } from "@/lib/api";
import { cn, formatBytes, formatMinutes, relativeTime } from "@/lib/format";
import { stageDescription, stageLabel, statusLabel } from "@/lib/stages";
import type { EpisodeSummary } from "@/lib/types";

export function ProductionStatus({
  episode,
  busy,
  onContinue,
  onCancel,
}: {
  episode: EpisodeSummary;
  busy: boolean;
  onContinue: () => Promise<void>;
  onCancel: () => Promise<void>;
}) {
  const [confirmCancel, setConfirmCanceller] = useState(false);
  const [pending, setPending] = useState<"cancel" | "continue" | null>(null);

  if (episode.status === "completed") {
    return <ShippingCard episode={episode} />;
  }

  if (["rejected", "cancelled"].includes(episode.status)) {
    return <ClosedCard episode={episode} />;
  }

  if (episode.status === "failed") {
    const provider = providerProblem(episode.error);
    return (
      <div className="panel overflow-hidden">
        <div className="border-b border-white/[0.07] p-5">
          <Badge tone="danger">{statusLabel(episode.status)}</Badge>
          <h2 className="display mt-3 text-[1.45rem] leading-tight text-cream">
            {provider?.title ?? "The line stopped."}
          </h2>
          <p className="mt-1.5 text-[0.76rem] leading-relaxed text-muted">
            {provider
              ? "Nothing already made is lost. Fix the account, then retry from the checkpoint."
              : "An agent raised an error and the room paused where it stood."}
          </p>
          {episode.error ? (
            <pre className="mt-3 max-h-32 overflow-auto whitespace-pre-wrap rounded-lg border border-rose/20 bg-black/35 p-3 font-mono text-[0.62rem] leading-relaxed text-rose/90">
              {episode.error}
            </pre>
          ) : null}
        </div>
        <div className="space-y-2 p-5">
          {episode.can_resume ? (
            <Button
              variant="primary"
              className="w-full"
              loading={pending === "continue"}
              disabled={busy}
              onClick={async () => {
                setPending("continue");
                try {
                  await onContinue();
                } finally {
                  setPending(null);
                }
              }}
              icon={<RotateCcw className="size-4" />}
            >
              Retry from the checkpoint
            </Button>
          ) : null}
          <Link
            href="/new"
            className="flex h-10 w-full items-center justify-center gap-2 rounded-xl border border-white/10 text-[0.78rem] text-muted transition hover:border-amber/25 hover:text-cream"
          >
            Start a new episode
            <ArrowUpRight className="size-3.5" />
          </Link>
        </div>
      </div>
    );
  }

  const queued = episode.status === "queued";
  const interrupted = episode.status === "interrupted";

  return (
    <div className="panel relative overflow-hidden">
      <div className="pointer-events-none absolute -right-12 -top-16 size-48 rounded-full bg-amber/[0.07] blur-3xl" />
      <div className="relative border-b border-white/[0.07] p-5">
        <div className="flex items-start justify-between gap-3">
          <Badge tone={queued ? "neutral" : "live"}>
            {queued ? "Queued" : interrupted ? "Interrupted" : "In production"}
          </Badge>
          <span className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
            {relativeTime(episode.updated_at)}
          </span>
        </div>
        <h2 className="display mt-3 text-[1.5rem] leading-tight text-cream">
          {interrupted ? "The thread is still here." : queued ? "Waiting for the room." : "The room is working."}
        </h2>
        <p className="pretty mt-1.5 text-[0.76rem] leading-relaxed text-muted">
          {queued
            ? "The brief is on the desk. An agent will pick it up momentarily."
            : interrupted
              ? "The server stopped mid-run. The checkpoint is intact and can be picked up."
              : stageDescription(episode.stage)}
        </p>
        <div className="mt-4 flex items-center justify-between gap-3">
          <span className="font-mono text-[0.52rem] uppercase tracking-[0.14em] text-amber/70">
            {stageLabel(episode.stage)}
          </span>
          <span className="font-mono text-[0.5rem] uppercase tracking-[0.12em] text-faint">
            {episode.id}
          </span>
        </div>
        <Waveform
          active={episode.status === "running"}
          flat={episode.status !== "running"}
          bars={36}
          className="mt-2 h-10"
        />
      </div>
      <div className="space-y-2 p-5">
        {episode.can_resume ? (
          <Button
            variant="primary"
            className="w-full"
            loading={pending === "continue"}
            disabled={busy}
            onClick={async () => {
              setPending("continue");
              try {
                await onContinue();
              } finally {
                setPending(null);
              }
            }}
            icon={<RotateCcw className="size-4" />}
          >
            {interrupted ? "Continue the run" : "Open in the room"}
          </Button>
        ) : null}

        {confirmCancel ? (
          <div className="rounded-xl border border-rose/25 bg-rose/[0.05] p-3">
            <p className="text-[0.7rem] leading-relaxed text-cream/75">
              Cancelling stops the line and closes the episode. This cannot be undone.
            </p>
            <div className="mt-2.5 flex items-center gap-2">
              <Button
                variant="danger"
                size="sm"
                className="flex-1"
                loading={pending === "cancel"}
                disabled={busy}
                onClick={async () => {
                  setPending("cancel");
                  try {
                    await onCancel();
                  } finally {
                    setPending(null);
                    setConfirmCanceller(false);
                  }
                }}
              >
                Yes, cancel the run
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setConfirmCanceller(false)}
                disabled={busy}
              >
                Keep going
              </Button>
            </div>
          </div>
        ) : (
          <button
            onClick={() => setConfirmCanceller(true)}
            disabled={busy || !episode.can_cancel}
            className={cn(
              "w-full rounded-lg py-2 text-center font-mono text-[0.54rem] uppercase tracking-[0.16em] text-faint transition hover:text-rose",
              "disabled:opacity-30",
            )}
          >
            Cancel run
          </button>
        )}
        <p className="text-center text-[0.6rem] leading-relaxed text-faint">
          You can close this tab. The room keeps working until the next gate.
        </p>
      </div>
    </div>
  );
}

function ShippingCard({ episode }: { episode: EpisodeSummary }) {
  const pkg = episode.package;
  const links = [
    {
      label: "Polished script",
      detail: "Markdown",
      href: episodeArtifact(episode.id, "polished-script", true),
      icon: FileText,
    },
    {
      label: "Narration",
      detail: "MP3",
      href: episode.audio_url ? downloadUrl(episode.audio_url) : undefined,
      icon: Headphones,
    },
    {
      label: "Animated cut",
      detail: "MP4",
      href: episode.video_url ? downloadUrl(episode.video_url) : undefined,
      icon: Video,
    },
    {
      label: "Manifest",
      detail: "JSON",
      href: pkg?.manifest_url ? mediaUrl(pkg.manifest_url) : undefined,
      icon: Package,
    },
  ].filter((item) => item.href);

  return (
    <div className="panel relative overflow-hidden">
      <div className="pointer-events-none absolute -right-10 -top-16 size-48 rounded-full bg-sage/[0.07] blur-3xl" />
      <div className="relative border-b border-white/[0.07] p-5">
        <div className="flex items-center justify-between">
          <Badge tone="ok">In canon</Badge>
          <span className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
            {formatMinutes(episode.duration_seconds)}
          </span>
        </div>
        <h2 className="display mt-3 text-[1.5rem] leading-tight text-cream">
          Ready for the world.
        </h2>
        <p className="pretty mt-1.5 text-[0.76rem] leading-relaxed text-muted">
          Packaged, approved and written into the series ledger. The next episode opens
          from this canon.
        </p>
      </div>
      <div className="space-y-3 p-5">
        {pkg?.zip_url ? (
          <a
            href={downloadUrl(pkg.zip_url)}
            className="inner-light flex h-11 w-full items-center justify-center gap-2.5 rounded-xl bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] text-[0.8rem] font-semibold text-ink shadow-[0_16px_36px_-18px_rgba(233,184,114,0.6)] transition hover:brightness-105"
          >
            <Download className="size-4" />
            Download the package
            {pkg.size_bytes ? (
              <span className="font-mono text-[0.6rem] font-normal opacity-70">
                {formatBytes(pkg.size_bytes)}
              </span>
            ) : null}
          </a>
        ) : null}
        <div className="grid grid-cols-2 gap-2">
          {links.map((link) => {
            const Icon = link.icon;
            return (
              <a
                key={link.label}
                href={link.href ?? undefined}
                className="group flex items-center gap-2.5 rounded-xl border border-white/[0.08] bg-white/[0.02] p-2.5 transition hover:border-amber/25"
              >
                <span className="grid size-7 place-items-center rounded-lg border border-white/10 text-faint transition group-hover:text-amber">
                  <Icon className="size-3.5" />
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-[0.68rem] text-cream/85">
                    {link.label}
                  </span>
                  <span className="block font-mono text-[0.46rem] uppercase tracking-[0.12em] text-faint">
                    {link.detail}
                  </span>
                </span>
              </a>
            );
          })}
        </div>
        <p className="flex items-center justify-center gap-1.5 pt-1 text-[0.6rem] text-faint">
          <Loader2 className="size-2.5 opacity-0" />
          Ledger entry added · episode {episode.id}
        </p>
      </div>
    </div>
  );
}

function ClosedCard({ episode }: { episode: EpisodeSummary }) {
  const rejected = episode.status === "rejected";
  return (
    <div className="panel p-5">
      <Badge tone={rejected ? "danger" : "neutral"}>{statusLabel(episode.status)}</Badge>
      <h2 className="display mt-3 text-[1.4rem] leading-tight text-cream">
        {rejected ? "Closed without shipping." : "The line was cancelled."}
      </h2>
      <p className="pretty mt-1.5 text-[0.76rem] leading-relaxed text-muted">
        {rejected
          ? "This episode will not be added to canon. The work stays in the archive."
          : "The run was stopped before the final gate. It can be read, but not resumed."}
      </p>
      <div className="mt-4 flex flex-col gap-2">
        <Link
          href="/new"
          className="flex h-10 items-center justify-center gap-2 rounded-xl bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] text-[0.78rem] font-semibold text-ink transition hover:brightness-105"
        >
          Brief a new episode
          <ArrowUpRight className="size-3.5" />
        </Link>
        <Link
          href="/archive"
          className="flex h-10 items-center justify-center gap-2 rounded-xl border border-white/10 text-[0.76rem] text-muted transition hover:border-amber/25 hover:text-cream"
        >
          Back to the archive
        </Link>
      </div>
    </div>
  );
}

/** Provider refusals the director can fix (see core/provider_errors.py). */
function providerProblem(error?: string | null): { title: string } | null {
  if (!error) return null;
  if (error.startsWith("Out of credit")) return { title: "Out of credit." };
  if (error.startsWith("Usage limit reached")) return { title: "Usage limit reached." };
  if (error.includes("rejected the API key")) return { title: "The API key was refused." };
  if (error.includes("is temporarily unavailable")) return { title: "The provider is busy." };
  return null;
}
