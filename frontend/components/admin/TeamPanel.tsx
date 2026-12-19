"use client";

import { ArrowRightLeft, Copy, KeyRound, Link2, ShieldCheck, ShieldOff, Trash2, UserCheck, UserX } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { useToast } from "@/components/ui/Toast";
import { api, errorMessage } from "@/lib/api";
import { cn, relativeTime } from "@/lib/format";
import type { AdminSeries, AdminUser, Invite, UserRole } from "@/lib/types";

/** A link shown once after it is created (the server keeps only its hash). */
interface FreshLink {
  label: string;
  url: string;
}

export function TeamPanel({ currentUserId }: { currentUserId: string }) {
  const { toast } = useToast();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [invites, setInvites] = useState<Invite[]>([]);
  const [series, setSeries] = useState<AdminSeries[]>([]);
  const [targets, setTargets] = useState<Record<string, string>>({});
  const [loadError, setLoadError] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<UserRole>("member");
  const [creating, setCreating] = useState(false);
  const [fresh, setFresh] = useState<FreshLink | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [userList, inviteList, seriesList] = await Promise.all([
        api.listUsers(),
        api.listInvites(),
        api.listAllSeries(),
      ]);
      setUsers(userList.users);
      setInvites(inviteList.invites);
      setSeries(seriesList.series);
      setLoadError(null);
    } catch (error) {
      setLoadError(errorMessage(error));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function showLink(label: string, path: string) {
    setFresh({ label, url: `${window.location.origin}${path}` });
  }

  async function invite(event: FormEvent) {
    event.preventDefault();
    setCreating(true);
    try {
      const result = await api.createInvite({ email: email.trim() || undefined, role });
      showLink(email.trim() ? `Invite for ${email.trim()}` : "Invite link", result.path);
      setEmail("");
      await load();
    } catch (error) {
      toast({ title: "No invite created.", description: errorMessage(error), tone: "error" });
    } finally {
      setCreating(false);
    }
  }

  async function act(id: string, action: () => Promise<unknown>, failure: string) {
    setBusyId(id);
    try {
      await action();
      await load();
    } catch (error) {
      toast({ title: failure, description: errorMessage(error), tone: "error" });
    } finally {
      setBusyId(null);
    }
  }

  async function transfer(item: AdminSeries) {
    const target = users.find((user) => user.id === targets[item.id]);
    if (!target) return;
    const name = target.name || target.email;
    if (!window.confirm(`Give "${item.title}" and all its episodes to ${name}?`)) return;
    await act(
      item.id,
      async () => {
        await api.transferSeries(item.id, target.id);
        setTargets((current) => ({ ...current, [item.id]: "" }));
        toast({ title: `"${item.title}" now belongs to ${name}.`, tone: "success" });
      },
      "Could not transfer the series.",
    );
  }

  function ownerName(ownerId: string | null): string {
    if (!ownerId) return "No owner (admins only)";
    const owner = users.find((user) => user.id === ownerId);
    if (!owner) return "Unknown account";
    return `${owner.name || owner.email}${owner.id === currentUserId ? " (you)" : ""}`;
  }

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      toast({ title: "Link copied.", tone: "success" });
    } catch {
      toast({ title: "Copy it by hand: select the link and copy.", tone: "info" });
    }
  }

  if (loadError) {
    return (
      <div className="mx-auto max-w-2xl pt-10">
        <ErrorPanel message={loadError} onRetry={() => void load()} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header>
        <p className="eyebrow mb-2.5 text-amber/80">Team</p>
        <h1 className="display text-[2.3rem] leading-tight text-cream">Who can use the studio</h1>
        <p className="pretty mt-2 max-w-2xl text-[0.86rem] leading-relaxed text-muted">
          The studio is invite-only. Each member sees only their own series and episodes; admins
          see everything. Links are single-use and expire after a week — send them yourself.
        </p>
      </header>

      <section className="panel p-5 sm:p-6">
        <h2 className="display text-[1.45rem] text-cream">Invite someone</h2>
        <form onSubmit={invite} className="mt-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_150px_auto] sm:items-end">
          <div>
            <label className="label" htmlFor="invite-email">
              Email (optional — locks the invite to it)
            </label>
            <input
              id="invite-email"
              type="email"
              className="field"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="name@example.com"
            />
          </div>
          <div>
            <label className="label" htmlFor="invite-role">
              Role
            </label>
            <select
              id="invite-role"
              className="field"
              value={role}
              onChange={(event) => setRole(event.target.value as UserRole)}
            >
              <option value="member">Member</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          <Button type="submit" variant="primary" loading={creating} icon={<Link2 className="size-4" />}>
            Create link
          </Button>
        </form>

        {fresh ? (
          <div className="mt-4 rounded-xl border border-sage/25 bg-sage/[0.05] p-3.5">
            <p className="text-[0.72rem] text-sage">
              {fresh.label} — copy it now, it will not be shown again.
            </p>
            <div className="mt-2 flex items-center gap-2">
              <code className="min-w-0 flex-1 truncate rounded-lg bg-black/40 px-3 py-2 font-mono text-[0.7rem] text-cream">
                {fresh.url}
              </code>
              <Button size="sm" onClick={() => void copy(fresh.url)} icon={<Copy className="size-3.5" />}>
                Copy
              </Button>
            </div>
          </div>
        ) : null}

        {invites.length ? (
          <div className="mt-5">
            <p className="eyebrow mb-2">Waiting to be used</p>
            <ul className="divide-y divide-white/[0.06]">
              {invites.map((item) => (
                <li key={item.id} className="flex flex-wrap items-center gap-3 py-2.5">
                  <Badge tone={item.expired ? "neutral" : "review"} dot={false}>
                    {item.kind === "reset" ? "Reset" : item.role}
                  </Badge>
                  <span className="min-w-0 flex-1 truncate text-[0.78rem] text-cream">
                    {item.email || (item.kind === "reset" ? "Password reset" : "Anyone with the link")}
                  </span>
                  <span className="font-mono text-[0.55rem] uppercase tracking-[0.12em] text-faint">
                    {item.expired ? "expired" : `expires ${relativeTime(item.expires_at)}`}
                  </span>
                  <Button
                    size="sm"
                    variant="ghost"
                    loading={busyId === item.id}
                    onClick={() =>
                      void act(item.id, () => api.revokeInvite(item.id), "Could not revoke the link.")
                    }
                    icon={<Trash2 className="size-3.5" />}
                  >
                    Revoke
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </section>

      <section className="panel p-5 sm:p-6">
        <h2 className="display text-[1.45rem] text-cream">Accounts</h2>
        <ul className="mt-3 divide-y divide-white/[0.06]">
          {users.map((user) => {
            const self = user.id === currentUserId;
            return (
              <li key={user.id} className="flex flex-wrap items-center gap-3 py-3">
                <div className="min-w-0 flex-1">
                  <p className={cn("truncate text-[0.82rem]", user.disabled ? "text-faint line-through" : "text-cream")}>
                    {user.name || user.email}
                    {self ? <span className="ml-2 text-[0.66rem] text-faint">(you)</span> : null}
                  </p>
                  <p className="truncate font-mono text-[0.58rem] text-faint">
                    {user.email} · {user.series_count} series · last sign-in{" "}
                    {user.last_login_at ? relativeTime(user.last_login_at) : "never"}
                  </p>
                </div>
                <Badge tone={user.role === "admin" ? "gold" : "neutral"} dot={false}>
                  {user.role}
                </Badge>
                {user.disabled ? (
                  <Badge tone="danger" dot={false}>
                    disabled
                  </Badge>
                ) : null}
                <div className="flex flex-wrap gap-1.5">
                  {!self ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busyId === user.id}
                      onClick={() =>
                        void act(
                          user.id,
                          () => api.updateUser(user.id, { role: user.role === "admin" ? "member" : "admin" }),
                          "Could not change the role.",
                        )
                      }
                      icon={
                        user.role === "admin" ? (
                          <ShieldOff className="size-3.5" />
                        ) : (
                          <ShieldCheck className="size-3.5" />
                        )
                      }
                    >
                      {user.role === "admin" ? "Make member" : "Make admin"}
                    </Button>
                  ) : null}
                  {!self ? (
                    <Button
                      size="sm"
                      variant={user.disabled ? "ghost" : "danger"}
                      disabled={busyId === user.id}
                      onClick={() =>
                        void act(
                          user.id,
                          () => api.updateUser(user.id, { disabled: !user.disabled }),
                          "Could not change the account.",
                        )
                      }
                      icon={user.disabled ? <UserCheck className="size-3.5" /> : <UserX className="size-3.5" />}
                    >
                      {user.disabled ? "Enable" : "Disable"}
                    </Button>
                  ) : null}
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={busyId === user.id || user.disabled}
                    onClick={() =>
                      void act(
                        user.id,
                        async () => {
                          const result = await api.resetLink(user.id);
                          showLink(`Password reset for ${user.email}`, result.path);
                        },
                        "Could not create a reset link.",
                      )
                    }
                    icon={<KeyRound className="size-3.5" />}
                  >
                    Reset link
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      </section>

      <section className="panel p-5 sm:p-6">
        <h2 className="display text-[1.45rem] text-cream">Series ownership</h2>
        <p className="pretty mt-1.5 max-w-2xl text-[0.78rem] leading-relaxed text-muted">
          Hand a series to a member: they see it and its episodes from then on, and it leaves
          the previous owner&apos;s list. Admins keep seeing everything.
        </p>
        {series.length ? (
          <ul className="mt-3 divide-y divide-white/[0.06]">
            {series.map((item) => {
              const candidates = users.filter(
                (user) => !user.disabled && user.id !== item.owner_id,
              );
              const target = targets[item.id] ?? "";
              return (
                <li key={item.id} className="flex flex-wrap items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[0.82rem] text-cream">{item.title}</p>
                    <p className="truncate font-mono text-[0.58rem] text-faint">
                      {ownerName(item.owner_id)}
                      {item.status ? ` · ${item.status}` : ""}
                    </p>
                  </div>
                  <label className="sr-only" htmlFor={`transfer-${item.id}`}>
                    New owner for {item.title}
                  </label>
                  <select
                    id={`transfer-${item.id}`}
                    className="field w-auto min-w-[190px] py-1.5 text-[0.74rem]"
                    value={target}
                    disabled={!candidates.length || busyId === item.id}
                    onChange={(event) =>
                      setTargets((current) => ({ ...current, [item.id]: event.target.value }))
                    }
                  >
                    <option value="">{candidates.length ? "Transfer to…" : "No one else yet"}</option>
                    {candidates.map((user) => (
                      <option key={user.id} value={user.id}>
                        {user.name ? `${user.name} · ${user.email}` : user.email}
                      </option>
                    ))}
                  </select>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={!target}
                    loading={busyId === item.id}
                    onClick={() => void transfer(item)}
                    icon={<ArrowRightLeft className="size-3.5" />}
                  >
                    Transfer
                  </Button>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="mt-3 text-[0.76rem] text-faint">No series yet.</p>
        )}
      </section>
    </div>
  );
}
