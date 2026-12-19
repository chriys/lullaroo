import { redirect } from "next/navigation";

import { AppShell } from "@/components/shell/AppShell";
import { ApiError } from "@/lib/api";
import { api } from "@/lib/server-api";
import type { EngineConfig, User } from "@/lib/types";

export const dynamic = "force-dynamic";

/** Every studio page needs a signed-in user; others go to /login. */
export default async function StudioLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  let user: User | null = null;
  let authEnabled = true;
  try {
    const session = await api.me();
    user = session.user;
    authEnabled = session.auth_enabled;
  } catch (error) {
    if (error instanceof ApiError && error.status === 0) return <EngineOffline />;
    if (!(error instanceof ApiError) || error.status !== 401) throw error;
  }
  if (!user) redirect("/login");

  let engine: EngineConfig | null = null;
  try {
    engine = (await api.config()).engine;
  } catch {
    engine = null;
  }
  return (
    <AppShell engine={engine} user={user} authEnabled={authEnabled}>
      {children}
    </AppShell>
  );
}

function EngineOffline() {
  return (
    <div className="mx-auto flex min-h-screen max-w-lg flex-col items-center justify-center px-6 text-center">
      <p className="eyebrow text-rose/80">Engine offline</p>
      <h1 className="display mt-4 text-[2.6rem] leading-[0.98] text-cream">
        The studio engine is <em className="italic text-amber-bright">unreachable.</em>
      </h1>
      <p className="pretty mt-3 text-[0.84rem] leading-relaxed text-muted">
        The API did not answer, so nobody can be signed in. Start it (or check its logs) and
        reload this page.
      </p>
    </div>
  );
}
