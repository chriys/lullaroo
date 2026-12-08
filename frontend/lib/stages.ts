import type { EpisodeStatus, GateAction, GateKind } from "./types";

export interface Stage {
  id: string;
  label: string;
  short: string;
}

/** The eight rooms an episode passes through. */
export const STAGES: Stage[] = [
  { id: "brief", label: "The brief", short: "Brief" },
  { id: "outline", label: "Outline", short: "Outline" },
  { id: "cast", label: "Cast & voices", short: "Cast" },
  { id: "script", label: "Script", short: "Script" },
  { id: "voice", label: "Narration & sound", short: "Voice" },
  { id: "picture", label: "Picture", short: "Picture" },
  { id: "package", label: "Package", short: "Package" },
  { id: "final", label: "Final cut", short: "Final" },
];

const STAGE_INDEX: Record<string, number> = {
  "": 0,
  "waiting for the room": 0,
  queued: 0,
  prepare: 0,
  architecture: 0,
  plot: 1,
  outline: 1,
  outline_critic: 1,
  characters: 2,
  cast: 2,
  script: 3,
  writer: 3,
  continuity: 3,
  engagement: 3,
  quality: 3,
  voice: 4,
  audio: 4,
  sound_design: 4,
  mixing: 4,
  animation: 5,
  picture: 5,
  media_review: 5,
  packaging: 6,
  package: 6,
  final_review: 7,
  final: 7,
  complete: STAGES.length,
  completed: STAGES.length,
};

const GATE_INDEX: Record<GateKind, number> = {
  outline: 1,
  script: 3,
  media: 5,
  final: 7,
};

export function stageIndex(stage?: string | null): number {
  if (!stage) return 0;
  const key = stage.trim().toLowerCase();
  if (key in STAGE_INDEX) return STAGE_INDEX[key];
  return 0;
}

export function currentStageIndex(
  stage?: string | null,
  status?: EpisodeStatus,
  gate?: GateKind | null,
): number {
  if (status === "completed") return STAGES.length;
  if (status === "awaiting_review" && gate) return GATE_INDEX[gate] ?? stageIndex(stage);
  return stageIndex(stage);
}

export function stageLabel(stage?: string | null): string {
  const index = stageIndex(stage);
  return STAGES[Math.min(index, STAGES.length - 1)]?.label ?? "In the room";
}

export function stageDescription(stage?: string | null): string {
  const key = (stage ?? "").trim().toLowerCase();
  const descriptions: Record<string, string> = {
    "waiting for the room": "Queued and waiting for the room to open.",
    architecture: "The series architect is tending the world and season arc.",
    plot: "The plotter is proposing episode spines.",
    outline_critic: "Candidates are being read, scored and ranked.",
    characters: "The character keeper is locking the cast for this episode.",
    script: "The writer is drafting the episode.",
    continuity: "Continuity is checking the draft against canon.",
    engagement: "The retention pass is sharpening tension and hooks.",
    quality: "The critic is scoring the polished script.",
    voice: "The voice director is casting ElevenLabs / Chirp 3 HD voices and directing the performance.",
    audio: "Narration is being rendered.",
    sound_design: "Stable Audio 3 is generating sound effects and the final mix is being built.",
    mixing: "Sound effects and ambience are being mixed under the narration.",
    animation: "Frames are being composed and animated.",
    media_review: "Audio and picture are ready for review.",
    packaging: "Deliverables are being assembled into a package.",
    final_review: "The final cut is waiting for your approval.",
    complete: "This episode is closed.",
  };
  return descriptions[key] ?? "The production line is moving.";
}

export function statusLabel(status?: EpisodeStatus | null): string {
  const labels: Record<string, string> = {
    queued: "Queued",
    running: "In production",
    awaiting_review: "Awaiting review",
    interrupted: "Interrupted",
    completed: "In canon",
    rejected: "Rejected",
    failed: "Failed",
    cancelled: "Cancelled",
  };
  return status ? labels[status] ?? status : "Unknown";
}

export type Tone = "live" | "review" | "ok" | "warn" | "danger" | "neutral" | "gold";

export function statusTone(status?: EpisodeStatus | null): Tone {
  switch (status) {
    case "running":
      return "live";
    case "awaiting_review":
      return "review";
    case "completed":
      return "ok";
    case "interrupted":
      return "warn";
    case "failed":
    case "rejected":
      return "danger";
    default:
      return "neutral";
  }
}

export function gateLabel(gate?: GateKind | null): string {
  switch (gate) {
    case "outline":
      return "Outline review";
    case "script":
      return "Script review";
    case "media":
      return "Picture & sound review";
    case "final":
      return "Final approval";
    default:
      return "Review";
  }
}

export function actionLabel(action: GateAction): string {
  switch (action) {
    case "approve":
      return "Approve";
    case "edit":
      return "Edit & approve";
    case "regenerate":
      return "Another pass";
    case "regenerate_visuals":
      return "Cut new visuals";
    case "regenerate_audio":
      return "Rebuild narration";
    case "regenerate_sound":
      return "Regenerate sound";
    case "revise":
      return "Revise the script";
    case "reject":
      return "Reject episode";
  }
}

export function actionHint(action: GateAction): string {
  switch (action) {
    case "approve":
      return "Move this straight through to the next room.";
    case "edit":
      return "Open the draft, make surgical edits, then approve.";
    case "regenerate":
      return "Send it back with notes for another attempt.";
    case "regenerate_visuals":
      return "Keep the sound, cut a new set of frames.";
    case "regenerate_audio":
      return "Keep the picture, re-render the narration.";
    case "regenerate_sound":
      return "Keep the narration, generate a new SFX and ambience pass.";
    case "revise":
      return "Go back to the writer before re-producing.";
    case "reject":
      return "Close the episode without adding it to canon.";
  }
}
