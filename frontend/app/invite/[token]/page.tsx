import type { Metadata } from "next";
import Link from "next/link";

import { AuthCard } from "@/components/auth/AuthCard";
import { InviteForm } from "@/components/auth/InviteForm";
import { api } from "@/lib/server-api";

export const metadata: Metadata = { title: "Join the studio" };

export default async function InvitePage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const invite = await api.viewInvite(token).catch(() => null);

  if (!invite) {
    return (
      <AuthCard
        eyebrow="Invite"
        title="This link no longer works."
        description="It has expired or was already used. Ask the studio's admin for a new one."
      >
        <Link href="/login" className="text-[0.8rem] text-amber hover:underline">
          Go to sign in
        </Link>
      </AuthCard>
    );
  }

  const reset = invite.kind === "reset";
  return (
    <AuthCard
      eyebrow={reset ? "Password reset" : "You're invited"}
      title={
        reset ? (
          <>
            Choose a new <em className="italic text-amber-bright">password.</em>
          </>
        ) : (
          <>
            Join the <em className="italic text-amber-bright">studio.</em>
          </>
        )
      }
      description={
        reset
          ? "Setting a new password signs you out on every other device."
          : `You'll join as ${invite.role === "admin" ? "an admin" : "a member"}. Your series and episodes are private to you.`
      }
    >
      <InviteForm token={token} kind={invite.kind} email={invite.email} />
    </AuthCard>
  );
}
