import type { Metadata } from "next";

import { BriefComposer } from "@/components/new/BriefComposer";
import { api } from "@/lib/server-api";
import type { SeriesCard } from "@/lib/types";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "New episode",
  description: "Brief the room and start a new audio drama episode.",
};

type PageSearchParams = Promise<{ series?: string }>;

export default async function NewEpisodePage({
  searchParams,
}: {
  searchParams: PageSearchParams;
}) {
  const { series: requestedSeries } = await searchParams;
  let series: SeriesCard[] = [];
  try {
    series = (await api.listSeries()).series;
  } catch {
    series = [];
  }
  const selected =
    series.find((item) => item.id === requestedSeries || item.slug === requestedSeries) ??
    series[0];

  return <BriefComposer seriesOptions={series} initialSeriesId={selected?.id} />;
}
