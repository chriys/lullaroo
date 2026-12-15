import type { Metadata } from "next";

import { KeysForm } from "@/components/settings/KeysForm";

export const metadata: Metadata = {
  title: "Settings",
  description: "Your own provider keys for writing, narration and pictures.",
};

export default function SettingsPage() {
  return <KeysForm />;
}
