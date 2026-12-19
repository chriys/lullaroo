import type { Metadata } from "next";

import { BiblesView } from "@/components/bibles/BiblesView";
import { api } from "@/lib/server-api";

export const dynamic = "force-dynamic";

type PageParams = Promise<{ id: string }>;

export async function generateMetadata({
  params,
}: {
  params: PageParams;
}): Promise<Metadata> {
  try {
    const { id } = await params;
    const detail = await api.series(id);
    return {
      title: `${detail.series.title} · Bibles`,
      description: detail.series.logline || "Series canon and cast.",
    };
  } catch {
    return { title: "Bibles" };
  }
}

export default async function SeriesBiblesPage({ params }: { params: PageParams }) {
  const { id } = await params;
  return <BiblesView seriesId={id} />;
}
