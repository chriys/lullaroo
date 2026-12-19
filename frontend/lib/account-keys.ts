import { api } from "./api";
import { EMPTY_KEYS, loadKeys, replaceCachedKeys, syncedFlag, type UserKeys } from "./keys";
import type { SavedKeys } from "./types";

/**
 * Keys are saved to the signed-in account (encrypted on the server), so they
 * come back after a refresh, a new sign-in or on another browser.  This
 * browser keeps a copy only so the interface can show what is set.
 */

export function toSaved(keys: UserKeys): SavedKeys {
  return {
    llm_preset: keys.llmPreset,
    llm_base_url: keys.llmBaseUrl.trim(),
    llm_api_key: keys.llmApiKey.trim(),
    llm_model: keys.llmModel.trim(),
    llm_reasoning_effort: keys.llmReasoningEffort.trim(),
    elevenlabs_api_key: keys.elevenlabsApiKey.trim(),
    google_tts_api_key: keys.googleTtsApiKey.trim(),
    fal_key: keys.falKey.trim(),
  };
}

export function fromSaved(saved: SavedKeys): UserKeys {
  return {
    llmPreset: saved.llm_preset || EMPTY_KEYS.llmPreset,
    llmBaseUrl: saved.llm_base_url ?? "",
    llmApiKey: saved.llm_api_key ?? "",
    llmModel: saved.llm_model ?? "",
    llmReasoningEffort: saved.llm_reasoning_effort ?? "",
    elevenlabsApiKey: saved.elevenlabs_api_key ?? "",
    googleTtsApiKey: saved.google_tts_api_key ?? "",
    falKey: saved.fal_key ?? "",
  };
}

function hasAnyKey(keys: UserKeys): boolean {
  return Boolean(
    keys.llmApiKey || keys.elevenlabsApiKey || keys.googleTtsApiKey || keys.falKey,
  );
}

let pending: Promise<void> | null = null;

/**
 * Bring this browser's copy in line with the account, once per page load.
 * Keys saved in this browser before they were kept on the account are
 * uploaded the first time.
 */
export function syncAccountKeys(): Promise<void> {
  if (typeof window === "undefined") return Promise.resolve();
  pending ??= (async () => {
    try {
      const { keys, saved } = await api.savedKeys();
      const firstSync = !window.localStorage.getItem(syncedFlag());
      if (saved) {
        replaceCachedKeys(fromSaved(keys));
      } else if (firstSync && hasAnyKey(loadKeys())) {
        // Keys typed in this browser before they were kept on the account.
        await api.saveAccountKeys(toSaved(loadKeys()));
      } else if (hasAnyKey(loadKeys())) {
        // Removed on another browser: drop this stale copy too.
        replaceCachedKeys(null);
      }
      window.localStorage.setItem(syncedFlag(), "1");
    } catch {
      // Offline or signed out: keep the copy this browser has.
      pending = null;
    }
  })();
  return pending;
}

/** Forget the synced state (after signing out, or when the account changes). */
export function resetAccountKeysSync(): void {
  pending = null;
}

export async function saveAccountKeys(keys: UserKeys): Promise<void> {
  const saved = toSaved(keys);
  await api.saveAccountKeys(saved);
  replaceCachedKeys(fromSaved(saved));
}

export async function removeAccountKeys(): Promise<void> {
  await api.deleteAccountKeys();
  replaceCachedKeys(null);
}
