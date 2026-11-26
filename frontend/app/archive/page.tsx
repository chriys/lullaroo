import type { Metadata } from "next";

import { ArchiveView } from "@/components/archive/ArchiveView";
import { api } from "@/lib/api";
import type { EpisodeCard } from "@/lib/types";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Archive",
  description: "Every episode the room has made — in production, awaiting review, or in canon.",
};

export default async function ArchivePage() {
  let initial: EpisodeCard[] = [];
  let offline = false;
  try {
    const result = await api.listEpisodes(100);
    initial = result.episodes;
  } catch {
    offline = true;
  }
  return <ArchiveView initial={initial} offline={offline} />;
}
