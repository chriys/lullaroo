"use client";

import { RefreshCw, WifiOff } from "lucide-react";

import { Button } from "./Button";

export function ErrorPanel({
  title = "The engine is quiet",
  message,
  onRetry,
}: {
  title?: string;
  message?: string;
  onRetry?: () => void;
}) {
  return (
    <div className="panel flex flex-col items-center px-8 py-14 text-center">
      <span className="mb-5 grid size-12 place-items-center rounded-full border border-rose/20 bg-rose/[0.06] text-rose">
        <WifiOff className="size-5" strokeWidth={1.5} />
      </span>
      <p className="display text-2xl text-cream">{title}</p>
      <p className="pretty mt-2 max-w-md text-[0.84rem] leading-relaxed text-muted">
        {message ??
          "Start the FastAPI studio on port 8000, then reload. The web room is ready when the engine is."}
      </p>
      <div className="mt-6 flex items-center gap-3">
        {onRetry ? (
          <Button onClick={onRetry} icon={<RefreshCw className="size-4" />}>
            Try again
          </Button>
        ) : (
          <code className="rounded-lg border border-white/10 bg-black/30 px-4 py-2 font-mono text-[0.72rem] text-amber/90">
            uv run uvicorn api.main:app --port 8000
          </code>
        )}
      </div>
    </div>
  );
}
