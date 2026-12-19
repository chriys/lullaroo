import { redirect } from "next/navigation";

import { api } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function BiblesRedirectPage() {
  let firstSeriesId: string | null = null;
  try {
    const { series } = await api.listSeries();
    firstSeriesId = series[0]?.id ?? null;
  } catch {
    // fall through to the series shelf
  }
  if (firstSeriesId) redirect(`/series/${firstSeriesId}/bibles`);
  redirect("/series");
}
