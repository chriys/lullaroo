import type { FeatureFlags, StudioConfig, TTSProviderId } from "./types";

/**
 * The director's own provider keys ("bring your own key").
 *
 * They are saved to the signed-in account (see ``account-keys.ts``); this
 * browser keeps a copy in localStorage so the interface knows what is set.
 * When accounts are off they also travel to the studio API as headers.
 */
export interface UserKeys {
  llmPreset: string;
  llmBaseUrl: string;
  llmModel: string;
  llmApiKey: string;
  llmReasoningEffort: string;
  elevenlabsApiKey: string;
  googleTtsApiKey: string;
  falKey: string;
}

export interface LlmPreset {
  id: string;
  label: string;
  baseUrl: string;
  model: string;
  reasoningEffort?: string;
  keyUrl?: string;
}

export const LLM_PRESETS: LlmPreset[] = [
  {
    id: "gemini",
    label: "Google Gemini",
    baseUrl: "https://generativelanguage.googleapis.com/v1beta/openai/",
    model: "gemini-3.5-flash-lite",
    reasoningEffort: "low",
    keyUrl: "https://aistudio.google.com/apikey",
  },
  {
    id: "deepseek",
    label: "DeepSeek",
    baseUrl: "https://api.deepseek.com",
    model: "deepseek-chat",
    keyUrl: "https://platform.deepseek.com/api_keys",
  },
  {
    id: "openai",
    label: "OpenAI",
    baseUrl: "https://api.openai.com/v1",
    model: "gpt-4.1-mini",
    keyUrl: "https://platform.openai.com/api-keys",
  },
  {
    id: "groq",
    label: "Groq",
    baseUrl: "https://api.groq.com/openai/v1",
    model: "openai/gpt-oss-120b",
    keyUrl: "https://console.groq.com/keys",
  },
  {
    id: "openrouter",
    label: "OpenRouter",
    baseUrl: "https://openrouter.ai/api/v1",
    model: "",
    keyUrl: "https://openrouter.ai/keys",
  },
  {
    id: "mistral",
    label: "Mistral",
    baseUrl: "https://api.mistral.ai/v1",
    model: "mistral-large-latest",
    keyUrl: "https://console.mistral.ai/api-keys",
  },
  { id: "custom", label: "Other (OpenAI-compatible)", baseUrl: "", model: "" },
];

export const EMPTY_KEYS: UserKeys = {
  llmPreset: "gemini",
  llmBaseUrl: "",
  llmModel: "",
  llmApiKey: "",
  llmReasoningEffort: "",
  elevenlabsApiKey: "",
  googleTtsApiKey: "",
  falKey: "",
};

const LEGACY_STORAGE_KEY = "lullaroo.keys.v1";
let keyOwner = "";

/**
 * Keys are stored per signed-in account, so a second person signing in on the
 * same browser never uses the first person's keys.  Set by the studio shell.
 */
export function setKeyOwner(userId: string): void {
  keyOwner = userId;
}

/** Set once this browser's copy has been matched with the account. */
export function syncedFlag(): string {
  return `${storageKey()}:synced`;
}

/** This browser's copy of the account's keys; null removes it. */
export function replaceCachedKeys(keys: UserKeys | null): void {
  if (keys) window.localStorage.setItem(storageKey(), JSON.stringify(keys));
  else window.localStorage.removeItem(storageKey());
  window.dispatchEvent(new Event(KEYS_CHANGED_EVENT));
}

function storageKey(): string {
  return `${LEGACY_STORAGE_KEY}:${keyOwner || "anonymous"}`;
}

/** Keys saved before accounts existed go to the first account on this browser. */
function adoptLegacyKeys(): void {
  const legacy = window.localStorage.getItem(LEGACY_STORAGE_KEY);
  if (legacy && keyOwner && !window.localStorage.getItem(storageKey())) {
    window.localStorage.setItem(storageKey(), legacy);
  }
  if (legacy && keyOwner) window.localStorage.removeItem(LEGACY_STORAGE_KEY);
}
export const KEYS_CHANGED_EVENT = "lullaroo:keys";

export function loadKeys(): UserKeys {
  if (typeof window === "undefined") return EMPTY_KEYS;
  try {
    adoptLegacyKeys();
    const raw = window.localStorage.getItem(storageKey());
    if (!raw) return EMPTY_KEYS;
    return { ...EMPTY_KEYS, ...(JSON.parse(raw) as Partial<UserKeys>) };
  } catch {
    return EMPTY_KEYS;
  }
}

export function saveKeys(keys: UserKeys): void {
  const trimmed = Object.fromEntries(
    Object.entries(keys).map(([name, value]) => [name, String(value ?? "").trim()]),
  ) as unknown as UserKeys;
  window.localStorage.setItem(storageKey(), JSON.stringify(trimmed));
  window.dispatchEvent(new Event(KEYS_CHANGED_EVENT));
}

export function clearKeys(): void {
  window.localStorage.removeItem(storageKey());
  window.dispatchEvent(new Event(KEYS_CHANGED_EVENT));
}

export function hasLlmKey(keys: UserKeys): boolean {
  return Boolean(keys.llmApiKey && keys.llmBaseUrl && keys.llmModel);
}

export function hasVoiceKey(keys: UserKeys, provider?: TTSProviderId): boolean {
  if (provider === "elevenlabs") return Boolean(keys.elevenlabsApiKey);
  if (provider === "google_chirp3") return Boolean(keys.googleTtsApiKey);
  return Boolean(keys.elevenlabsApiKey || keys.googleTtsApiKey);
}

/** Headers carrying the keys; empty on the server and when nothing is saved. */
export function keyHeaders(keys: UserKeys = loadKeys()): Record<string, string> {
  const headers: Record<string, string> = {};
  const add = (name: string, value: string) => {
    if (value) headers[name] = value;
  };
  add("X-LLM-Base-URL", keys.llmBaseUrl);
  add("X-LLM-API-Key", keys.llmApiKey);
  add("X-LLM-Model", keys.llmModel);
  add("X-LLM-Reasoning-Effort", keys.llmReasoningEffort);
  add("X-ElevenLabs-API-Key", keys.elevenlabsApiKey);
  add("X-Google-TTS-API-Key", keys.googleTtsApiKey);
  add("X-Fal-Key", keys.falKey);
  return headers;
}

export type KeySource = "yours" | "shared" | null;

/** Where the key for each part comes from, given the studio's key mode. */
export function keySources(
  features: FeatureFlags | undefined,
  keys: UserKeys,
): { mode: string; llm: KeySource; tts: KeySource; voice: (id: TTSProviderId) => KeySource } {
  const mode = features?.key_mode ?? (features?.user_keys ? "user" : "server");
  const server = mode === "fallback" ? features?.server_keys : undefined;
  const ownVoice = hasVoiceKey(keys);
  return {
    mode,
    llm: hasLlmKey(keys) ? "yours" : server?.llm ? "shared" : null,
    tts: ownVoice ? "yours" : server?.elevenlabs || server?.google_chirp3 ? "shared" : null,
    // Your narration keys replace the shared ones as a set (no mixing engines).
    voice: (id) =>
      hasVoiceKey(keys, id) ? "yours" : !ownVoice && server?.[id] ? "shared" : null,
  };
}

/**
 * When directors bring keys (user or fallback mode), a narration engine is
 * available if this browser holds its key or, in fallback mode, the studio
 * shares one.
 */
export function withUserKeys(config: StudioConfig, keys: UserKeys = loadKeys()): StudioConfig {
  const sources = keySources(config.features, keys);
  if (sources.mode === "server" || !config.tts) return config;
  const providers = config.tts.providers.map((provider) => ({
    ...provider,
    available: sources.voice(provider.id) !== null,
  }));
  const preferred = providers.find((item) => item.id === config.tts.default_provider);
  const fallback = providers.find((item) => item.available);
  const defaultProvider =
    preferred?.available || !fallback ? config.tts.default_provider : fallback.id;
  return {
    ...config,
    tts: { ...config.tts, providers, default_provider: defaultProvider },
  };
}
