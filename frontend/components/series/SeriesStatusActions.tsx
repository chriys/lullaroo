"use client";

import { Archive, RotateCcw } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/format";
import type { SeriesCard } from "@/lib/types";
import { useToast } from "@/components/ui/Toast";

export function SeriesStatusActions({ series }: { series: SeriesCard }) {
  const router = useRouter();
  const { toast } = useToast();
  const [busy, setBusy] = useState(false);
  const archived = series.status === "archived";

  async function toggle() {
    setBusy(true);
    try {
      await api.updateSeries(series.id, {
        status: archived ? "active" : "archived",
      });
      toast({
        title: archived ? "Series restored." : "Series archived.",
        description: archived
          ? "The world is back on the shelf."
          : "The canon and episodes stay intact. You can restore it from the series shelf.",
        tone: "info",
      });
      router.refresh();
      if (!archived) router.push("/series");
    } catch (error) {
      toast({ title: "Could not update the series.", description: errorMessage(error), tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      onClick={() => void toggle()}
      disabled={busy}
      className={cn(
        "inline-flex h-10 items-center gap-2 rounded-lg border px-4 text-[0.78rem] transition disabled:opacity-40",
        archived
          ? "border-sage/20 bg-sage/[0.04] text-sage hover:border-sage/40"
          : "border-white/10 text-faint hover:border-rose/30 hover:text-rose",
      )}
      title={archived ? "Restore this series" : "Archive this series"}
    >
      {archived ? <RotateCcw className="size-3.5" /> : <Archive className="size-3.5" />}
      {busy ? "Updating…" : archived ? "Restore series" : "Archive series"}
    </button>
  );
}
