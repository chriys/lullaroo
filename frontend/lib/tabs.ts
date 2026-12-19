export type TabId = "manuscript" | "outline" | "voice" | "picture" | "log";

export const TABS: Array<{ id: TabId; label: string }> = [
  { id: "manuscript", label: "Manuscript" },
  { id: "outline", label: "Outline" },
  { id: "voice", label: "Listen & read" },
  { id: "picture", label: "Picture" },
  { id: "log", label: "Room log" },
];

export const GATE_TAB: Record<string, TabId> = {
  outline: "outline",
  script: "manuscript",
  media: "picture",
  final: "picture",
};
