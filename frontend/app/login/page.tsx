import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AuthCard, safeNext } from "@/components/auth/AuthCard";
import { LoginForm } from "@/components/auth/LoginForm";
import { api } from "@/lib/server-api";

export const metadata: Metadata = { title: "Sign in" };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  const { next } = await searchParams;
  const signedIn = await api
    .me()
    .then(() => true)
    .catch(() => false);
  if (signedIn) redirect(safeNext(next));

  return (
    <AuthCard
      eyebrow="Lullaroo studio"
      title={
        <>
          Welcome <em className="italic text-amber-bright">back.</em>
        </>
      }
      description="Sign in to brief the room and hold the gates."
    >
      <LoginForm next={next} />
    </AuthCard>
  );
}
