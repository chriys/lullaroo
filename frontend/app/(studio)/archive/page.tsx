import type { Metadata } from "next";

import { ArchiveView } from "@/components/archive/ArchiveView";
import { api } from "@/lib/server-api";
import type { EpisodeCard, SeriesCard } from "@/lib/types";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Archive",
  description: "Every episode the room has made — in production, awaiting review, or in canon.",
};

export default async function ArchivePage() {
  let initial: EpisodeCard[] = [];
  let seriesOptions: SeriesCard[] = [];
  let offline = false;
  try {
    const [episodesResult, seriesResult] = await Promise.all([
      api.listEpisodes(100),
      api.listSeries(),
    ]);
    initial = episodesResult.episodes;
    seriesOptions = seriesResult.series;
  } catch {
    offline = true;
  }
  return (
    <ArchiveView initial={initial} offline={offline} seriesOptions={seriesOptions} />
  );
}
