"use client";

import {
  ChevronLeft,
  FileText,
  GitBranch,
  ImageIcon,
  Mic2,
  ScrollText,
  Wifi,
  WifiOff,
} from "lucide-react";
import Link from "next/link";
import { motion } from "framer-motion";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { useEpisodeStream } from "@/hooks/useEpisodeStream";
import { api, errorMessage, mediaUrl } from "@/lib/api";
import { cn, formatLongDate, formatMinutes, formatNumber, relativeTime } from "@/lib/format";
import { currentStageIndex, statusLabel, statusTone } from "@/lib/stages";
import { GATE_TAB, TABS, type TabId } from "@/lib/tabs";
import type { EpisodeSummary, ResumeInput } from "@/lib/types";

import {
  ApprovalsCard,
  CriticCard,
  NotesCard,
  UsageCard,
} from "./AsideCards";
import { AudioPlayer } from "./AudioPlayer";
import { CoverArt } from "./CoverArt";
import { GatePanel } from "./GatePanel";
import { LanguageVersions } from "./LanguageVersions";
import { LogView } from "./LogView";
import { ManuscriptView } from "./ManuscriptView";
import { OutlineView } from "./OutlineView";
import { PictureView } from "./PictureView";
import { ProductionStatus } from "./ProductionStatus";
import { StageRail } from "./StageRail";
import { VoiceView } from "./VoiceView";
import { Badge } from "@/components/ui/Badge";
import { ScoreRing } from "@/components/ui/ScoreRing";
import { useToast } from "@/components/ui/Toast";

const TAB_ICONS: Record<TabId, ReactNode> = {
  manuscript: <FileText className="size-3.5" />,
  outline: <GitBranch className="size-3.5" />,
  voice: <Mic2 className="size-3.5" />,
  picture: <ImageIcon className="size-3.5" />,
  log: <ScrollText className="size-3.5" />,
};

export function EpisodeRoom({ initial }: { initial: EpisodeSummary }) {
  const { episode, connected, streamError, refresh } = useEpisodeStream(
    initial.id,
    initial,
  );
  const { toast } = useToast();
  const [tab, setTab] = useState<TabId>(() =>
    initial.review?.gate ? GATE_TAB[initial.review.gate] ?? "manuscript" : "manuscript",
  );
  const [busy, setBusy] = useState(false);
  const gateRef = useRef(initial.review?.gate ?? null);

  useEffect(() => {
    const nextGate = episode.review?.gate ?? null;
    if (nextGate && nextGate !== gateRef.current) {
      setTab(GATE_TAB[nextGate] ?? "manuscript");
    }
    gateRef.current = nextGate;
  }, [episode.review?.gate]);

  async function sendDecision(input: ResumeInput) {
    setBusy(true);
    try {
      await api.resume(episode.id, input);
      toast({
        title: "Decision sent.",
        description:
          input.action === "reject"
            ? "The episode is closed without shipping."
            : "The room is moving again.",
        tone: input.action === "reject" ? "info" : "success",
      });
      await refresh();
    } catch (error) {
      toast({ title: "The decision did not land.", description: errorMessage(error), tone: "error" });
      await refresh();
    } finally {
      setBusy(false);
    }
  }

  async function cancelRun() {
    setBusy(true);
    try {
      await api.cancel(episode.id);
      toast({ title: "Run cancelled.", description: "The line has stopped.", tone: "info" });
      await refresh();
    } catch (error) {
      toast({ title: "Could not cancel.", description: errorMessage(error), tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  async function continueRun() {
    setBusy(true);
    try {
      await api.continueRun(episode.id);
      toast({ title: "Picked up.", description: "The room is moving again.", tone: "success" });
      await refresh();
    } catch (error) {
      toast({ title: "Could not resume.", description: errorMessage(error), tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  const cover = mediaUrl(episode.cover_url);
  const review = episode.review;
  const active = ["running", "queued", "awaiting_review", "interrupted"].includes(
    episode.status,
  );
  const counts: Partial<Record<TabId, number>> = {
    outline: episode.outline_scores?.length || undefined,
    voice: episode.tts?.segment_count,
    picture: episode.images?.length,
    log: episode.logs?.length,
  };

  const actionPanel = review ? (
    <GatePanel
      episode={episode}
      busy={busy}
      onResume={sendDecision}
      onInspect={(nextTab) => setTab(nextTab)}
    />
  ) : (
    <ProductionStatus
      episode={episode}
      busy={busy}
      onCancel={cancelRun}
      onContinue={continueRun}
    />
  );

  return (
    <div className="pb-4">
      <div className="flex items-center justify-between gap-3">
        <Link
          href="/"
          className="group flex items-center gap-1.5 font-mono text-[0.54rem] uppercase tracking-[0.16em] text-faint transition hover:text-cream"
        >
          <ChevronLeft className="size-3.5 transition-transform group-hover:-translate-x-0.5" />
          Back to the studio
        </Link>
        <div className="flex items-center gap-3 font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
          <span className="hidden sm:inline">{formatLongDate()}</span>
          <span
            className={cn(
              "flex items-center gap-1.5 rounded-full border px-2.5 py-1",
              connected
                ? "border-sage/25 text-sage"
                : active
                  ? "border-amber/20 text-amber/80"
                  : "border-white/10 text-faint",
            )}
          >
            {connected ? <Wifi className="size-3" /> : <WifiOff className="size-3" />}
            {connected ? "Live room" : episode.is_terminal ? "Closed" : "Reconnecting"}
          </span>
        </div>
      </div>

      <section className="relative mt-4 overflow-hidden rounded-[26px] border border-white/[0.08] bg-surface">
        {cover ? (
          <div className="absolute inset-0" aria-hidden="true">
            <img
              src={cover}
              alt=""
              className="h-full w-full scale-110 object-cover opacity-20 blur-[10px] animate-drift"
            />
            <div className="absolute inset-0 bg-gradient-to-r from-canvas via-canvas/95 to-canvas/55" />
            <div className="absolute inset-0 bg-gradient-to-t from-canvas/85 via-transparent to-transparent" />
          </div>
        ) : (
          <div className="pointer-events-none absolute -right-20 -top-24 size-[380px] rounded-full bg-amber/[0.08] blur-3xl animate-breathe" />
        )}

        <div className="relative flex flex-col gap-5 p-5 sm:flex-row sm:items-end sm:gap-7 sm:p-8">
          <div className="w-[92px] shrink-0 sm:w-[142px]">
            <CoverArt
              src={cover}
              title={episode.title}
              seed={episode.id}
              className="aspect-[3/4] w-full rounded-xl border border-white/[0.12] shadow-[0_30px_60px_-30px_rgba(0,0,0,0.9)]"
            />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <Badge tone={statusTone(episode.status)}>{statusLabel(episode.status)}</Badge>
              <span className="font-mono text-[0.52rem] uppercase tracking-[0.16em] text-faint">
                {episode.id}
              </span>
              <span className="h-3 w-px bg-white/10" />
              <Link
                href={`/series/${episode.series_id}`}
                className="font-mono text-[0.52rem] uppercase tracking-[0.16em] text-faint transition hover:text-amber"
              >
                {episode.series_title || "Lullaroo"}
              </Link>
              {episode.episode_number ? (
                <span className="font-mono text-[0.52rem] uppercase tracking-[0.16em] text-faint/60">
                  EP {String(episode.episode_number).padStart(2, "0")}
                </span>
              ) : null}
            </div>
            <h1 className="display mt-3 balance text-[2rem] leading-[0.98] text-cream sm:text-[2.9rem] lg:text-[3.3rem]">
              {episode.title}
            </h1>
            <p className="pretty mt-2.5 max-w-2xl text-[0.8rem] leading-relaxed text-cream/60 sm:text-[0.88rem]">
              {episode.logline ||
                episode.brief?.goal ||
                "The room is reading the brief and finding the spine of the episode."}
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 font-mono text-[0.52rem] uppercase tracking-[0.13em] text-faint">
              {episode.genre ? <span>{episode.genre}</span> : null}
              {episode.tone ? <span>{episode.tone}</span> : null}
              <span>
                {episode.brief?.target_length_minutes ?? 15} min target
              </span>
              {episode.duration_seconds ? (
                <span>{formatMinutes(episode.duration_seconds)} cut</span>
              ) : null}
              {episode.word_count ? (
                <span>{formatNumber(episode.word_count)} words</span>
              ) : null}
              <span>Updated {relativeTime(episode.updated_at)}</span>
            </div>
          </div>
          {episode.score ? (
            <div className="hidden shrink-0 self-center sm:block">
              <div className="rounded-full border border-white/10 bg-canvas/60 p-1.5 backdrop-blur">
                <ScoreRing score={episode.score} size={92} label="critic" />
              </div>
            </div>
          ) : null}
        </div>
      </section>

      <div className="mt-4">
        <StageRail episode={episode} />
      </div>

      {streamError ? (
        <div className="mt-3 flex items-center gap-2 rounded-xl border border-rose/20 bg-rose/[0.04] px-4 py-2.5 text-[0.72rem] text-rose">
          <WifiOff className="size-3.5 shrink-0" />
          {streamError} Any decision you submit will still reach the room.
        </div>
      ) : null}

      <div className="mt-4 xl:hidden">{actionPanel}</div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1fr)_392px] xl:items-start">
        <div className="order-1 min-w-0">
          <div className="flex items-center gap-1 overflow-x-auto border-b border-white/[0.07] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
            {TABS.map((item) => {
              const isActive = tab === item.id;
              const count = counts[item.id];
              return (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  className={cn(
                    "relative flex shrink-0 items-center gap-2 px-3.5 py-3 text-[0.78rem] transition-colors",
                    isActive ? "text-cream" : "text-faint hover:text-muted",
                  )}
                >
                  <span className={cn(isActive ? "text-amber" : "text-faint/80")}>
                    {TAB_ICONS[item.id]}
                  </span>
                  {item.label}
                  {count ? (
                    <span
                      className={cn(
                        "rounded-full border px-1.5 py-px font-mono text-[0.44rem]",
                        isActive
                          ? "border-amber/25 text-amber/80"
                          : "border-white/10 text-faint/70",
                      )}
                    >
                      {count}
                    </span>
                  ) : null}
                  {isActive ? (
                    <motion.span
                      layoutId="episode-tab"
                      className="absolute inset-x-2 -bottom-px h-[2px] rounded-full bg-gradient-to-r from-amber-bright to-ember"
                      transition={{ type: "spring", stiffness: 380, damping: 32 }}
                    />
                  ) : null}
                </button>
              );
            })}
          </div>

          <div className="pt-4">
            {tab === "manuscript" ? <ManuscriptView episode={episode} /> : null}
            {tab === "outline" ? <OutlineView episode={episode} /> : null}
            {tab === "voice" ? (
              episode.status === "completed" ? (
                <LanguageVersions episodeId={episode.id}>
                  <VoiceView episode={episode} />
                </LanguageVersions>
              ) : (
                <VoiceView episode={episode} />
              )
            ) : null}
            {tab === "picture" ? <PictureView episode={episode} /> : null}
            {tab === "log" ? <LogView logs={episode.logs} /> : null}
          </div>
        </div>

        <aside className="order-2 space-y-4 xl:sticky xl:top-24">
          <div className="hidden xl:block">{actionPanel}</div>
          {episode.audio_url && tab !== "voice" ? (
            <div className="hidden xl:block">
              <AudioPlayer
                compact
                src={mediaUrl(episode.audio_url) ?? ""}
                title="Episode audio"
                subtitle={`${formatMinutes(episode.audio_duration)} · ${
                  episode.narration_available === false
                    ? episode.tts?.provider_available === false
                      ? "timed silence"
                      : "partial narration"
                    : episode.sfx?.available
                      ? `mix · ${episode.tts?.provider_label ?? "narration"}`
                      : episode.tts?.provider_label ?? "narration"
                }`}
                durationHint={episode.audio_duration}
              />
            </div>
          ) : null}
          <CriticCard episode={episode} />
          <NotesCard episode={episode} />
          <ApprovalsCard approvals={episode.approvals} />
          <UsageCard usage={episode.usage} />
          <div className="hidden items-center justify-between px-1 font-mono text-[0.46rem] uppercase tracking-[0.14em] text-faint/50 xl:flex">
            <span>Room open</span>
            <span>{currentStageIndex(episode.stage, episode.status, episode.gate)}/8</span>
          </div>
        </aside>
      </div>
    </div>
  );
}
