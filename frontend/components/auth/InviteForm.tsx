"use client";

import { UserPlus } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { api, errorMessage } from "@/lib/api";

export function InviteForm({
  token,
  kind,
  email: fixedEmail,
}: {
  token: string;
  kind: "invite" | "reset";
  email: string;
}) {
  const [email, setEmail] = useState(fixedEmail);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password !== repeat) {
      setError("The two passwords do not match.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.acceptInvite(token, {
        password,
        email: fixedEmail ? undefined : email.trim(),
        name: kind === "invite" ? name.trim() : undefined,
      });
      window.location.assign("/");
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
          className="field disabled:opacity-60"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          disabled={Boolean(fixedEmail)}
          autoComplete="username"
          required
        />
      </div>
      {kind === "invite" ? (
        <div>
          <label className="label" htmlFor="name">
            Your name
          </label>
          <input
            id="name"
            className="field"
            value={name}
            onChange={(event) => setName(event.target.value)}
            maxLength={80}
            autoComplete="name"
          />
        </div>
      ) : null}
      <div>
        <label className="label" htmlFor="password">
          {kind === "reset" ? "New password" : "Password"}
        </label>
        <input
          id="password"
          type="password"
          className="field"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          autoComplete="new-password"
          minLength={10}
          required
        />
        <p className="mt-1.5 text-[0.66rem] text-faint">At least 10 characters.</p>
      </div>
      <div>
        <label className="label" htmlFor="repeat">
          Repeat password
        </label>
        <input
          id="repeat"
          type="password"
          className="field"
          value={repeat}
          onChange={(event) => setRepeat(event.target.value)}
          autoComplete="new-password"
          required
        />
      </div>
      {error ? <p className="text-[0.76rem] text-rose">{error}</p> : null}
      <Button
        type="submit"
        variant="primary"
        className="w-full"
        loading={busy}
        icon={<UserPlus className="size-4" />}
      >
        {kind === "reset" ? "Set new password" : "Create my account"}
      </Button>
    </form>
  );
}
