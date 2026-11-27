import type { Metadata } from "next";

import { SeriesWizard } from "@/components/series/SeriesWizard";

export const metadata: Metadata = {
  title: "New series",
  description: "Choose a genre engine, shape the season and greenlight a new audio drama world.",
};

export default function NewSeriesPage() {
  return <SeriesWizard />;
}
