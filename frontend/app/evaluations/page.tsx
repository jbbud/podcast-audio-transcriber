import { AppShell } from "@/components/AppShell";

export default function EvaluationsPage() {
  return (
    <AppShell active="evaluations">
      <div className="page-heading">
        <div>
          <h1 className="page-title">Evaluations</h1>
          <p className="page-subtitle">WER/CER reporting will land after export.</p>
        </div>
      </div>
      <section className="panel empty-state">No evaluations yet</section>
    </AppShell>
  );
}
