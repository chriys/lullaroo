import type { ReactNode } from "react";

import { cn } from "@/lib/format";

export function SectionHeading({
  eyebrow,
  title,
  description,
  action,
  className,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "mb-5 flex flex-wrap items-end justify-between gap-4",
        className,
      )}
    >
      <div>
        {eyebrow ? <p className="eyebrow mb-2.5 text-amber/80">{eyebrow}</p> : null}
        <h2 className="display text-[1.9rem] leading-tight text-cream">{title}</h2>
        {description ? (
          <p className="pretty mt-1.5 max-w-xl text-[0.83rem] leading-relaxed text-muted">
            {description}
          </p>
        ) : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}
