import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { TeamPanel } from "@/components/admin/TeamPanel";
import { api } from "@/lib/server-api";

export const metadata: Metadata = {
  title: "Team",
  description: "Accounts, invites and password resets.",
};

export default async function AdminPage() {
  const { user, auth_enabled } = await api.me();
  if (user.role !== "admin" || !auth_enabled) notFound();
  return <TeamPanel currentUserId={user.id} />;
}
