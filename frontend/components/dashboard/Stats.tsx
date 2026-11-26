import { BookMarked, Clock3, Mic2, PenLine } from "lucide-react";

import { formatMinutes, formatNumber } from "@/lib/format";
import type { EpisodeCard } from "@/lib/types";

export function Stats({ episodes }: { episodes: EpisodeCard[] }) {
  const inRoom = episodes.filter((episode) =>
    ["queued", "running", "awaiting_review", "interrupted"].includes(episode.status),
  ).length;
  const completed = episodes.filter((episode) => episode.status === "completed").length;
  const seconds = episodes.reduce(
    (total, episode) => total + (episode.duration_seconds ?? 0),
    0,
  );
  const words = episodes.reduce((total, episode) => total + (episode.word_count ?? 0), 0);

  const tiles = [
    {
      label: "In canon",
      value: completed ? String(completed) : "—",
      note: "episodes shipped to memory",
      icon: BookMarked,
    },
    {
      label: "In the room",
      value: inRoom ? String(inRoom) : "0",
      note: inRoom ? "production lines active" : "the room is quiet",
      icon: Mic2,
    },
    {
      label: "Audio cut",
      value: seconds ? formatMinutes(seconds) : "—",
      note: "narration rendered",
      icon: Clock3,
    },
    {
      label: "Written",
      value: words ? formatNumber(words) : "—",
      note: "spoken words drafted",
      icon: PenLine,
    },
  ];

  return (
    <div className="mt-6 grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.06] sm:grid-cols-4">
      {tiles.map((tile) => {
        const Icon = tile.icon;
        return (
          <div key={tile.label} className="bg-[#0e0c0a]/95 p-5">
            <div className="flex items-center justify-between gap-2">
              <p className="font-mono text-[0.54rem] uppercase tracking-[0.18em] text-faint">
                {tile.label}
              </p>
              <Icon className="size-3.5 text-amber/50" strokeWidth={1.6} />
            </div>
            <p className="display mt-2.5 text-[1.9rem] leading-none text-cream">
              {tile.value}
            </p>
            <p className="mt-1.5 text-[0.62rem] text-faint/80">{tile.note}</p>
          </div>
        );
      })}
    </div>
  );
}
