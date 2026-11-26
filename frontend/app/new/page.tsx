import type { Metadata } from "next";

import { BriefComposer } from "@/components/new/BriefComposer";

export const metadata: Metadata = {
  title: "New episode",
  description: "Brief the room and start a new audio drama episode.",
};

export default function NewEpisodePage() {
  return <BriefComposer />;
}
