import type { Metadata } from "next";

import { BiblesView } from "@/components/bibles/BiblesView";

export const metadata: Metadata = {
  title: "Bibles",
  description: "The series bible, the character bible and the canon ledger.",
};

export default function BiblesPage() {
  return <BiblesView />;
}
