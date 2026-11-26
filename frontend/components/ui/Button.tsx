import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

import { cn } from "@/lib/format";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "quiet";
type Size = "sm" | "md" | "lg";

const VARIANTS: Record<Variant, string> = {
  primary:
    "inner-light bg-gradient-to-b from-amber-bright via-amber to-[#d7a45e] text-ink shadow-[0_16px_40px_-18px_rgba(233,184,114,0.65)] hover:brightness-[1.06] active:brightness-[0.98]",
  secondary:
    "border border-white/10 bg-white/[0.035] text-cream hover:border-amber/30 hover:bg-white/[0.06]",
  ghost:
    "border border-transparent text-muted hover:border-white/8 hover:bg-white/[0.035] hover:text-cream",
  danger:
    "border border-rose/25 bg-rose/[0.07] text-rose hover:border-rose/45 hover:bg-rose/[0.12]",
  quiet: "text-muted hover:text-cream",
};

const SIZES: Record<Size, string> = {
  sm: "h-9 gap-2 rounded-lg px-3.5 text-[0.78rem]",
  md: "h-11 gap-2.5 rounded-xl px-5 text-[0.84rem]",
  lg: "h-12 gap-3 rounded-xl px-6 text-[0.9rem]",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
}

export function Button({
  variant = "secondary",
  size = "md",
  loading = false,
  icon,
  className,
  children,
  disabled,
  ...props
}: ButtonProps) {
  return (
    <button
      {...props}
      disabled={disabled || loading}
      className={cn(
        "group relative inline-flex select-none items-center justify-center font-medium tracking-[-0.005em] transition-all duration-200",
        "disabled:cursor-not-allowed disabled:opacity-40",
        VARIANTS[variant],
        SIZES[size],
        className,
      )}
    >
      {loading ? <Loader2 className="size-4 animate-spin" /> : icon}
      {children}
    </button>
  );
}
