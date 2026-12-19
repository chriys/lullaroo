import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { EpisodeRoom } from "@/components/episodes/EpisodeRoom";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { ApiError, errorMessage } from "@/lib/api";
import { api } from "@/lib/server-api";

export const dynamic = "force-dynamic";

type PageParams = Promise<{ id: string }>;

export async function generateMetadata({
  params,
}: {
  params: PageParams;
}): Promise<Metadata> {
  try {
    const { id } = await params;
    const episode = await api.episode(id);
    return {
      title: episode.title,
      description: episode.logline || episode.brief?.goal || "An episode in the room.",
    };
  } catch {
    return { title: "Episode" };
  }
}

export default async function EpisodePage({ params }: { params: PageParams }) {
  const { id } = await params;
  try {
    const episode = await api.episode(id);
    return <EpisodeRoom initial={episode} />;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      notFound();
    }
    return (
      <div className="mx-auto max-w-2xl pt-10">
        <ErrorPanel
          title="The room could not be reached"
          message={errorMessage(error)}
        />
      </div>
    );
  }
}
