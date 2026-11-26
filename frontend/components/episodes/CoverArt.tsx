import { Mark } from "@/components/brand/Mark";
import { cn, initials } from "@/lib/format";

const PALETTES = [
  "radial-gradient(120% 120% at 18% 0%, rgba(233,184,114,0.22), transparent 55%), radial-gradient(90% 90% at 90% 100%, rgba(201,122,82,0.24), transparent 60%), linear-gradient(155deg, #241d16, #0d0b09 76%)",
  "radial-gradient(120% 120% at 82% 4%, rgba(163,184,146,0.16), transparent 56%), radial-gradient(90% 90% at 10% 100%, rgba(233,184,114,0.16), transparent 58%), linear-gradient(155deg, #1d211a, #0c0b09 78%)",
  "radial-gradient(120% 120% at 16% 6%, rgba(217,138,120,0.2), transparent 55%), radial-gradient(100% 90% at 92% 100%, rgba(201,122,82,0.18), transparent 60%), linear-gradient(155deg, #251a16, #0d0b09 76%)",
  "radial-gradient(120% 120% at 76% 0%, rgba(201,122,82,0.2), transparent 58%), radial-gradient(90% 90% at 6% 96%, rgba(163,184,146,0.12), transparent 60%), linear-gradient(155deg, #221a14, #0b0a09 78%)",
];

function paletteFor(seed: string): string {
  let hash = 0;
  for (let index = 0; index < seed.length; index += 1) {
    hash = (hash * 31 + seed.charCodeAt(index)) >>> 0;
  }
  return PALETTES[hash % PALETTES.length];
}

export function CoverArt({
  src,
  title,
  seed,
  className,
  imgClassName,
  overlay = false,
}: {
  src?: string | null;
  title: string;
  seed?: string;
  className?: string;
  imgClassName?: string;
  overlay?: boolean;
}) {
  return (
    <div className={cn("relative overflow-hidden bg-raised", className)}>
      {src ? (
        <img
          src={src}
          alt=""
          className={cn(
            "h-full w-full object-cover transition-transform duration-[900ms] ease-out",
            imgClassName,
          )}
          loading="lazy"
        />
      ) : (
        <div
          className="flex h-full w-full items-center justify-center"
          style={{ background: paletteFor(seed ?? title) }}
        >
          <div className="absolute inset-0 opacity-[0.14] [background-image:repeating-linear-gradient(115deg,transparent_0,transparent_10px,rgba(245,237,225,0.35)_11px,transparent_12px)]" />
          <div className="relative flex flex-col items-center gap-2">
            <Mark size={26} className="opacity-50" />
            <span className="display text-[2.6rem] leading-none tracking-[0.02em] text-cream/25">
              {initials(title)}
            </span>
          </div>
          <div className="absolute inset-x-4 bottom-4 flex items-end justify-between opacity-30">
            <span className="font-mono text-[0.44rem] uppercase tracking-[0.24em] text-cream">
              Lullaroo
            </span>
            <span className="font-mono text-[0.44rem] uppercase tracking-[0.2em] text-cream">
              Audio drama
            </span>
          </div>
        </div>
      )}
      {overlay ? (
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/75 via-black/10 to-transparent" />
      ) : null}
    </div>
  );
}
