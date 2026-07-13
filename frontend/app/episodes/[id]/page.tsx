import { AppShell } from "@/components/AppShell";
import { EpisodeDetailClient } from "@/components/EpisodeDetailClient";

export default async function EpisodeDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return (
    <AppShell>
      <EpisodeDetailClient episodeId={Number(id)} />
    </AppShell>
  );
}
