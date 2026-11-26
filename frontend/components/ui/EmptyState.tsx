import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/format";

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
  compact = false,
}: {
  icon: LucideIcon;
  title: string;
  description?: string;
  action?: ReactNode;
  className?: string;
  compact?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-2xl border border-dashed border-white/10 bg-white/[0.015] text-center",
        compact ? "px-6 py-10" : "px-8 py-16",
        className,
      )}
    >
      <span className="mb-4 grid size-11 place-items-center rounded-full border border-white/10 bg-white/[0.03] text-amber/80">
        <Icon className="size-5" strokeWidth={1.5} />
      </span>
      <p className="display text-xl text-cream">{title}</p>
      {description ? (
        <p className="pretty mt-2 max-w-sm text-[0.82rem] leading-relaxed text-muted">
          {description}
        </p>
      ) : null}
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}
