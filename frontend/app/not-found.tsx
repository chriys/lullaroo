import { ArrowLeft } from "lucide-react";
import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto flex min-h-[60vh] max-w-lg flex-col items-center justify-center text-center">
      <p className="eyebrow text-amber/80">404 · No such room</p>
      <h1 className="display mt-4 text-[3rem] leading-[0.98] text-cream">
        This door is <em className="italic text-amber-bright">dark.</em>
      </h1>
      <p className="pretty mt-3 text-[0.84rem] leading-relaxed text-muted">
        The episode you are looking for is not in the archive. It may have been
        removed, or the link may be from a different studio.
      </p>
      <Link
        href="/"
        className="mt-7 inline-flex h-10 items-center gap-2 rounded-xl border border-white/10 px-4 text-[0.78rem] text-muted transition hover:border-amber/25 hover:text-cream"
      >
        <ArrowLeft className="size-3.5" />
        Back to the studio
      </Link>
    </div>
  );
}
