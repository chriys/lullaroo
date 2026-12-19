import type { Metadata } from "next";

import { AccountPanel } from "@/components/settings/AccountPanel";
import { KeysForm } from "@/components/settings/KeysForm";
import { api } from "@/lib/server-api";

export const metadata: Metadata = {
  title: "Settings",
  description: "Your account and your own provider keys.",
};

export default async function SettingsPage() {
  const { user, auth_enabled } = await api.me();
  return (
    <>
      {auth_enabled ? <AccountPanel user={user} /> : null}
      <KeysForm />
    </>
  );
}
