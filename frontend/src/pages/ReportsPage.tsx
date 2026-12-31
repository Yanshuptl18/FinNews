import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, FilePlus2, FileText } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { PageHeader } from "../components/ui/PageHeader";
import { fieldLabelClass, inputClass, selectClass } from "../components/ui/FormControls";
import { ContentReveal, EmptyState, ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import { MagneticWrapper } from "../components/motion/MagneticWrapper";
import { ProgressButton } from "../components/motion/ProgressButton";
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
      <PageHeader
        eyebrow="Research Library"
        title="Research Reports"
        description="Generate, save, and read structured financial research reports backed by verified citations. Print any report directly to PDF."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="h-fit lg:sticky lg:top-20 lg:col-span-4">
          <h3 className="mb-4 border-b border-border-subtle pb-3 text-sm font-semibold text-ink-primary">
            Generate New Report
          </h3>
          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div>
              <label htmlFor="report-type" className={fieldLabelClass}>
                Report Type
              </label>
              <select
                id="report-type"
                value={reportType}
                onChange={(e) => setReportType(e.target.value as ReportType)}
                className={selectClass}
              >
                {REPORT_TYPES.map((rt) => (
                  <option key={rt} value={rt}>
                    {humanizeToken(rt)}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="report-period" className={fieldLabelClass}>
                Analysis Period
              </label>
              <select
                id="report-period"
                value={period}
                onChange={(e) => setPeriod(e.target.value as ResearchPeriod)}
                className={selectClass}
              >
                <option value="last_24_hours">Last 24 hours</option>
                <option value="last_7_days">Last 7 days</option>
                <option value="last_30_days">Last 30 days</option>
                <option value="last_90_days">Last 90 days</option>
              </select>
            </div>

            {needsCompany ? (
              <div>
                <label htmlFor="report-company" className={fieldLabelClass}>
                  Company (name, ticker, or ID)
                </label>
                <input
                  id="report-company"
                  type="text"
                  required
                  value={company}
                  onChange={(e) => setCompany(e.target.value)}
                  placeholder="e.g. Microsoft"
                  className={inputClass}
                />
              </div>
            ) : null}

            {needsCompare ? (
              <div>
                <label htmlFor="report-companies" className={fieldLabelClass}>
                  Companies (comma-separated, 2–4)
                </label>
                <input
                  id="report-companies"
                  type="text"
                  required
                  value={companiesCsv}
                  onChange={(e) => setCompaniesCsv(e.target.value)}
                  placeholder="e.g. MSFT, AAPL"
                  className={inputClass}
                />
              </div>
            ) : null}

            {needsEvent ? (
              <div>
                <label htmlFor="report-event-id" className={fieldLabelClass}>
                  Event ID
                </label>
                <input
                  id="report-event-id"
                  type="number"
                  min={1}
                  required
                  value={eventId}
                  onChange={(e) => setEventId(e.target.value)}
                  className={inputClass}
                />
              </div>
            ) : null}

            {needsSector ? (
              <div>
                <label htmlFor="report-sector" className={fieldLabelClass}>
                  Sector
                </label>
                <input
                  id="report-sector"
                  type="text"
                  required
                  value={sector}
                  onChange={(e) => setSector(e.target.value)}
                  placeholder="e.g. Technology"
                  className={inputClass}
                />
              </div>
            ) : null}

            {needsSeries ? (
              <div>
                <label htmlFor="report-series" className={fieldLabelClass}>
                  Series IDs (optional, comma-separated)
                </label>
                <input
                  id="report-series"
                  type="text"
                  value={seriesCsv}
                  onChange={(e) => setSeriesCsv(e.target.value)}
                  placeholder="e.g. FP.CPI.TOTL.ZG, CPIAUCSL"
                  className={inputClass}
                />
              </div>
            ) : null}

            <MagneticWrapper className="block w-full">
              <ProgressButton
                type="submit"
                isLoading={generateMutation.isPending}
                isSuccess={generateMutation.isSuccess}
                isError={generateMutation.isError}
                loadingLabel="Generating..."
                successLabel="Saved"
                errorLabel="Failed"
                className="w-full"
              >
                <FilePlus2 className="h-3.5 w-3.5" />
                Generate &amp; Save
              </ProgressButton>
            </MagneticWrapper>

            {generateMutation.isError ? (
              <ErrorState error={generateMutation.error} title="Report generation failed" />
            ) : null}
          </form>
        </Card>

        <Card flush className="overflow-hidden lg:col-span-8">
          <div className="flex items-center justify-between border-b border-border-subtle px-5 py-3.5">
            <h3 className="text-sm font-semibold text-ink-primary">Saved Reports</h3>
            {listQuery.data ? (
              <span className="font-mono text-[11px] text-ink-muted">
                {listQuery.data.total} total
              </span>
            ) : null}
          </div>

          {listQuery.isLoading ? (
            <div className="p-5">
              <LoadingSkeleton variant="wire" rows={4} />
            </div>
          ) : listQuery.isError ? (
            <div className="p-5">
              <ErrorState error={listQuery.error} onRetry={() => void listQuery.refetch()} />
            </div>
          ) : !listQuery.data?.items.length ? (
            <div className="p-5">
              <EmptyState
                title="No reports saved yet"
                description="Generate any of the available report types on the left to build your research archive."
              />
            </div>
          ) : (
            <ContentReveal>
              <ul className="divide-y divide-border-subtle">
                {listQuery.data.items.map((rep) => (
                  <li
                    key={rep.report_uid}
                    className="px-5 py-4 transition-colors hover:bg-surface-tint/60"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone="neutral">{humanizeToken(rep.report_type)}</Badge>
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
                      className="mt-2 flex items-center gap-2 text-[15px] font-semibold text-ink-primary hover:text-accent-soft"
                    >
                      <FileText className="h-4 w-4 shrink-0 text-accent-soft" aria-hidden="true" />
                      <span>{rep.title}</span>
                    </Link>
                    <p className="mt-1.5 text-[13px] leading-relaxed text-ink-secondary">
                      {rep.executive_summary}
                    </p>
                    <p className="mt-2 font-mono text-[11px] text-ink-muted">
                      {rep.citation_count} citation(s) · {rep.source_count} source(s) ·{" "}
                      {rep.llm_used ? `Model: ${rep.model_name}` : "Structured evidence only"}
                    </p>
                  </li>
                ))}
              </ul>

              <div className="flex items-center justify-between border-t border-border-subtle bg-surface-tint/40 px-5 py-3">
                <span className="font-mono text-[11px] text-ink-muted">
                  Page {listQuery.data.page}
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    <ChevronLeft className="h-3.5 w-3.5" /> Prev
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={!listQuery.data.has_next}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next <ChevronRight className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            </ContentReveal>
          )}
        </Card>
      </div>
    </div>
  );
}
