"use client";

import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import type { EpisodeCard } from "@/lib/types";

/** Keeps a list of episode cards warm without hammering the API on hidden tabs. */
export function useLiveEpisodes(initial: EpisodeCard[], intervalMs = 5_000) {
  const [episodes, setEpisodes] = useState<EpisodeCard[]>(initial);
  const [offline, setOffline] = useState(false);
  const activeRef = useRef(true);

  useEffect(() => {
    activeRef.current = true;
    let timer: ReturnType<typeof setTimeout>;

    const schedule = () => {
      if (!activeRef.current) return;
      timer = setTimeout(tick, intervalMs);
    };

    const tick = async () => {
      if (!activeRef.current) return;
      if (typeof document !== "undefined" && document.hidden) {
        schedule();
        return;
      }
      try {
        const result = await api.listEpisodes(100);
        if (!activeRef.current) return;
        setEpisodes(result.episodes);
        setOffline(false);
      } catch {
        if (!activeRef.current) return;
        setOffline(true);
      }
      schedule();
    };

    const onVisible = () => {
      if (!document.hidden) void tick();
    };

    document.addEventListener("visibilitychange", onVisible);
    schedule();

    return () => {
      activeRef.current = false;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [intervalMs]);

  return { episodes, offline, setEpisodes };
}
