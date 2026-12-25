import type {
  BiblesResponse,
  CharacterBible,
  CharacterEditInput,
  CharacterEvolution,
  CharacterSnapshot,
  ConceptIdeasInput,
  CreateEpisodeInput,
  PronunciationEntry,
  EpisodeCard,
  EpisodeSummary,
  EpisodeVersions,
  OwnStoryInput,
  GenreEngine,
  HealthReport,
  ResumeInput,
  SeriesBible,
  SeriesCard,
  SeriesConcept,
  SeriesDetail,
  SeriesLanguage,
  StudioConfig,
  TTSProviderId,
  AdminSeries,
  AdminUser,
  Invite,
  SavedKeys,
  User,
  UserRole,
} from "./types";
import { keyHeaders } from "./keys";

export const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api"
).replace(/\/+$/, "");

export const API_ORIGIN = API_BASE.replace(/\/api$/, "");

/**
 * Server-rendered pages call the API over the private network when
 * API_INTERNAL_URL is set (read at runtime, never sent to the browser).
 */
function requestBase(): string {
  if (typeof window === "undefined" && process.env.API_INTERNAL_URL) {
    return process.env.API_INTERNAL_URL.replace(/\/+$/, "");
  }
  return API_BASE;
}

/**
 * Extra headers for server-side requests: server pages register a provider
 * (lib/server-api.ts) that forwards the visitor's session cookie.
 */
type HeaderProvider = () => Promise<Record<string, string>>;
let serverHeaders: HeaderProvider | null = null;

export function setServerHeaders(provider: HeaderProvider): void {
  serverHeaders = provider;
}

async function contextHeaders(): Promise<Record<string, string>> {
  if (typeof window === "undefined") return serverHeaders ? await serverHeaders() : {};
  return keyHeaders();
}

/** A 401 from the sign-in guard (not a missing-key 401): send the browser to /login. */
function handleSignedOut(response: Response): void {
  if (
    typeof window !== "undefined" &&
    response.status === 401 &&
    response.headers.get("WWW-Authenticate") === "Session" &&
    !window.location.pathname.startsWith("/login") &&
    !window.location.pathname.startsWith("/invite")
  ) {
    const next = encodeURIComponent(window.location.pathname + window.location.search);
    window.location.assign(`/login?next=${next}`);
  }
}

/** Turn an API-relative artifact path into an absolute URL the browser can load. */
export function mediaUrl(path?: string | null): string | undefined {
  if (!path) return undefined;
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_ORIGIN}${path.startsWith("/") ? "" : "/"}${path}`;
}

export function downloadUrl(path?: string | null): string | undefined {
  const url = mediaUrl(path);
  if (!url) return undefined;
  return `${url}${url.includes("?") ? "&" : "?"}download=true`;
}

/** Absolute link to a named artifact for an episode. */
export function episodeArtifact(
  episodeId: string,
  artifact: string,
  download = false,
): string {
  return `${API_BASE}/episodes/${episodeId}/artifacts/${artifact}${
    download ? "?download=true" : ""
  }`;
}

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${requestBase()}${path}`, {
      ...init,
      cache: "no-store",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(await contextHeaders()),
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(
      0,
      "The studio engine is unreachable. Start the FastAPI server on port 8000.",
    );
  }
  if (!response.ok) {
    handleSignedOut(response);
    let detail = `Request failed (${response.status})`;
    try {
      const payload = await response.json();
      if (typeof payload?.detail === "string") detail = payload.detail;
      else if (Array.isArray(payload?.detail)) detail = payload.detail[0]?.msg ?? detail;
    } catch {
      // keep the generic message
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  // ------------------------------------------------------------- accounts
  me: () => request<{ user: User; auth_enabled: boolean }>("/auth/me"),
  login: (email: string, password: string) =>
    request<{ user: User }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  logout: () => request<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  changePassword: (currentPassword: string, newPassword: string) =>
    request<{ ok: boolean }>("/auth/password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),
  viewInvite: (token: string) =>
    request<{ kind: "invite" | "reset"; email: string; role: UserRole }>(
      `/auth/invites/${encodeURIComponent(token)}`,
    ),
  acceptInvite: (token: string, body: { password: string; email?: string; name?: string }) =>
    request<{ user: User }>(`/auth/invites/${encodeURIComponent(token)}/accept`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  savedKeys: () => request<{ keys: SavedKeys; saved: boolean }>("/auth/keys"),
  saveAccountKeys: (keys: SavedKeys) =>
    request<{ ok: boolean }>("/auth/keys", { method: "PUT", body: JSON.stringify(keys) }),
  deleteAccountKeys: () => request<{ ok: boolean }>("/auth/keys", { method: "DELETE" }),
  listUsers: () => request<{ users: AdminUser[] }>("/admin/users"),
  listAllSeries: () => request<{ series: AdminSeries[] }>("/admin/series"),
  transferSeries: (seriesId: string, userId: string) =>
    request<{ ok: boolean; owner: User }>(`/admin/series/${encodeURIComponent(seriesId)}/owner`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId }),
    }),
  updateUser: (id: string, body: { role?: UserRole; disabled?: boolean; name?: string }) =>
    request<{ user: User }>(`/admin/users/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  resetLink: (id: string) =>
    request<{ invite: Invite; path: string }>(`/admin/users/${encodeURIComponent(id)}/reset`, {
      method: "POST",
    }),
  listInvites: () => request<{ invites: Invite[] }>("/admin/invites"),
  createInvite: (body: { email?: string; role: UserRole }) =>
    request<{ invite: Invite; path: string }>("/admin/invites", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  revokeInvite: (id: string) =>
    request<{ ok: boolean }>(`/admin/invites/${encodeURIComponent(id)}`, { method: "DELETE" }),

  // --------------------------------------------------------------- studio
  config: () => request<StudioConfig>("/config"),
  health: () => request<HealthReport>("/health"),

  listEpisodes: (limit = 50, offset = 0, seriesId?: string) =>
    request<{ episodes: EpisodeCard[]; count: number }>(
      `/episodes?limit=${limit}&offset=${offset}${
        seriesId ? `&series_id=${encodeURIComponent(seriesId)}` : ""
      }`,
    ),

  episode: (id: string) => request<EpisodeSummary>(`/episodes/${id}`),

  genres: () => request<{ genres: GenreEngine[]; last_reviewed: string }>("/genres"),

  listSeries: (includeArchived = true) =>
    request<{ series: SeriesCard[]; count: number }>(
      `/series?include_archived=${includeArchived}`,
    ),

  series: (id: string) => request<SeriesDetail>(`/series/${encodeURIComponent(id)}`),

  seriesEpisodes: (id: string, limit = 50, offset = 0) =>
    request<{ episodes: EpisodeCard[]; count: number }>(
      `/series/${encodeURIComponent(id)}/episodes?limit=${limit}&offset=${offset}`,
    ),

  seriesBibles: (id: string) =>
    request<BiblesResponse>(`/series/${encodeURIComponent(id)}/bibles`),

  generateSeriesIdeas: (body: ConceptIdeasInput) =>
    request<{
      concepts: SeriesConcept[];
      meta: { engine_ids: string[]; last_reviewed: string; disclaimer: string };
    }>("/series/ideas", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  /** Prepare a story the director wrote; nothing in it is changed. */
  shapeOwnStory: (body: OwnStoryInput) =>
    request<{ concept: SeriesConcept }>("/series/own-story", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  createSeries: (
    concept: SeriesConcept,
    voice?: { tts_provider: TTSProviderId; narrator_voice: string } | null,
  ) =>
    request<{ series: SeriesCard }>("/series", {
      method: "POST",
      body: JSON.stringify({ concept, ...(voice ?? {}) }),
    }),

  updateSeries: (
    id: string,
    body: Partial<
      Pick<
        SeriesCard,
        "status" | "title" | "logline" | "audience" | "platform" | "release_cadence" | "language"
      >
    > & { tts_provider?: TTSProviderId; narrator_voice?: string },
  ) =>
    request<{ series: SeriesCard }>(`/series/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  createEpisode: (body: CreateEpisodeInput) =>
    request<{ id: string; status: string; stream: string }>("/episodes", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  episodeVersions: (id: string) => request<EpisodeVersions>(`/episodes/${id}/versions`),

  /** Translate and voice this episode's script in another language. */
  createEpisodeVersion: (id: string, language: SeriesLanguage) =>
    request<{ ok: boolean }>(`/episodes/${id}/versions`, {
      method: "POST",
      body: JSON.stringify({ language }),
    }),

  resume: (id: string, body: ResumeInput) =>
    request<{ ok: boolean; action: string }>(`/episodes/${id}/resume`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  continueRun: (id: string) =>
    request<{ ok: boolean }>(`/episodes/${id}/continue`, { method: "POST" }),

  cancel: (id: string) =>
    request<{ ok: boolean; status: string }>(`/episodes/${id}/cancel`, {
      method: "POST",
    }),

  bibles: (seriesId?: string) =>
    request<BiblesResponse>(
      `/bibles${seriesId ? `?series_id=${encodeURIComponent(seriesId)}` : ""}`,
    ),

  saveSeriesBible: (seriesId: string, body: SeriesBible) =>
    request<SeriesBible>(`/series/${encodeURIComponent(seriesId)}/bibles/series`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),

  characterEvolution: (seriesId: string) =>
    request<CharacterEvolution>(
      `/series/${encodeURIComponent(seriesId)}/characters/evolution`,
    ),

  rollbackCharacters: (seriesId: string, snapshotId: number) =>
    request<{ characters: CharacterBible; snapshot: CharacterSnapshot }>(
      `/series/${encodeURIComponent(seriesId)}/characters/rollback`,
      { method: "POST", body: JSON.stringify({ snapshot_id: snapshotId }) },
    ),

  editCharacter: (seriesId: string, characterId: string, body: CharacterEditInput) =>
    request<{ characters: CharacterBible; snapshot: CharacterSnapshot }>(
      `/series/${encodeURIComponent(seriesId)}/characters/${encodeURIComponent(characterId)}`,
      { method: "PATCH", body: JSON.stringify(body) },
    ),

  rerunEpisode: (episodeId: string, snapshotId?: number | null) =>
    request<{ id: string; rerun_of: string; snapshot_id: number | null }>(
      `/episodes/${encodeURIComponent(episodeId)}/rerun`,
      { method: "POST", body: JSON.stringify({ snapshot_id: snapshotId ?? null }) },
    ),

  pronunciations: (seriesId: string) =>
    request<{ pronunciations: PronunciationEntry[]; count: number }>(
      `/series/${encodeURIComponent(seriesId)}/pronunciations`,
    ),

  savePronunciation: (seriesId: string, term: string, sayAs: string, note = "") =>
    request<PronunciationEntry>(
      `/series/${encodeURIComponent(seriesId)}/pronunciations/${encodeURIComponent(term)}`,
      { method: "PUT", body: JSON.stringify({ say_as: sayAs, note }) },
    ),

  lockPronunciation: (seriesId: string, term: string, locked: boolean) =>
    request<PronunciationEntry>(
      `/series/${encodeURIComponent(seriesId)}/pronunciations/${encodeURIComponent(term)}/lock`,
      { method: "POST", body: JSON.stringify({ locked }) },
    ),

  acceptPronunciation: (seriesId: string, term: string) =>
    request<PronunciationEntry>(
      `/series/${encodeURIComponent(seriesId)}/pronunciations/${encodeURIComponent(term)}/accept`,
      { method: "POST" },
    ),

  /** Try a set of keys with each provider's cheapest call. */
  checkKeys: (headers: Record<string, string>) =>
    request<{ results: Record<string, { ok: boolean; detail: string }> }>("/keys/check", {
      method: "POST",
      headers,
    }),

  suggestPronunciations: (seriesId: string, episodeId?: string) =>
    request<{ episode_id: string; added: PronunciationEntry[]; count: number }>(
      `/series/${encodeURIComponent(seriesId)}/pronunciations/suggest`,
      { method: "POST", body: JSON.stringify({ episode_id: episodeId ?? null }) },
    ),

  deletePronunciation: (seriesId: string, term: string) =>
    request<{ ok: boolean }>(
      `/series/${encodeURIComponent(seriesId)}/pronunciations/${encodeURIComponent(term)}`,
      { method: "DELETE" },
    ),

  /** Speak a sample; resolves to a playable blob URL and the exact text sent to the voice. */
  previewPronunciation: async (
    seriesId: string,
    body: { term: string; say_as?: string; sample?: string },
  ): Promise<{ url: string; spoken: string }> => {
    const response = await fetchAudio(
      `/series/${encodeURIComponent(seriesId)}/pronunciations/preview`,
      body,
    );
    const spoken = decodeURIComponent(response.headers.get("X-Spoken-Text") ?? "");
    return { url: URL.createObjectURL(await response.blob()), spoken };
  },

  /** Hear a narrator voice. The first play is spoken (a few credits); replays are free. */
  previewVoice: async (body: {
    voice: string;
    tts_provider?: TTSProviderId;
    language?: SeriesLanguage;
    text?: string;
  }): Promise<{ url: string; cached: boolean }> => {
    const response = await fetchAudio("/voices/preview", body);
    const cached = response.headers.get("X-Preview-Cache") === "hit";
    return { url: URL.createObjectURL(await response.blob()), cached };
  },

  /** A new series: this one's bible and characters in another language. */
  translateSeries: (id: string, language: SeriesLanguage) =>
    request<{ series: SeriesCard }>(`/series/${encodeURIComponent(id)}/translate`, {
      method: "POST",
      body: JSON.stringify({ language }),
    }),

  saveCharacterBible: (seriesId: string, body: CharacterBible) =>
    request<CharacterBible>(
      `/series/${encodeURIComponent(seriesId)}/bibles/characters`,
      {
        method: "PUT",
        body: JSON.stringify(body),
      },
    ),
};

/** POST JSON and get audio back, with the same errors as ``request``. */
async function fetchAudio(path: string, body: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      cache: "no-store",
      credentials: "include",
      headers: { "Content-Type": "application/json", ...keyHeaders() },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "The studio engine is unreachable. Start the FastAPI server on port 8000.");
  }
  if (!response.ok) {
    handleSignedOut(response);
    let detail = `Preview failed (${response.status})`;
    try {
      const payload = await response.json();
      if (typeof payload?.detail === "string") detail = payload.detail;
    } catch {
      // keep the generic message
    }
    throw new ApiError(response.status, detail);
  }
  return response;
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}
