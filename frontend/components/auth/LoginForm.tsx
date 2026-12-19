"use client";

import { LogIn } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { api, errorMessage } from "@/lib/api";

import { safeNext } from "./AuthCard";

export function LoginForm({ next }: { next?: string }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.login(email.trim(), password);
      // A full load so every server-rendered page sees the new session.
      window.location.assign(safeNext(next));
    } catch (failure) {
      setError(errorMessage(failure));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <div>
        <label className="label" htmlFor="email">
          Email
        </label>
        <input
          id="email"
          type="email"
          className="field"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          autoComplete="username"
          required
          autoFocus
        />
      </div>
      <div>
        <label className="label" htmlFor="password">
          Password
        </label>
        <input
          id="password"
          type="password"
          className="field"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          autoComplete="current-password"
          required
        />
      </div>
      {error ? <p className="text-[0.76rem] text-rose">{error}</p> : null}
      <Button
        type="submit"
        variant="primary"
        className="w-full"
        loading={busy}
        icon={<LogIn className="size-4" />}
      >
        Sign in
      </Button>
      <p className="text-center text-[0.7rem] leading-relaxed text-faint">
        No account? This studio is invite-only: ask its admin for an invite link.
        Forgot your password? The admin can send you a reset link.
      </p>
    </form>
  );
}
