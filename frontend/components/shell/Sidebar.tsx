"use client";

import {
  KeyRound,
  LayoutGrid,
  Layers3,
  LibraryBig,
  LogOut,
  Plus,
  ShieldCheck,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { Wordmark } from "@/components/brand/Mark";
import { cn } from "@/lib/format";
import { api } from "@/lib/api";
import { replaceCachedKeys } from "@/lib/keys";
import type { EngineConfig, User } from "@/lib/types";

import { EngineStatus } from "./EngineStatus";

const NAV = [
  { href: "/", label: "Studio", icon: LayoutGrid, hint: "The room" },
  { href: "/series", label: "Series", icon: Layers3, hint: "Worlds & canon" },
  { href: "/archive", label: "Archive", icon: LibraryBig, hint: "Past episodes" },
  { href: "/settings", label: "Settings", icon: KeyRound, hint: "Your keys" },
];

const ADMIN_NAV = { href: "/admin", label: "Team", icon: ShieldCheck, hint: "Accounts" };

export function Sidebar({
  engine,
  user,
  authEnabled = true,
  onNavigate,
  onClose,
}: {
  engine?: EngineConfig | null;
  user?: User | null;
  authEnabled?: boolean;
  onNavigate?: () => void;
  onClose?: () => void;
}) {
  const pathname = usePathname();
  const nav = user?.role === "admin" && authEnabled ? [...NAV, ADMIN_NAV] : NAV;

  return (
    <aside className="flex h-full flex-col border-r border-white/[0.07] bg-canvas/60 px-4 pb-5 pt-6 backdrop-blur-xl">
      <div className="flex items-center justify-between px-1.5">
        <Link href="/" onClick={onNavigate} aria-label="Lullaroo studio">
          <Wordmark />
        </Link>
        {onClose ? (
          <button
            onClick={onClose}
            className="rounded-lg p-2 text-muted transition hover:bg-white/5 hover:text-cream lg:hidden"
            aria-label="Close menu"
          >
            <X className="size-4" />
          </button>
        ) : null}
      </div>

      <Link
        href="/new"
        onClick={onNavigate}
        className="inner-light mt-7 flex h-11 items-center justify-center gap-2 rounded-xl bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] text-[0.82rem] font-semibold text-ink shadow-[0_18px_40px_-20px_rgba(233,184,114,0.6)] transition hover:brightness-105"
      >
        <Plus className="size-4" strokeWidth={2.5} />
        New episode
      </Link>
      <Link
        href="/series/new"
        onClick={onNavigate}
        className="mt-2 flex h-8 items-center justify-center rounded-lg border border-white/[0.06] font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint transition hover:border-amber/20 hover:text-amber"
      >
        New series
      </Link>

      <nav className="mt-7 flex flex-col gap-1">
        <p className="eyebrow mb-2 px-2.5">Workspace</p>
        {nav.map((item) => {
          const active =
            item.href === "/"
              ? pathname === "/" || pathname.startsWith("/episodes")
              : pathname.startsWith(item.href);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              className={cn(
                "group relative flex items-center gap-3 rounded-xl px-2.5 py-2.5 transition-colors duration-200",
                active
                  ? "bg-white/[0.05] text-cream"
                  : "text-muted hover:bg-white/[0.03] hover:text-cream",
              )}
            >
              {active ? (
                <span className="absolute left-0 top-1/2 h-5 w-[2px] -translate-y-1/2 rounded-full bg-gradient-to-b from-amber-bright to-ember" />
              ) : null}
              <Icon
                className={cn(
                  "size-[17px] transition-colors",
                  active ? "text-amber" : "text-faint group-hover:text-muted",
                )}
                strokeWidth={1.7}
              />
              <span className="text-[0.84rem]">{item.label}</span>
              <span className="ml-auto font-mono text-[0.48rem] uppercase tracking-[0.14em] text-faint/70 opacity-0 transition-opacity group-hover:opacity-100">
                {item.hint}
              </span>
            </Link>
          );
        })}
      </nav>

      <div className="mt-auto space-y-4 pt-8">
        <Link
          href="/new"
          onClick={onNavigate}
          className="block rounded-xl border border-amber/15 bg-[linear-gradient(135deg,rgba(233,184,114,0.08),rgba(201,122,82,0.03))] p-4 transition hover:border-amber/30"
        >
          <p className="display text-[1.12rem] leading-snug text-cream">
            Every night, one episode.
          </p>
          <p className="mt-1.5 text-[0.7rem] leading-relaxed text-muted">
            Brief the room, hold the gates, ship to canon.
          </p>
        </Link>
        <EngineStatus engine={engine} />
        {user && authEnabled ? <UserCard user={user} /> : null}
        <p className="px-1 font-mono text-[0.5rem] uppercase tracking-[0.18em] text-faint/60">
          Lullaroo · v0.1.0
        </p>
      </div>
    </aside>
  );
}

function UserCard({ user }: { user: User }) {
  const [leaving, setLeaving] = useState(false);
  async function signOut() {
    setLeaving(true);
    try {
      await api.logout();
    } finally {
      // The keys stay on the account; this browser's copy goes with the session.
      replaceCachedKeys(null);
      window.location.assign("/login");
    }
  }
  return (
    <div className="flex items-center gap-2.5 rounded-xl border border-white/[0.07] bg-black/20 p-3">
      <span className="grid size-8 shrink-0 place-items-center rounded-full bg-amber/15 font-mono text-[0.7rem] uppercase text-amber">
        {(user.name || user.email).slice(0, 1)}
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-[0.74rem] text-cream">{user.name || user.email}</p>
        <p className="truncate font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
          {user.role === "admin" ? "Admin" : "Member"}
        </p>
      </div>
      <button
        type="button"
        onClick={() => void signOut()}
        disabled={leaving}
        className="rounded-lg p-2 text-faint transition hover:bg-white/5 hover:text-cream disabled:opacity-50"
        aria-label="Sign out"
        title="Sign out"
      >
        <LogOut className="size-3.5" />
      </button>
    </div>
  );
}
