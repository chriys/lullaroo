"use client";

import { useEffect, useState } from "react";

import { syncAccountKeys } from "@/lib/account-keys";
import { api, errorMessage } from "@/lib/api";
import { withUserKeys } from "@/lib/keys";
import type { TTSProviderConfig, TTSProviderId } from "@/lib/types";

/** The narration engines and their voices, as this director's keys see them. */
export function useNarrationConfig(): {
  providers: TTSProviderConfig[];
  defaultProvider: TTSProviderId;
  loading: boolean;
  error: string | null;
} {
  const [providers, setProviders] = useState<TTSProviderConfig[]>([]);
  const [defaultProvider, setDefaultProvider] = useState<TTSProviderId>("elevenlabs");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    (async () => {
      try {
        await syncAccountKeys();
        const config = withUserKeys(await api.config());
        if (!live) return;
        setProviders(config.tts?.providers ?? []);
        setDefaultProvider(config.tts?.default_provider ?? "elevenlabs");
      } catch (loadError) {
        if (live) setError(errorMessage(loadError));
      } finally {
        if (live) setLoading(false);
      }
    })();
    return () => {
      live = false;
    };
  }, []);

  return { providers, defaultProvider, loading, error };
}
