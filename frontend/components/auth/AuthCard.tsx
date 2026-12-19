import type { ReactNode } from "react";

import { Wordmark } from "@/components/brand/Mark";

/** The centered card used by sign-in and invite pages (no studio shell). */
export function AuthCard({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow: string;
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="flex min-h-screen items-center justify-center px-5 py-12">
      <div className="noise" aria-hidden="true" />
      <div className="w-full max-w-md">
        <div className="mb-8 flex justify-center">
          <Wordmark />
        </div>
        <div className="panel p-6 sm:p-8">
          <p className="eyebrow text-amber/80">{eyebrow}</p>
          <h1 className="display mt-3 text-[2.2rem] leading-[1.02] text-cream">{title}</h1>
          {description ? (
            <p className="pretty mt-2 text-[0.82rem] leading-relaxed text-muted">{description}</p>
          ) : null}
          <div className="mt-6">{children}</div>
        </div>
      </div>
    </div>
  );
}

/** Only same-site paths, so a crafted ?next= cannot send people elsewhere. */
export function safeNext(next: string | undefined | null): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return "/";
  }
  return next;
}
