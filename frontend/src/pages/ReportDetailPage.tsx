import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Printer } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { ContentReveal, DisclaimerBanner, ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import { SlidingTabs } from "../components/motion/SlidingTabs";
import { CitationsList } from "../components/research/CitationsList";
import { fetchReportDetail } from "../services/reportsApi";
import { formatDateTime, humanizeToken } from "../utils/format";

const SECTIONS = [
  { id: "summary", label: "Executive Summary" },
  { id: "findings", label: "Key Findings" },
  { id: "contradictions", label: "Limitations" },
  { id: "coverage", label: "Data Coverage" },
  { id: "conclusion", label: "Conclusion" },
  { id: "references", label: "References" },
];

export function ReportDetailPage() {
  const { reportId } = useParams();
  const [activeSection, setActiveSection] = useState("summary");

  const query = useQuery({
    queryKey: ["reports", "detail", reportId],
    queryFn: ({ signal }) => fetchReportDetail(reportId ?? "", signal),
    enabled: Boolean(reportId),
  });

  if (query.isLoading) return <LoadingSkeleton rows={6} />;
  if (query.isError || !query.data) {
    return (
      <div className="space-y-4">
        <Link
          to="/reports"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-soft hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Reports
        </Link>
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      </div>
    );
  }

  const report = query.data;
  const payload = report.payload;

  return (
    <ContentReveal className="space-y-6">
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/reports"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-soft hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Reports
        </Link>
        <Button variant="secondary" size="sm" onClick={() => window.print()}>
          <Printer className="h-3.5 w-3.5" /> Print / Save PDF
        </Button>
      </div>

      <div className="no-print lg:hidden">
        <SlidingTabs
          ariaLabel="Report sections"
          activeId={activeSection}
          onChange={setActiveSection}
          items={SECTIONS.map((s) => ({ ...s, href: `#${s.id}` }))}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <aside className="no-print hidden lg:col-span-3 lg:block">
          <nav
            aria-label="Report sections"
            className="sticky top-20 rounded-xl border border-border-subtle bg-surface p-4 shadow-card"
          >
            <p className="mb-2.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
              Contents
            </p>
            <ul className="space-y-1 text-xs">
              {SECTIONS.map((s) => (
                <li key={s.id}>
                  <a
                    href={`#${s.id}`}
                    className="block rounded-md px-2.5 py-1.5 font-medium text-ink-secondary hover:bg-surface-tint hover:text-ink-primary"
                  >
                    {s.label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </aside>

        <article className="space-y-5 lg:col-span-9">
          <Card flush className="overflow-hidden">
            <div className="fn-lowkey-panel border-b border-chrome-border px-6 py-6 text-chrome-ink">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-md border border-[#3FF3F5]/40 bg-[#277F78]/25 px-2 py-0.5 text-[11px] font-medium text-[#3FF3F5]">
                  {payload.cover.brand}
                </span>
                <span className="rounded-md border border-chrome-border bg-chrome-surface px-2 py-0.5 text-[11px] text-chrome-muted">
                  {humanizeToken(payload.cover.report_type)}
                </span>
                <span className="rounded-md border border-chrome-border bg-chrome-surface px-2 py-0.5 text-[11px] text-chrome-ink">
                  {humanizeToken(payload.cover.status)}
                </span>
              </div>
              <h2 className="mt-3 text-2xl font-semibold leading-snug tracking-tight text-chrome-ink">
                {payload.cover.title}
              </h2>
              <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-chrome-muted">
                <span>Subject: {payload.cover.subject_label}</span>
                <span>Period: {payload.cover.analysis_period}</span>
                <span>Generated: {formatDateTime(payload.cover.generated_at)}</span>
                <span className="font-mono">{payload.cover.report_uid}</span>
              </div>
            </div>

            <div className="space-y-7 p-6">
              <section className="space-y-2">
                <h3
                  id="summary"
                  className="text-[11px] font-semibold uppercase tracking-[0.14em] text-accent-soft"
                >
                  Executive Summary
                </h3>
                <p className="max-w-prose text-[14px] leading-7 text-ink-secondary">
                  {payload.executive_summary}
                </p>
              </section>

              <section className="space-y-3 border-t border-border-subtle pt-6">
                <h3
                  id="findings"
                  className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted"
                >
                  Key Findings ({payload.key_findings.length})
                </h3>
                {!payload.key_findings.length ? (
                  <p className="text-xs text-ink-muted">No key findings recorded.</p>
                ) : (
                  <ul className="space-y-2.5 text-xs">
                    {payload.key_findings.map((f, idx) => (
                      <li
                        key={idx}
                        className="rounded-lg border border-border-subtle bg-surface-tint/50 p-3.5"
                      >
                        <p className="text-[13px] leading-relaxed text-ink-primary">{f.text}</p>
                        <p className="mt-1 font-mono text-[10px] text-ink-muted">
                          {humanizeToken(f.type)}
                          {f.evidence_ids.length ? ` · ${f.evidence_ids.join(", ")}` : ""}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="space-y-2.5 border-t border-border-subtle pt-6">
                <h3
                  id="contradictions"
                  className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted"
                >
                  Contradictions &amp; Limitations
                </h3>
                {payload.contradictions_and_uncertainty.length ? (
                  <ul className="list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-secondary">
                    {payload.contradictions_and_uncertainty.map((c, i) => (
                      <li key={i}>{c}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-ink-muted">No contradictions flagged.</p>
                )}
                {payload.limitations.length ? (
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-muted">
                    {payload.limitations.map((l, i) => (
                      <li key={i}>{l}</li>
                    ))}
                  </ul>
                ) : null}
              </section>

              <section className="space-y-2.5 border-t border-border-subtle pt-6">
                <h3
                  id="coverage"
                  className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted"
                >
                  Data Coverage
                </h3>
                <pre className="overflow-auto rounded-lg border border-border-subtle bg-surface-tint p-4 font-mono text-[11px] leading-relaxed text-ink-secondary">
                  {JSON.stringify(payload.data_coverage, null, 2)}
                </pre>
              </section>

              <section className="space-y-2 border-t border-border-subtle pt-6">
                <h3
                  id="conclusion"
                  className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted"
                >
                  Conclusion
                </h3>
                <p className="max-w-prose text-[14px] leading-7 text-ink-secondary">
                  {payload.conclusion}
                </p>
              </section>

              <div id="references" className="border-t border-border-subtle pt-6">
                <CitationsList items={payload.references} title="References" />
              </div>
            </div>
          </Card>

          <DisclaimerBanner text={payload.disclaimer} />
        </article>
      </div>
    </ContentReveal>
  );
}
