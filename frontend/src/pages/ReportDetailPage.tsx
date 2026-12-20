import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Printer } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { DisclaimerBanner, ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import { CitationsList } from "../components/research/CitationsList";
import { fetchReportDetail } from "../services/reportsApi";
import { formatDateTime, humanizeToken } from "../utils/format";

export function ReportDetailPage() {
  const { reportId } = useParams();

  const query = useQuery({
    queryKey: ["reports", "detail", reportId],
    queryFn: ({ signal }) => fetchReportDetail(reportId ?? "", signal),
    enabled: Boolean(reportId),
  });

  if (query.isLoading) return <LoadingSkeleton rows={6} />;
  if (query.isError || !query.data) {
    return (
      <div className="space-y-4">
        <Link to="/reports" className="inline-flex items-center gap-1 text-xs text-accent-strong hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Reports
        </Link>
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      </div>
    );
  }

  const report = query.data;
  const payload = report.payload;

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/reports"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-strong hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Reports
        </Link>
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-hover"
        >
          <Printer className="h-3.5 w-3.5" /> Print Report
        </button>
      </div>

      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="info">{payload.cover.brand}</Badge>
          <Badge tone="neutral">{humanizeToken(payload.cover.report_type)}</Badge>
          <Badge tone={payload.cover.status === "completed" ? "success" : "warning"}>
            {humanizeToken(payload.cover.status)}
          </Badge>
        </div>
        <h2 className="text-xl font-semibold text-ink-primary">{payload.cover.title}</h2>
        <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-ink-muted">
          <span>Subject: {payload.cover.subject_label}</span>
          <span>Period: {payload.cover.analysis_period}</span>
          <span>Generated: {formatDateTime(payload.cover.generated_at)}</span>
          <span className="font-mono">{payload.cover.report_uid}</span>
        </div>
      </Card>

      <nav
        aria-label="Report sections"
        className="no-print flex flex-wrap gap-2 text-xs text-ink-secondary"
      >
        {["summary", "findings", "contradictions", "coverage", "conclusion", "references"].map(
          (id) => (
            <a
              key={id}
              href={`#${id}`}
              className="rounded-full border border-border-subtle bg-surface px-3 py-1 hover:border-border-strong hover:text-ink-primary"
            >
              {humanizeToken(id)}
            </a>
          )
        )}
      </nav>

      <Card className="space-y-2">
        <h3 id="summary" className="text-sm font-semibold text-ink-primary">
          Executive Summary
        </h3>
        <p className="text-sm leading-relaxed text-ink-secondary">{payload.executive_summary}</p>
      </Card>

      <Card className="space-y-3">
        <h3 id="findings" className="text-sm font-semibold text-ink-primary">
          Key Findings ({payload.key_findings.length})
        </h3>
        {!payload.key_findings.length ? (
          <p className="text-xs text-ink-muted">No key findings recorded.</p>
        ) : (
          <ul className="space-y-2 text-xs">
            {payload.key_findings.map((f, idx) => (
              <li
                key={idx}
                className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-3"
              >
                <p className="text-ink-primary">{f.text}</p>
                <p className="mt-1 font-mono text-[10px] text-ink-muted">
                  {humanizeToken(f.type)}
                  {f.evidence_ids.length ? ` · ${f.evidence_ids.join(", ")}` : ""}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="space-y-2">
        <h3 id="contradictions" className="text-sm font-semibold text-ink-primary">
          Contradictions &amp; Limitations
        </h3>
        {payload.contradictions_and_uncertainty.length ? (
          <ul className="list-disc space-y-1 pl-4 text-xs text-amber-800 dark:text-amber-300">
            {payload.contradictions_and_uncertainty.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-ink-muted">No contradictions flagged.</p>
        )}
        {payload.limitations.length ? (
          <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-ink-muted">
            {payload.limitations.map((l, i) => (
              <li key={i}>{l}</li>
            ))}
          </ul>
        ) : null}
      </Card>

      <Card className="space-y-2">
        <h3 id="coverage" className="text-sm font-semibold text-ink-primary">
          Data Coverage
        </h3>
        <pre className="overflow-auto rounded-lg border border-border-subtle bg-surface-elevated p-3 font-mono text-[11px] text-ink-secondary">
          {JSON.stringify(payload.data_coverage, null, 2)}
        </pre>
      </Card>

      <Card className="space-y-2">
        <h3 id="conclusion" className="text-sm font-semibold text-ink-primary">
          Conclusion
        </h3>
        <p className="text-xs leading-relaxed text-ink-secondary">{payload.conclusion}</p>
      </Card>

      <Card>
        <div id="references">
          <CitationsList items={payload.references} title="References" />
        </div>
      </Card>

      <DisclaimerBanner text={payload.disclaimer} />
    </div>
  );
}
