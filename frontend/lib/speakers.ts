import type { TimelineLine } from "./types";

const NARRATOR_NAMES = new Set(["NARRATOR", "NARRATION", "NARRATIVE", "VOICE OVER", "V.O.", "ANNOUNCER"]);

/** Distinct colours for characters; the narrator is a quiet neutral. */
const PALETTE = ["#e9b872", "#a3b892", "#d98a78", "#8fb3c9", "#c9a0dc", "#c97a52", "#e3d27a", "#7fc4a8"];
const NARRATOR_COLOUR = "#a89b8a";

export function isNarrator(speaker: string): boolean {
  return NARRATOR_NAMES.has(speaker.toUpperCase());
}

/** A stable colour per speaker, in order of first appearance. */
export function speakerColours(timeline: TimelineLine[]): Map<string, string> {
  const colours = new Map<string, string>();
  let next = 0;
  for (const line of timeline) {
    if (colours.has(line.speaker)) continue;
    if (isNarrator(line.speaker)) {
      colours.set(line.speaker, NARRATOR_COLOUR);
    } else {
      colours.set(line.speaker, PALETTE[next % PALETTE.length]);
      next += 1;
    }
  }
  return colours;
}

export function speakerName(speaker: string): string {
  if (isNarrator(speaker)) return "Narrator";
  return speaker
    .toLowerCase()
    .split(/\s+/)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

/** The line playing at ``time`` (the last one started, while it lasts). */
export function lineAt(timeline: TimelineLine[], time: number): number {
  let low = 0;
  let high = timeline.length - 1;
  let found = -1;
  while (low <= high) {
    const mid = (low + high) >> 1;
    if (timeline[mid].start <= time) {
      found = mid;
      low = mid + 1;
    } else {
      high = mid - 1;
    }
  }
  if (found < 0) return -1;
  return time <= timeline[found].end + 0.05 ? found : -1;
}
