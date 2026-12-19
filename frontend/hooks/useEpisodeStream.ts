"use client";

import { useCallback, useEffect, useState } from "react";

import { API_BASE, api } from "@/lib/api";
import type { EpisodeSummary } from "@/lib/types";

/**
 * Subscribes to the backend's SSE control-room stream and keeps a single
 * EpisodeSummary warm. Falls back to polling if the stream drops.
 */
export function useEpisodeStream(episodeId: string, initial: EpisodeSummary) {
  const [episode, setEpisode] = useState<EpisodeSummary>(initial);
  const [connected, setConnected] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const next = await api.episode(episodeId);
      setEpisode(next);
      setStreamError(null);
      return next;
    } catch {
      return null;
    }
  }, [episodeId]);

  useEffect(() => {
    let disposed = false;
    let finished = false;
    const source = new EventSource(`${API_BASE}/episodes/${episodeId}/stream`, {
      withCredentials: true,
    });

    source.onopen = () => {
      if (disposed) return;
      setConnected(true);
      setStreamError(null);
    };

    source.addEventListener("state", (event) => {
      if (disposed) return;
      try {
        setEpisode(JSON.parse((event as MessageEvent).data) as EpisodeSummary);
        setConnected(true);
      } catch {
        // Ignore a malformed frame; the next tick will repair it.
      }
    });

    source.addEventListener("done", () => {
      finished = true;
      setConnected(false);
      source.close();
      void refresh();
    });

    source.addEventListener("error", (event) => {
      const data = (event as MessageEvent).data;
      if (typeof data === "string" && data.length) {
        try {
          const payload = JSON.parse(data) as { detail?: string };
          setStreamError(payload.detail ?? "The live stream closed.");
        } catch {
          setStreamError("The live stream closed.");
        }
      }
    });

    source.onerror = () => {
      if (disposed) return;
      setConnected(false);
    };

    const onFocus = () => {
      void refresh();
    };
    window.addEventListener("focus", onFocus);

    const poll = window.setInterval(() => {
      if (disposed || finished) return;
      if (source.readyState === EventSource.CLOSED) void refresh();
    }, 4_000);

    return () => {
      disposed = true;
      window.clearInterval(poll);
      window.removeEventListener("focus", onFocus);
      source.close();
    };
  }, [episodeId, refresh]);

  return { episode, connected, streamError, refresh, setEpisode };
}
