import { AppShell } from "@/components/AppShell";
import { EpisodesClient } from "@/components/EpisodesClient";

export default function EpisodesPage() {
  return (
    <AppShell>
      <EpisodesClient />
    </AppShell>
  );
}
