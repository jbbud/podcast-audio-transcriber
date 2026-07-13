import { AppShell } from "@/components/AppShell";
import { ExportsClient } from "@/components/ExportsClient";

export default function ExportsPage() {
  return (
    <AppShell active="exports">
      <ExportsClient />
    </AppShell>
  );
}
