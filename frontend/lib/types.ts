// Contracts mirrored from the FastAPI studio. Keep these in sync with
// `api/summary.py` and `api/presets.py`.

export type EpisodeStatus =
  | "queued"
  | "running"
  | "awaiting_review"
  | "interrupted"
  | "completed"
  | "rejected"
  | "failed"
  | "cancelled";

export type GateAction =
  | "approve"
  | "edit"
  | "regenerate"
  | "regenerate_visuals"
  | "regenerate_audio"
  | "revise"
  | "reject";

export type GateKind = "outline" | "script" | "media" | "final";

export interface GatePayload {
  gate: GateKind;
  eyebrow: string;
  title: string;
  headline: string;
  note: string;
  score?: number;
  actions: GateAction[];
}

export interface EpisodeBrief {
  formula: string;
  goal: string;
  target_length_minutes: number;
  tone: string;
  open_threads: string[];
  title_hint?: string | null;
}

export interface OutlineBeat {
  index: number;
  title: string;
  summary: string;
  purpose?: string;
  approx_minutes?: number;
}

export interface Outline {
  title: string;
  logline: string;
  hook: string;
  cold_open: string;
  beats: OutlineBeat[];
  cliffhanger: string;
  threads_planted: string[];
  threads_resolved: string[];
  estimated_runtime_minutes: number;
}

export interface OutlineScoreEntry {
  candidate_index: number;
  title: string;
  hook: number;
  tension: number;
  continuity: number;
  formula_fit: number;
  cliffhanger: number;
  pacing: number;
  overall: number;
  verdict: string;
}

export interface ContinuityIssue {
  severity: "low" | "medium" | "high";
  where: string;
  issue: string;
  fix: string;
}

export interface ContinuityReport {
  passed: boolean;
  issues: ContinuityIssue[];
  summary: string;
}

export interface CriticReport {
  pacing: number;
  tension: number;
  dialogue: number;
  emotional_payoff: number;
  continuity: number;
  cliffhanger: number;
  overall: number;
  passed: boolean;
  strengths: string[];
  improvements: string[];
  feedback: string;
}

export interface CastMember {
  speaker: string;
  voice: string;
  lines: number;
}

export interface TTSInfo {
  title: string;
  segment_count: number;
  cast: CastMember[];
  voices: string[];
}

export interface EpisodeImage {
  id: number;
  title: string;
  motion: string;
  prompt: string;
  url: string;
}

export interface LogEntry {
  ts: string;
  node: string;
  level: string;
  message: string;
  data?: Record<string, unknown>;
}

export interface ApprovalRecord {
  gate: string;
  action: string;
  notes?: string;
  at: string;
}

export interface UsageRecord {
  calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  latency_s: number;
  by_node: Record<string, number>;
}

export interface PackageInfo {
  zip_url?: string | null;
  manifest_url?: string | null;
  size_bytes?: number;
  files?: Array<{ name?: string; path?: string; kind?: string; [key: string]: unknown }>;
}

export interface EpisodeSummary {
  id: string;
  title: string;
  series_title: string;
  status: EpisodeStatus;
  stage: string;
  gate: GateKind | null;
  review: GatePayload | null;
  brief: Partial<EpisodeBrief>;
  genre: string;
  tone: string;
  logline: string;
  cliffhanger: string;
  score: number | null;
  duration_seconds: number | null;
  word_count: number | null;
  outline: Outline | null;
  outline_markdown: string;
  outline_scores: OutlineScoreEntry[];
  outline_iteration: number | null;
  outline_edited: boolean;
  script: string;
  raw_script: string;
  continuity: ContinuityReport | null;
  qc: CriticReport | null;
  tts: TTSInfo | null;
  images: EpisodeImage[];
  audio_url: string | null;
  audio_duration: number | null;
  narration_available: boolean | null;
  video_url: string | null;
  cover_url: string | null;
  package: PackageInfo | null;
  logs: LogEntry[];
  approvals: ApprovalRecord[];
  media_notes: string[];
  error: string;
  usage: Partial<UsageRecord>;
  created_at: string | null;
  updated_at: string | null;
  can_resume: boolean;
  can_cancel: boolean;
  is_terminal: boolean;
  fingerprint: string;
}

export interface EpisodeCard {
  id: string;
  title: string;
  status: EpisodeStatus;
  stage: string;
  gate: GateKind | null;
  logline: string;
  genre: string;
  tone: string;
  score: number | null;
  duration_seconds: number | null;
  word_count: number | null;
  created_at: string | null;
  updated_at: string | null;
  cover_url: string | null;
  audio_url: string | null;
  video_url: string | null;
  brief: Partial<EpisodeBrief>;
}

export interface Formula {
  id: string;
  name: string;
  genre: string;
  tagline: string;
  tone: string;
  tension: number;
  heat: number;
  default_goal: string;
  threads: string[];
}

export interface EngineConfig {
  provider: string;
  model: string;
  tts_model: string;
  image_model: string;
  video: string;
}

export interface FeatureFlags {
  llm: boolean;
  tts: boolean;
  images: boolean;
  demo: boolean;
  model: string;
  provider: string;
}

export interface StudioConfig {
  app: string;
  version: string;
  features: FeatureFlags;
  engine: EngineConfig;
  pipeline: {
    outline_candidates: number;
    outline_threshold: number;
    max_outline_iterations: number;
    script_threshold: number;
    max_script_iterations: number;
    max_scenes: number;
    max_concurrent_runs: number;
  };
  formulas: Formula[];
  tones: string[];
  lengths: number[];
  voices: string[];
  api_url: string;
}

export interface HealthReport {
  status: string;
  app: string;
  version: string;
  time: string;
  features: FeatureFlags;
  episodes: number;
  by_status: Record<string, number>;
}

export interface SeriesBible {
  title: string;
  logline: string;
  premise: string;
  genre: string;
  tone: string;
  rating: string;
  world_rules: string[];
  season_arc: string[];
  motifs: string[];
  continuity_ledger: string[];
  updated_at: string;
}

export interface Character {
  id: string;
  name: string;
  role: string;
  age: string;
  archetype: string;
  voice: string;
  speech_patterns: string;
  desire: string;
  fear: string;
  secret: string;
  relationships: Record<string, string>;
  arc_state: string;
  visual_prompt: string;
}

export interface CharacterBible {
  characters: Character[];
  dynamics: string[];
  updated_at: string;
}

export interface BiblesResponse {
  series: SeriesBible;
  characters: CharacterBible;
}

export interface CreateEpisodeInput {
  formula: string;
  goal: string;
  target_length_minutes: number;
  tone: string;
  open_threads: string[];
  title_hint?: string | null;
}

export interface ResumeInput {
  action: GateAction;
  content?: string | null;
  notes?: string | null;
}
