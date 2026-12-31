import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, FileText } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import {
  CompletenessBadge,
  ConfidenceBadge,
  ContentReveal,
  DisclaimerBanner,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { LiquidHeartButton } from "../components/motion/LiquidHeartButton";
import { MagneticWrapper } from "../components/motion/MagneticWrapper";
import { OriginMenu } from "../components/motion/OriginMenu";
import { ProgressButton } from "../components/motion/ProgressButton";
import { SlidingTabs } from "../components/motion/SlidingTabs";
import { SentimentBarChart } from "../components/charts/SentimentBarChart";
import { CitationsList } from "../components/research/CitationsList";
import { fetchCompanyProfile } from "../services/companyApi";
import { generateReport } from "../services/reportsApi";
import { useWatchlistContext } from "../app/appContexts";
import type { ResearchPeriod } from "../types/research";
import { formatDateOnly, humanizeToken } from "../utils/format";

export function CompanyProfilePage() {
  const { companyId } = useParams();
  const navigate = useNavigate();
  const id = Number(companyId);
  const validId = Number.isInteger(id) && id > 0;
  const [period, setPeriod] = useState<ResearchPeriod>("last_30_days");
  const [activeTab, setActiveTab] = useState("metrics");
  const { isSaved, addCompany, removeCompany } = useWatchlistContext();

  const query = useQuery({
    queryKey: ["companies", "profile", id, period],
    queryFn: ({ signal }) => fetchCompanyProfile(id, period, signal),
    enabled: validId,
  });

  const reportMutation = useMutation({
    mutationFn: () =>
      generateReport({
        report_type: "company_intelligence",
        company_id: id,
        period,
        persist: true,
      }),
    onSuccess: (res) => {
      if (res.report_uid) {
        navigate(`/reports/${res.report_uid}`);
      }
    },
  });

  if (!validId) {
    return <ErrorState error={new Error("Invalid company ID.")} title="Invalid company route" />;
  }

  if (query.isLoading) return <LoadingSkeleton rows={6} />;
  if (query.isError || !query.data) {
    return (
      <div className="space-y-4">
        <Link
          to="/companies"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-soft hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Companies
        </Link>
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      </div>
    );
  }

  const p = query.data;
  const saved = isSaved(p.company_id);

  return (
    <ContentReveal className="space-y-6">
      <Link
        to="/companies"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-soft hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Companies
      </Link>

      <section className="fn-lowkey-panel rounded-xl border border-chrome-border text-chrome-ink shadow-card">
        <div className="flex flex-col gap-5 px-5 py-6 sm:flex-row sm:items-start sm:justify-between sm:px-6">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-2xl font-semibold tracking-tight text-chrome-ink">
                {p.canonical_name}
              </h2>
              {p.primary_ticker ? (
                <span className="rounded-md border border-[#2e8b6c]/50 bg-[#176b50]/30 px-2 py-0.5 font-mono text-xs font-semibold text-[#6cd0ad]">
                  {p.primary_ticker}
                </span>
              ) : null}
            </div>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-chrome-muted">
              {p.exchange ? <span>{p.exchange}</span> : null}
              {p.sector ? <span>{p.sector}</span> : null}
              <span>CIK: <span className="font-mono text-chrome-ink">{p.cik ?? "Unavailable"}</span></span>
              <span>Country: {p.country_code ?? "Unavailable"}</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <OriginMenu<ResearchPeriod>
              ariaLabel="Analysis period"
              variant="chrome"
              value={period}
              onChange={setPeriod}
              options={[
                { value: "last_24_hours", label: "Last 24 hours" },
                { value: "last_7_days", label: "Last 7 days" },
                { value: "last_30_days", label: "Last 30 days" },
                { value: "last_90_days", label: "Last 90 days" },
              ]}
            />
            <LiquidHeartButton
              variant="chrome"
              saved={saved}
              label="Save to Watchlist"
              savedLabel="Saved"
              ariaLabel={
                saved
                  ? `Remove ${p.canonical_name} from watchlist`
                  : `Add ${p.canonical_name} to watchlist`
              }
              onToggle={() =>
                saved
                  ? removeCompany(p.company_id)
                  : addCompany({
                      companyId: p.company_id,
                      name: p.canonical_name,
                      ticker: p.primary_ticker,
                      sector: p.sector,
                    })
              }
              className="h-9 px-3 text-xs"
            />
            <MagneticWrapper>
              <ProgressButton
                isLoading={reportMutation.isPending}
                isSuccess={reportMutation.isSuccess}
                isError={reportMutation.isError}
                loadingLabel="Generating..."
                successLabel="Report Created"
                errorLabel="Failed"
                onClick={() => reportMutation.mutate()}
              >
                <FileText className="h-3.5 w-3.5" />
                Generate Report
              </ProgressButton>
            </MagneticWrapper>
          </div>
        </div>

        <div className="grid grid-cols-2 divide-x divide-y divide-chrome-border border-t border-chrome-border sm:grid-cols-4 sm:divide-y-0">
          {[
            { label: "Documents", value: p.data_coverage.document_count },
            { label: "Distinct Publishers", value: p.data_coverage.distinct_publishers },
            { label: "Events Linked", value: p.data_coverage.event_count },
            { label: "Metrics Extracted", value: p.financial_metrics.length },
          ].map((stat) => (
            <div key={stat.label} className="px-5 py-3">
              <p className="text-[11px] text-chrome-muted">{stat.label}</p>
              <p className="mt-1 font-mono text-xl font-semibold text-chrome-ink">{stat.value}</p>
            </div>
          ))}
        </div>
      </section>

      <SlidingTabs
        ariaLabel="Profile sections"
        activeId={activeTab}
        onChange={setActiveTab}
        items={[
          { id: "metrics", label: "Financial Metrics", href: "#metrics" },
          { id: "sentiment", label: "Sentiment", href: "#sentiment" },
          { id: "findings", label: "Risks & Opportunities", href: "#findings" },
          { id: "developments", label: "Developments", href: "#developments" },
          { id: "sources", label: "Sources", href: "#sources" },
        ]}
      />

      {reportMutation.isError ? (
        <ErrorState error={reportMutation.error} title="Report generation failed" />
      ) : null}

      <DisclaimerBanner text={p.market_price_note} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card flush className="lg:col-span-7">
          <div className="border-b border-border-subtle px-5 py-3.5">
            <h3 id="metrics" className="text-sm font-semibold text-ink-primary">
              Extracted Financial Metrics
            </h3>
          </div>
          <div className="p-5">
            {!p.financial_metrics.length ? (
              <EmptyState
                title="No metrics extracted"
                description="No structured figures were found in permitted document text for this period."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border-subtle text-[11px] uppercase tracking-wider text-ink-muted">
                    <tr>
                      <th className="py-2.5 pr-3">Metric</th>
                      <th className="py-2.5 pr-3 text-right">Value</th>
                      <th className="py-2.5 pr-3">Period</th>
                      <th className="py-2.5 pr-3">Basis</th>
                      <th className="py-2.5 text-right">Evidence</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle">
                    {p.financial_metrics.map((m, idx) => (
                      <tr key={`${m.metric_name}-${m.document_id}-${idx}`}>
                        <td className="py-2.5 pr-3 font-medium text-ink-primary">
                          {humanizeToken(m.metric_name)}
                        </td>
                        <td className="py-2.5 pr-3 text-right font-mono font-medium text-ink-primary">
                          {m.display_value}
                          {m.currency ? ` (${m.currency})` : ""}
                        </td>
                        <td className="py-2.5 pr-3 font-mono text-ink-muted">
                          {m.reporting_period ?? "—"}
                        </td>
                        <td className="py-2.5 pr-3">
                          <Badge tone={m.value_basis === "actual" ? "success" : "warning"}>
                            {humanizeToken(m.value_basis)}
                          </Badge>
                        </td>
                        <td className="py-2.5 text-right font-mono text-[11px] text-accent-soft">
                          {m.evidence_id}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </Card>

        <Card flush className="lg:col-span-5">
          <div className="flex items-center justify-between gap-2 border-b border-border-subtle px-5 py-3.5">
            <h3 id="sentiment" className="text-sm font-semibold text-ink-primary">
              News Sentiment Intelligence
            </h3>
            <Badge tone="neutral">{humanizeToken(p.sentiment.recent_trend)}</Badge>
          </div>
          <div className="space-y-3 p-5">
            <SentimentBarChart data={p.sentiment.timeline} height={210} />
            <p className="text-[11px] leading-relaxed text-ink-muted">{p.sentiment.disclaimer}</p>
          </div>
        </Card>
      </div>

      <div id="findings" className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card flush>
          <div className="flex items-center justify-between border-b border-border-subtle px-5 py-3.5">
            <h3 className="text-sm font-semibold text-ink-primary">Risk Findings</h3>
            <Badge tone={p.risks.length ? "danger" : "neutral"}>{p.risks.length}</Badge>
          </div>
          <div className="p-5">
            {!p.risks.length ? (
              <p className="text-xs text-ink-muted">No evidence-backed risks in this window.</p>
            ) : (
              <ul className="space-y-2.5 text-xs">
                {p.risks.map((r) => (
                  <li
                    key={r.finding_id}
                    className="rounded-lg border border-border-subtle border-l-2 border-l-negative bg-surface-tint/60 p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-ink-primary">
                        {humanizeToken(r.category)}
                      </span>
                      <ConfidenceBadge value={r.confidence} />
                    </div>
                    <p className="mt-1 text-ink-secondary">{r.title}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>

        <Card flush>
          <div className="flex items-center justify-between border-b border-border-subtle px-5 py-3.5">
            <h3 className="text-sm font-semibold text-ink-primary">Opportunity Findings</h3>
            <Badge tone={p.opportunities.length ? "success" : "neutral"}>
              {p.opportunities.length}
            </Badge>
          </div>
          <div className="p-5">
            {!p.opportunities.length ? (
              <p className="text-xs text-ink-muted">
                No evidence-backed opportunities in this window.
              </p>
            ) : (
              <ul className="space-y-2.5 text-xs">
                {p.opportunities.map((o) => (
                  <li
                    key={o.finding_id}
                    className="rounded-lg border border-border-subtle border-l-2 border-l-accent bg-surface-tint/60 p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-ink-primary">
                        {humanizeToken(o.category)}
                      </span>
                      <ConfidenceBadge value={o.confidence} />
                    </div>
                    <p className="mt-1 text-ink-secondary">{o.title}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>

      <Card flush>
        <div className="flex items-center justify-between border-b border-border-subtle px-5 py-3.5">
          <h3 id="developments" className="text-sm font-semibold text-ink-primary">
            Recent Developments
          </h3>
          <span className="font-mono text-[11px] text-ink-muted">
            {p.recent_developments.length} item(s)
          </span>
        </div>
        <div className="px-5">
          {!p.recent_developments.length ? (
            <div className="py-5">
              <EmptyState
                title="No developments in this window"
                description="Try expanding the analysis period to inspect earlier coverage."
              />
            </div>
          ) : (
            <ul className="divide-y divide-border-subtle text-xs">
              {p.recent_developments.map((d) => (
                <li key={d.document_id} className="py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-ink-muted">
                      <strong className="text-ink-secondary">{d.publisher}</strong> ·{" "}
                      {formatDateOnly(d.published_at)}
                    </span>
                    <CompletenessBadge value={d.content_completeness} />
                  </div>
                  <Link
                    to={`/news/${d.document_id}`}
                    className="mt-1 block text-[13px] font-medium text-ink-primary hover:text-accent-soft"
                  >
                    {d.title}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Card>

      {p.contradictions.length ? (
        <Card className="space-y-2 border-l-2 border-l-caution bg-caution-muted/40">
          <h3 className="text-sm font-semibold text-ink-primary">
            Detected Contradictions &amp; Differences
          </h3>
          <ul className="list-disc space-y-1 pl-4 text-xs text-ink-secondary">
            {p.contradictions.map((c, idx) => (
              <li key={idx}>{c}</li>
            ))}
          </ul>
        </Card>
      ) : null}

      <Card>
        <div id="sources">
          <CitationsList items={p.references} />
        </div>
      </Card>

      <DisclaimerBanner text={p.disclaimer} />
    </ContentReveal>
  );
}
