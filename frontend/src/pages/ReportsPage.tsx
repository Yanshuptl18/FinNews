import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, FilePlus2, Loader2 } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import { fetchReports, generateReport } from "../services/reportsApi";
import type { ReportType, ResearchPeriod } from "../types/research";
import { formatBytes, formatDateTime, humanizeToken } from "../utils/format";

const REPORT_TYPES: ReportType[] = [
  "company_intelligence",
  "company_financial_news",
  "competitor_comparison",
  "financial_event_analysis",
  "risk_and_opportunity",
  "macroeconomic_intelligence",
  "sector_intelligence",
];

export function ReportsPage() {
  const navigate = useNavigate();
  const [reportType, setReportType] = useState<ReportType>("company_intelligence");
  const [company, setCompany] = useState("");
  const [companiesCsv, setCompaniesCsv] = useState("");
  const [eventId, setEventId] = useState("");
  const [sector, setSector] = useState("");
  const [seriesCsv, setSeriesCsv] = useState("");
  const [period, setPeriod] = useState<ResearchPeriod>("last_30_days");
  const [page, setPage] = useState(1);

  const listQuery = useQuery({
    queryKey: ["reports", "list", page],
    queryFn: ({ signal }) => fetchReports({ page, page_size: 15 }, signal),
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      generateReport({
        report_type: reportType,
        company: company.trim() || undefined,
        companies: companiesCsv
          ? companiesCsv
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean)
          : undefined,
        event_id: eventId ? Number(eventId) : undefined,
        sector: sector.trim() || undefined,
        series_ids: seriesCsv
          ? seriesCsv
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean)
          : undefined,
        period,
        use_llm: false,
        persist: true,
      }),
    onSuccess: (res) => {
      void listQuery.refetch();
      if (res.report_uid) {
        navigate(`/reports/${res.report_uid}`);
      }
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    generateMutation.mutate();
  };

  const needsCompany = [
    "company_intelligence",
    "company_financial_news",
    "risk_and_opportunity",
  ].includes(reportType);
  const needsCompare = reportType === "competitor_comparison";
  const needsEvent = reportType === "financial_event_analysis";
  const needsSector = reportType === "sector_intelligence";
  const needsSeries = reportType === "macroeconomic_intelligence";

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-ink-primary">Research Reports</h2>
        <p className="mt-0.5 text-xs text-ink-muted">
          Generate and inspect structured JSON reports stored in PostgreSQL with validated
          citations. Browser printing is supported on report detail pages; server PDF export is not
          implemented.
        </p>
      </div>

      <Card>
        <h3 className="mb-3 text-sm font-semibold text-ink-primary">Generate New Report</h3>
        <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="block lg:col-span-2">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Report Type</span>
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value as ReportType)}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            >
              {REPORT_TYPES.map((rt) => (
                <option key={rt} value={rt}>
                  {humanizeToken(rt)}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Period</span>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value as ResearchPeriod)}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            >
              <option value="last_24_hours">Last 24 hours</option>
              <option value="last_7_days">Last 7 days</option>
              <option value="last_30_days">Last 30 days</option>
              <option value="last_90_days">Last 90 days</option>
            </select>
          </label>

          {needsCompany ? (
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">
                Company (name, ticker, or ID)
              </span>
              <input
                type="text"
                required
                value={company}
                onChange={(e) => setCompany(e.target.value)}
                placeholder="e.g. Microsoft"
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
              />
            </label>
          ) : null}

          {needsCompare ? (
            <label className="block lg:col-span-2">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">
                Companies (comma-separated, 2–4)
              </span>
              <input
                type="text"
                required
                value={companiesCsv}
                onChange={(e) => setCompaniesCsv(e.target.value)}
                placeholder="e.g. ALPH, BETA"
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
              />
            </label>
          ) : null}

          {needsEvent ? (
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">Event ID</span>
              <input
                type="number"
                min={1}
                required
                value={eventId}
                onChange={(e) => setEventId(e.target.value)}
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
              />
            </label>
          ) : null}

          {needsSector ? (
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">Sector</span>
              <input
                type="text"
                required
                value={sector}
                onChange={(e) => setSector(e.target.value)}
                placeholder="e.g. Technology"
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
              />
            </label>
          ) : null}

          {needsSeries ? (
            <label className="block lg:col-span-2">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">
                Series IDs (optional, comma-separated)
              </span>
              <input
                type="text"
                value={seriesCsv}
                onChange={(e) => setSeriesCsv(e.target.value)}
                placeholder="e.g. FP.CPI.TOTL.ZG, CPIAUCSL"
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
              />
            </label>
          ) : null}

          <div className="flex items-end">
            <button
              type="submit"
              disabled={generateMutation.isPending}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white hover:bg-accent-strong disabled:opacity-50"
            >
              {generateMutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <FilePlus2 className="h-3.5 w-3.5" />
              )}
              Generate &amp; Save
            </button>
          </div>
        </form>
        {generateMutation.isError ? (
          <div className="mt-3">
            <ErrorState error={generateMutation.error} title="Report generation failed" />
          </div>
        ) : null}
      </Card>

      <Card className="space-y-3">
        <h3 className="text-sm font-semibold text-ink-primary">Persisted Reports</h3>
        {listQuery.isLoading ? (
          <LoadingSkeleton rows={4} />
        ) : listQuery.isError ? (
          <ErrorState error={listQuery.error} onRetry={() => void listQuery.refetch()} />
        ) : !listQuery.data?.items.length ? (
          <EmptyState
            title="No reports saved yet"
            description="Generate any of the 7 FinNews report types above to persist and inspect it here."
          />
        ) : (
          <div className="space-y-2.5">
            {listQuery.data.items.map((rep) => (
              <div
                key={rep.report_uid}
                className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="info">{humanizeToken(rep.report_type)}</Badge>
                    <Badge tone={rep.status === "completed" ? "success" : "warning"}>
                      {humanizeToken(rep.status)}
                    </Badge>
                  </div>
                  <span className="font-mono text-[11px] text-ink-muted">
                    {formatDateTime(rep.generated_at)} · {formatBytes(rep.size_bytes)}
                  </span>
                </div>
                <Link
                  to={`/reports/${rep.report_uid}`}
                  className="mt-1.5 block text-sm font-semibold text-ink-primary hover:text-accent-strong"
                >
                  {rep.title}
                </Link>
                <p className="mt-1 text-ink-secondary">{rep.executive_summary}</p>
                <p className="mt-1.5 font-mono text-[11px] text-ink-muted">
                  {rep.citation_count} citation(s) · {rep.source_count} source(s) ·{" "}
                  {rep.llm_used ? `LLM: ${rep.model_name}` : "Structured evidence only"}
                </p>
              </div>
            ))}

            <div className="flex items-center justify-end gap-2 pt-1">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 rounded border border-border-subtle px-2.5 py-1 text-xs hover:bg-surface-hover disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={!listQuery.data.has_next}
                onClick={() => setPage((p) => p + 1)}
                className="inline-flex items-center gap-1 rounded border border-border-subtle px-2.5 py-1 text-xs hover:bg-surface-hover disabled:opacity-40"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
