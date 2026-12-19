"use client";

import { Menu, Plus } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

function sectionFor(pathname: string): { trail: string[]; title: string } {
  if (pathname === "/") return { trail: ["Studio"], title: "Studio" };
  if (pathname.startsWith("/settings")) return { trail: ["Studio", "Settings"], title: "Settings" };
  if (pathname.startsWith("/admin")) return { trail: ["Studio", "Team"], title: "Team" };
  if (pathname.startsWith("/archive")) return { trail: ["Studio", "Archive"], title: "Archive" };
  if (pathname === "/series/new") return { trail: ["Series", "New series"], title: "New series" };
  if (pathname.startsWith("/series/") && pathname.endsWith("/bibles")) {
    return { trail: ["Series", "Bibles"], title: "Bibles" };
  }
  if (pathname.startsWith("/series/")) return { trail: ["Series", "The room"], title: "Series" };
  if (pathname.startsWith("/series")) return { trail: ["Studio", "Series"], title: "Series" };
  if (pathname.startsWith("/bibles")) return { trail: ["Studio", "Bibles"], title: "Bibles" };
  if (pathname.startsWith("/new")) return { trail: ["Studio", "New episode"], title: "New episode" };
  if (pathname.startsWith("/episodes")) {
    return { trail: ["Studio", "Production room"], title: "Production room" };
  }
  return { trail: ["Studio"], title: "Studio" };
}

export function Topbar({ onMenu }: { onMenu: () => void }) {
  const pathname = usePathname();
  const { trail, title } = sectionFor(pathname);
  const [today, setToday] = useState("");

  useEffect(() => {
    setToday(
      new Date().toLocaleDateString("en-US", {
        weekday: "short",
        month: "short",
        day: "numeric",
      }),
    );
  }, []);

  return (
    <header className="sticky top-0 z-40 border-b border-white/[0.06] bg-canvas/70 backdrop-blur-xl">
      <div className="flex h-16 items-center gap-4 px-5 lg:px-9">
        <button
          onClick={onMenu}
          className="rounded-lg border border-white/[0.08] p-2 text-muted transition hover:bg-white/5 hover:text-cream lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="size-4" />
        </button>

        <div className="hidden items-center gap-2.5 text-[0.78rem] sm:flex">
          {trail.map((part, index) => (
            <span key={part} className="flex items-center gap-2.5">
              {index > 0 ? <span className="text-white/20">/</span> : null}
              <span className={index === trail.length - 1 ? "text-cream" : "text-faint"}>
                {part}
              </span>
            </span>
          ))}
        </div>
        <span className="text-[0.82rem] text-cream sm:hidden">{title}</span>

        <div className="ml-auto flex items-center gap-3">
          {today ? (
            <span className="hidden font-mono text-[0.56rem] uppercase tracking-[0.18em] text-faint md:inline">
              {today}
            </span>
          ) : null}
          <span className="hidden h-4 w-px bg-white/10 sm:block" />
          <Link
            href="/new"
            className="flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-white/[0.02] px-3 py-2 text-[0.72rem] font-medium text-muted transition hover:border-amber/25 hover:text-cream"
          >
            <Plus className="size-3.5" />
            <span className="hidden sm:inline">New episode</span>
          </Link>
        </div>
      </div>
    </header>
  );
}
