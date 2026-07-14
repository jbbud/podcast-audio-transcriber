import { AudioLines } from "lucide-react";
import Link from "next/link";

export function AppShell({
  active = "episodes",
  children,
}: {
  active?: "episodes" | "exports" | "training" | "evaluations";
  children: React.ReactNode;
}) {
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-icon">
            <AudioLines size={18} aria-hidden="true" />
          </span>
          <span>Podcast Audio Transcriber</span>
        </div>
        <nav className="nav" aria-label="Primary">
          <Link className={active === "episodes" ? "active" : undefined} href="/episodes">
            Episodes
          </Link>
          <Link className={active === "exports" ? "active" : undefined} href="/exports">
            Exports
          </Link>
          <Link
            className={active === "training" ? "active" : undefined}
            href="/training"
          >
            Training
          </Link>
          <Link
            className={active === "evaluations" ? "active" : undefined}
            href="/evaluations"
          >
            Evaluations
          </Link>
        </nav>
      </header>
      <main className="page">{children}</main>
    </div>
  );
}
