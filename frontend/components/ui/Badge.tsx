import { cn } from "@/lib/format";
import type { Tone } from "@/lib/stages";

const TONES: Record<Tone, { wrap: string; dot: string; text: string }> = {
  live: {
    wrap: "border-amber/25 bg-amber/[0.08]",
    dot: "bg-amber shadow-[0_0_10px_rgba(233,184,114,0.8)] animate-pulse",
    text: "text-amber-bright",
  },
  review: {
    wrap: "border-ember/30 bg-ember/[0.09]",
    dot: "bg-ember shadow-[0_0_10px_rgba(201,122,82,0.7)]",
    text: "text-[#e8a584]",
  },
  ok: {
    wrap: "border-sage/25 bg-sage/[0.08]",
    dot: "bg-sage",
    text: "text-[#bdd0ac]",
  },
  warn: {
    wrap: "border-[#d9b468]/25 bg-[#d9b468]/[0.07]",
    dot: "bg-[#d9b468]",
    text: "text-[#e5c98f]",
  },
  danger: {
    wrap: "border-rose/25 bg-rose/[0.07]",
    dot: "bg-rose",
    text: "text-rose",
  },
  neutral: {
    wrap: "border-white/10 bg-white/[0.03]",
    dot: "bg-faint",
    text: "text-muted",
  },
  gold: {
    wrap: "border-amber/20 bg-amber/[0.05]",
    dot: "bg-amber",
    text: "text-amber",
  },
};

export function Badge({
  tone = "neutral",
  children,
  className,
  dot = true,
}: {
  tone?: Tone;
  children: React.ReactNode;
  className?: string;
  dot?: boolean;
}) {
  const style = TONES[tone];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2 rounded-full border px-2.5 py-1 font-mono text-[0.6rem] uppercase tracking-[0.16em]",
        style.wrap,
        style.text,
        className,
      )}
    >
      {dot ? <span className={cn("size-1.5 rounded-full", style.dot)} /> : null}
      {children}
    </span>
  );
}
