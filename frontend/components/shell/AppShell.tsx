"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { ToastProvider } from "@/components/ui/Toast";
import { setKeyOwner } from "@/lib/keys";
import type { EngineConfig, User } from "@/lib/types";

import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

export function AppShell({
  children,
  engine,
  user,
  authEnabled = true,
}: {
  children: ReactNode;
  engine?: EngineConfig | null;
  user?: User | null;
  authEnabled?: boolean;
}) {
  // Before any child reads saved keys (children's effects run before ours).
  setKeyOwner(user?.id ?? "");
  const [menuOpen, setMenuOpen] = useState(false);
  const pathname = usePathname();
  const reduce = useReducedMotion();

  useEffect(() => {
    setMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    document.body.style.overflow = menuOpen ? "hidden" : "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [menuOpen]);

  return (
    <ToastProvider>
      <div className="noise" aria-hidden="true" />
      <div className="min-h-screen lg:grid lg:grid-cols-[264px_minmax(0,1fr)]">
        <div className="sticky top-0 hidden h-screen lg:block">
          <Sidebar engine={engine} user={user} authEnabled={authEnabled} />
        </div>

        <div className="flex min-w-0 flex-col">
          <Topbar onMenu={() => setMenuOpen(true)} />
          <main className="mx-auto w-full max-w-[1400px] flex-1 px-5 pb-20 pt-7 sm:px-7 lg:px-9 lg:pt-9">
            {children}
          </main>
          <footer className="border-t border-white/[0.05] px-5 py-5 sm:px-7 lg:px-9">
            <div className="mx-auto flex w-full max-w-[1400px] flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-[0.52rem] uppercase tracking-[0.2em] text-faint/60">
                Written for the ear · Lullaroo studio
              </span>
              <span className="font-mono text-[0.52rem] uppercase tracking-[0.2em] text-faint/40">
                LangGraph · DeepSeek / Gemini · ElevenLabs / Chirp 3 HD · Stable Audio 3 · Flux
              </span>
              <span className="font-mono text-[0.52rem] uppercase tracking-[0.2em] text-faint/30">
                Powered by Stability AI
              </span>
            </div>
          </footer>
        </div>
      </div>

      <AnimatePresence>
        {menuOpen ? (
          <motion.div
            className="fixed inset-0 z-[80] lg:hidden"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          >
            <button
              className="absolute inset-0 bg-black/70 backdrop-blur-sm"
              onClick={() => setMenuOpen(false)}
              aria-label="Close menu"
            />
            <motion.div
              className="absolute inset-y-0 left-0 w-[86%] max-w-[310px] bg-canvas shadow-2xl"
              initial={reduce ? { x: 0 } : { x: "-100%" }}
              animate={{ x: 0 }}
              exit={reduce ? { x: 0 } : { x: "-100%" }}
              transition={{ type: "spring", stiffness: 300, damping: 32 }}
            >
              <Sidebar
                engine={engine}
                user={user}
                authEnabled={authEnabled}
                onNavigate={() => setMenuOpen(false)}
                onClose={() => setMenuOpen(false)}
              />
            </motion.div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </ToastProvider>
  );
}
