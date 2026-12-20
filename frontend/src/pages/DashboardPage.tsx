import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, Clock, Database, Server, XCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { fetchHealthSummary } from "../api/health";
import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";
import { CORE_COMMITMENTS, NAV_GROUPS } from "../config/navigation";

export function DashboardPage() {
  const { data, isError, isLoading } = useQuery({
    queryKey: ["health-summary"],
    queryFn: fetchHealthSummary,
    retry: 0,
    refetchOnWindowFocus: false,
  });

  const dbCheck = data?.checks?.database;

  return (
    <div className="space-y-8">
      {/* Intro Banner */}
      <section className="rounded-2xl border border-border-subtle bg-gradient-to-br from-surface to-surface-elevated p-6 sm:p-8">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="emerald">Phase 1 · Foundation</Badge>
          <Badge variant="slate">Public Access · No Login</Badge>
          <Badge variant="slate">Zero-Budget Architecture</Badge>
        </div>

        <h2 className="mt-4 max-w-3xl text-2xl font-semibold tracking-tight text-slate-50 sm:text-3xl">
          Real-Time Global Financial Intelligence &amp; AI Research Platform
        </h2>
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-slate-400">
          This workspace is the live Phase 1 application shell for FinNews. Financial news feeds,
          company filings, economic series, and cloud AI research workflows will appear here as
          Phases 2 through 8 are implemented. No fabricated market data or placeholder AI answers
          are displayed.
        </p>

        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            to="/news"
            className="inline-flex items-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-medium text-slate-950 transition-opacity hover:opacity-90"
          >
            View Upcoming News Explorer
            <ArrowRight className="h-4 w-4" />
          </Link>
          <Link
            to="/research/assistant"
            className="inline-flex items-center gap-2 rounded-lg border border-border-strong bg-surface-elevated px-4 py-2 text-sm font-medium text-slate-200 transition-colors hover:bg-surface-hover"
          >
            AI Research Roadmap
          </Link>
        </div>
      </section>

      {/* Core Commitments */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {CORE_COMMITMENTS.map((item) => {
          const Icon = item.icon;
          return (
            <Card key={item.label} className="flex flex-col justify-between gap-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-400">{item.label}</span>
                <Icon className="h-4 w-4 text-slate-500" />
              </div>
              <div>
                <div className="text-lg font-semibold tracking-tight text-slate-100">
                  {item.value}
                </div>
                <p className="mt-1 text-xs leading-relaxed text-slate-500">{item.detail}</p>
              </div>
            </Card>
          );
        })}
      </section>

      {/* Live System Connectivity */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold tracking-tight text-slate-200">
            Live System Status
          </h3>
          <span className="font-mono text-[11px] text-slate-500">GET /api/v1/health</span>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <Card className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="rounded-lg border border-border-subtle bg-surface-elevated p-2">
                <Server className="h-4 w-4 text-slate-300" />
              </div>
              <div>
                <div className="text-sm font-medium text-slate-100">FastAPI Backend</div>
                <p className="mt-1 text-xs text-slate-400">
                  {isLoading && "Contacting backend health endpoint…"}
                  {isError &&
                    "Backend is not currently reachable from this browser session. Start the FastAPI server on port 8000 to verify live status."}
                  {data &&
                    `Connected (${data.service} v${data.version} · ${data.environment} · ${data.phase})`}
                </p>
              </div>
            </div>
            {isLoading && <Clock className="h-4 w-4 shrink-0 text-slate-400" />}
            {isError && <XCircle className="h-4 w-4 shrink-0 text-slate-500" />}
            {data && <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />}
          </Card>

          <Card className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="rounded-lg border border-border-subtle bg-surface-elevated p-2">
                <Database className="h-4 w-4 text-slate-300" />
              </div>
              <div>
                <div className="text-sm font-medium text-slate-100">
                  PostgreSQL + pgvector
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  {isLoading && "Waiting for backend readiness probe…"}
                  {isError && "Database status unknown while the backend API is offline."}
                  {data && dbCheck?.status === "ok" && (
                    <span>
                      {dbCheck.detail}
                      {dbCheck.latency_ms !== null ? ` (${dbCheck.latency_ms} ms)` : ""}
                    </span>
                  )}
                  {data &&
                    dbCheck?.status !== "ok" &&
                    (dbCheck?.detail ??
                      "Database is not configured or unreachable. Configure DATABASE_URL for Neon Free or local Docker PostgreSQL.")}
                </p>
              </div>
            </div>
            {dbCheck?.status === "ok" ? (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
            ) : (
              <Clock className="h-4 w-4 shrink-0 text-amber-400" />
            )}
          </Card>
        </div>
      </section>

      {/* Planned Modules Overview */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold tracking-tight text-slate-200">
              Platform Module Roadmap
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Select any module to inspect its planned scope and target implementation phase.
            </p>
          </div>
          <Badge variant="amber">Phases 2–9 Pending</Badge>
        </div>

        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {NAV_GROUPS.filter((group) => group.title !== "Overview").map((group) => (
            <Card key={group.title} className="flex flex-col gap-3">
              <div className="flex items-center justify-between border-b border-border-subtle pb-2.5">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                  {group.title}
                </span>
                <span className="font-mono text-[11px] text-slate-500">
                  {group.items.length} modules
                </span>
              </div>

              <ul className="space-y-2">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <li key={item.path}>
                      <Link
                        to={item.path}
                        className="group flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-xs text-slate-400 transition-colors hover:bg-surface-hover hover:text-slate-100"
                      >
                        <span className="flex min-w-0 items-center gap-2">
                          <Icon className="h-3.5 w-3.5 shrink-0 text-slate-500 group-hover:text-emerald-400" />
                          <span className="truncate">{item.label}</span>
                        </span>
                        <span className="shrink-0 font-mono text-[10px] text-slate-500">
                          {item.phase}
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </Card>
          ))}
        </div>
      </section>
    </div>
  );
}
