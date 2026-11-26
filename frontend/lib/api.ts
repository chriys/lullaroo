import type {
  BiblesResponse,
  CharacterBible,
  CreateEpisodeInput,
  EpisodeCard,
  EpisodeSummary,
  HealthReport,
  ResumeInput,
  SeriesBible,
  StudioConfig,
} from "./types";

export const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000/api"
).replace(/\/+$/, "");

export const API_ORIGIN = API_BASE.replace(/\/api$/, "");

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
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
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
  config: () => request<StudioConfig>("/config"),
  health: () => request<HealthReport>("/health"),

  listEpisodes: (limit = 50, offset = 0) =>
    request<{ episodes: EpisodeCard[]; count: number }>(
      `/episodes?limit=${limit}&offset=${offset}`,
    ),

  episode: (id: string) => request<EpisodeSummary>(`/episodes/${id}`),

  createEpisode: (body: CreateEpisodeInput) =>
    request<{ id: string; status: string; stream: string }>("/episodes", {
      method: "POST",
      body: JSON.stringify(body),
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

  bibles: () => request<BiblesResponse>("/bibles"),

  saveSeriesBible: (body: SeriesBible) =>
    request<SeriesBible>("/bibles/series", {
      method: "PUT",
      body: JSON.stringify(body),
    }),

  saveCharacterBible: (body: CharacterBible) =>
    request<CharacterBible>("/bibles/characters", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
};

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}
