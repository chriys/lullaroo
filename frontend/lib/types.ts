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
  | "regenerate_sound"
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

export type TTSProviderId = "elevenlabs" | "google_chirp3";

export interface TTSVoice {
  id: string;
  name: string;
  descriptor: string;
  label: string;
  archetypes: string[];
  best_for: string;
  locale: string;
}

export interface TTSProviderConfig {
  id: TTSProviderId;
  label: string;
  short_label: string;
  description: string;
  env_var: string;
  docs_url: string;
  model: string;
  available: boolean;
  default_voice: string;
  voices: TTSVoice[];
}

export type NarrationStyleId = "documentary" | "theatrical" | "intimate";

export interface NarrationStyle {
  id: NarrationStyleId;
  label: string;
  description: string;
}

export interface TTSConfig {
  default_provider: TTSProviderId;
  providers: TTSProviderConfig[];
  default_narration_style?: NarrationStyleId;
  narration_styles?: NarrationStyle[];
}

export interface EpisodeBrief {
  formula: string;
  goal: string;
  target_length_minutes: number;
  tone: string;
  open_threads: string[];
  title_hint?: string | null;
  tts_provider?: TTSProviderId | null;
  voice_cast?: Record<string, string>;
  single_narrator?: boolean;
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
  voice_label?: string;
  lines: number;
}

export interface TTSInfo {
  title: string;
  segment_count: number;
  cast: CastMember[];
  voices: string[];
  provider?: TTSProviderId;
  provider_label?: string;
  provider_env?: string;
  provider_available?: boolean;
  model?: string;
  single_narrator?: boolean;
  narration_style?: NarrationStyleId;
  narration_style_label?: string;
  note?: string;
  timeline?: TimelineLine[];
}

/** One spoken line, placed on the rendered track (seconds). */
export interface TimelineLine {
  speaker: string;
  text: string;
  start: number;
  end: number;
}

export type SFXKind = "one_shot" | "ambience";

export interface SFXCueInfo {
  id: string;
  prompt: string;
  kind: SFXKind;
  start: number;
  duration: number;
  url: string;
}

export interface SFXInfo {
  available: boolean;
  model: string;
  count: number;
  take: number;
  cues: SFXCueInfo[];
  notes: string[];
  attribution: string;
  license: string;
  plan_url: string;
  manifest_url: string;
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
  series_id: string;
  series_slug: string | null;
  series_title: string;
  episode_number: number | null;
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
  narration_url: string | null;
  audio_duration: number | null;
  narration_available: boolean | null;
  sfx: SFXInfo | null;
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
  series_id: string;
  series_slug: string | null;
  series_title: string;
  episode_number: number | null;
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
  /** Other languages this episode can be heard or read in. */
  also_in?: SeriesLanguage[];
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
  tts_provider?: TTSProviderId;
  sfx_model?: string;
  sfx_sidecar?: string;
  image_model: string;
  video: string;
}

export interface FeatureFlags {
  llm: boolean;
  tts: boolean;
  tts_provider?: TTSProviderId;
  sfx?: boolean;
  sfx_model?: string;
  images: boolean;
  demo: boolean;
  model: string;
  provider: string;
  /** Every director must bring their own keys (no shared fallback). */
  user_keys?: boolean;
  /** user: own keys only · fallback: own keys, else the server's · server: server's only. */
  key_mode?: "user" | "fallback" | "server";
  /** Shared server keys a director may fall back on (fallback mode only). */
  server_keys?: ServerKeys;
}

export interface ServerKeys {
  llm: boolean;
  elevenlabs: boolean;
  google_chirp3: boolean;
  images: boolean;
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
  tts: TTSConfig;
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
  language?: SeriesLanguage;
  narrator_voices?: Partial<Record<TTSProviderId, string>>;
  source_story?: string;
  also_languages?: SeriesLanguage[];
  translated_from?: string;
  logline: string;
  premise: string;
  genre: string;
  tone: string;
  rating: string;
  engine_id: string;
  audience: string;
  platform: string;
  format: string;
  season_question: string;
  episode_loop: string;
  tropes: string[];
  visual_signature: string;
  voice_signature: string;
  content_notes: string;
  target_length_minutes: number;
  season_length: number;
  release_cadence: string;
  heat: number;
  tension: number;
  humor: number;
  world_rules: string[];
  season_arc: string[];
  motifs: string[];
  continuity_ledger: string[];
  updated_at: string;
}

export interface SeriesCard {
  id: string;
  slug: string;
  language?: SeriesLanguage;
  /** Narration provider id → the voice chosen for this series. */
  narrator_voices?: Partial<Record<TTSProviderId, string>>;
  also_languages?: SeriesLanguage[];
  /** Id of the series this one was translated from, if any. */
  translated_from?: string;
  status: "developing" | "active" | "archived";
  title: string;
  logline: string;
  premise: string;
  genre: string;
  tone: string;
  rating: string;
  engine_id: string;
  engine_name: string;
  audience: string;
  platform: string;
  format: string;
  season_question: string;
  episode_loop: string;
  cliffhanger_style: string;
  tropes: string[];
  visual_signature: string;
  voice_signature: string;
  content_notes: string;
  target_length_minutes: number;
  season_length: number;
  release_cadence: string;
  heat: number;
  tension: number;
  humor: number;
  season_arc: string[];
  world_rules: string[];
  motifs: string[];
  continuity_ledger: string[];
  episode_count: number;
  completed_count: number;
  active_count: number;
  cast_count: number;
  cover_url: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface SeriesDetail {
  series: SeriesCard;
  bible: SeriesBible;
  characters: CharacterBible;
}

export interface GenreEngine {
  id: string;
  name: string;
  promise: string;
  genre: string;
  tagline: string;
  audience: string;
  why_now: string;
  tone: string;
  heat: number;
  tension: number;
  humor: number;
  supernatural: number;
  violence: number;
  target_length_minutes: number;
  season_length: number;
  tropes: string[];
  lead_energy: string;
  season_question: string;
  episode_loop: string;
  cliffhanger_style: string;
  visual_signature: string;
  voice_signature: string;
  content_notes: string;
  pitfalls: string[];
}

export interface ConceptLead {
  name: string;
  role: string;
  age: string;
  archetype: string;
  want: string;
  secret: string;
  chemistry: string;
}

export interface ConceptScores {
  hook: number;
  trope_clarity: number;
  emotional_pull: number;
  serial_engine: number;
  audience_fit: number;
  freshness: number;
  overall: number;
}

export interface SeriesConcept {
  engine_id: string;
  language?: SeriesLanguage;
  title: string;
  logline: string;
  promise: string;
  premise: string;
  genre: string;
  tone: string;
  audience: string;
  platform: string;
  format: string;
  rating: string;
  heat: number;
  tension: number;
  humor: number;
  target_length_minutes: number;
  season_length: number;
  season_question: string;
  episode_loop: string;
  cliffhanger_style: string;
  tropes: string[];
  season_arc: string[];
  world_rules: string[];
  motifs: string[];
  leads: ConceptLead[];
  visual_signature: string;
  voice_signature: string;
  why_now: string;
  content_notes: string;
  /** Missing when the story is the director's own: there is nothing to score. */
  scores?: ConceptScores | null;
  source_story?: string;
}

export interface ConceptIdeasInput {
  engine_ids: string[];
  audience: string;
  platform: string;
  target_length_minutes: number;
  season_length: number;
  heat: number;
  tension: number;
  humor: number;
  notes: string;
  language?: SeriesLanguage;
}

export interface OwnStoryInput {
  story: string;
  title: string;
  audience: string;
  platform: string;
  target_length_minutes: number;
  season_length: number;
  notes: string;
  language: SeriesLanguage;
}

export type SeriesLanguage = "en" | "fr";

export type StorytellingId = "immersive" | "cinema";

/** The same script of an episode, in another language. */
export interface EpisodeVersion {
  language: SeriesLanguage;
  label: string;
  status: "queued" | "translating" | "voicing" | "mixing" | "ready" | "failed";
  error: string;
  title: string;
  logline: string;
  duration: number | null;
  note: string;
  sfx_count: number;
  timeline: TimelineLine[];
  audio_url: string | null;
  script_url: string | null;
  outdated: boolean;
}

export interface EpisodeVersions {
  original: SeriesLanguage;
  versions: EpisodeVersion[];
}

export const SERIES_LANGUAGES: { id: SeriesLanguage; label: string }[] = [
  { id: "en", label: "English" },
  { id: "fr", label: "Français" },
];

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
  history?: string[];
}

export interface CharacterBible {
  characters: Character[];
  dynamics: string[];
  updated_at: string;
}

export interface CharacterChange {
  character_id: string;
  summary: string;
  arc_state: string;
  relationships: Record<string, string>;
  revealed: string[];
}

export interface PronunciationEntry {
  term: string;
  say_as: string;
  note: string;
  locked: boolean;
  source: "director" | "suggested";
  updated_at: string;
}

export type CharacterSnapshotKind = "episode" | "edit" | "rollback";

export interface CharacterSnapshot {
  id: number;
  series_id: string;
  episode_id: string | null;
  episode_number: number | null;
  kind: CharacterSnapshotKind;
  note: string;
  changes: CharacterChange[];
  data: CharacterBible;
  created_at: string;
}

export interface CharacterEvolution {
  series_id: string;
  characters: CharacterBible;
  snapshots: CharacterSnapshot[];
  count: number;
}

export interface CharacterEditInput {
  arc_state?: string;
  desire?: string;
  fear?: string;
  secret?: string;
  relationships?: Record<string, string>;
  note?: string;
}

export interface BiblesResponse {
  series: SeriesBible;
  characters: CharacterBible;
}

export interface CreateEpisodeInput {
  series_id: string;
  formula: string;
  goal: string;
  target_length_minutes: number;
  tone: string;
  open_threads: string[];
  title_hint?: string | null;
  tts_provider?: TTSProviderId | null;
  narrator_voice?: string | null;
  narration_style?: NarrationStyleId;
  announce_speakers?: boolean;
  storytelling?: StorytellingId;
  also_languages?: SeriesLanguage[];
}

export interface ResumeInput {
  action: GateAction;
  content?: string | null;
  notes?: string | null;
}

// ----------------------------------------------------------------- accounts
export type UserRole = "admin" | "member";

export interface User {
  id: string;
  email: string;
  name: string;
  role: UserRole;
  disabled: boolean;
  created_at: string | null;
  last_login_at: string | null;
}

export interface AdminUser extends User {
  series_count: number;
}

export interface AdminSeries {
  id: string;
  slug: string | null;
  title: string;
  status: string | null;
  owner_id: string | null;
}

/** Provider keys as saved to the account (snake_case, as the API stores them). */
export interface SavedKeys {
  llm_preset?: string;
  llm_base_url?: string;
  llm_api_key?: string;
  llm_model?: string;
  llm_reasoning_effort?: string;
  elevenlabs_api_key?: string;
  google_tts_api_key?: string;
  fal_key?: string;
}

export interface Invite {
  id: string;
  kind: "invite" | "reset";
  email: string;
  role: UserRole;
  user_id: string | null;
  created_at: string;
  expires_at: string;
  expired: boolean;
}
