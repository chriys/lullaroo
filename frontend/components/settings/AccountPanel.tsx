"use client";

import { KeyRound } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { useToast } from "@/components/ui/Toast";
import { api, errorMessage } from "@/lib/api";
import type { User } from "@/lib/types";

/** The signed-in account: who you are and a password change. */
export function AccountPanel({ user }: { user: User }) {
  const { toast } = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (next !== repeat) {
      setError("The two new passwords do not match.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.changePassword(current, next);
      setCurrent("");
      setNext("");
      setRepeat("");
      toast({
        title: "Password changed.",
        description: "Your other devices were signed out.",
        tone: "success",
      });
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel mx-auto mb-5 max-w-3xl p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="display text-[1.45rem] leading-tight text-cream">Your account</h2>
        <p className="font-mono text-[0.6rem] text-faint">
          {user.email} · {user.role}
        </p>
      </div>
      <form onSubmit={submit} className="mt-4 grid gap-4 sm:grid-cols-3">
        <div>
          <label className="label" htmlFor="current-password">
            Current password
          </label>
          <input
            id="current-password"
            type="password"
            className="field"
            value={current}
            onChange={(event) => setCurrent(event.target.value)}
            autoComplete="current-password"
            required
          />
        </div>
        <div>
          <label className="label" htmlFor="new-password">
            New password
          </label>
          <input
            id="new-password"
            type="password"
            className="field"
            value={next}
            onChange={(event) => setNext(event.target.value)}
            autoComplete="new-password"
            minLength={10}
            required
          />
        </div>
        <div>
          <label className="label" htmlFor="repeat-password">
            Repeat new password
          </label>
          <input
            id="repeat-password"
            type="password"
            className="field"
            value={repeat}
            onChange={(event) => setRepeat(event.target.value)}
            autoComplete="new-password"
            required
          />
        </div>
        <div className="flex flex-wrap items-center gap-3 sm:col-span-3">
          <Button type="submit" loading={busy} icon={<KeyRound className="size-4" />}>
            Change password
          </Button>
          {error ? <p className="text-[0.74rem] text-rose">{error}</p> : null}
        </div>
      </form>
    </section>
  );
}
