import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, Bookmark, BookmarkCheck, FileText, Loader2 } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import {
  CompletenessBadge,
  ConfidenceBadge,
  DisclaimerBanner,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/StateViews";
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
          className="inline-flex items-center gap-1 text-xs text-accent-strong hover:underline"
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
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/companies"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-strong hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Companies
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Analysis period"
            value={period}
            onChange={(e) => setPeriod(e.target.value as ResearchPeriod)}
            className="rounded-lg border border-border-subtle bg-surface px-2.5 py-1.5 text-xs text-ink-primary"
          >
            <option value="last_24_hours">Last 24 hours</option>
            <option value="last_7_days">Last 7 days</option>
            <option value="last_30_days">Last 30 days</option>
            <option value="last_90_days">Last 90 days</option>
          </select>
          <button
            type="button"
            onClick={() =>
              saved
                ? removeCompany(p.company_id)
                : addCompany({
                    companyId: p.company_id,
                    name: p.canonical_name,
                    ticker: p.primary_ticker,
                    sector: p.sector,
                  })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-hover"
          >
            {saved ? (
              <>
                <BookmarkCheck className="h-3.5 w-3.5 text-accent" /> Saved
              </>
            ) : (
              <>
                <Bookmark className="h-3.5 w-3.5" /> Save to Watchlist
              </>
            )}
          </button>
          <button
            type="button"
            disabled={reportMutation.isPending}
            onClick={() => reportMutation.mutate()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3 py-1.5 text-xs font-semibold text-white hover:bg-accent-strong disabled:opacity-60"
          >
            {reportMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <FileText className="h-3.5 w-3.5" />
            )}
            Generate Report
          </button>
        </div>
      </div>

      {reportMutation.isError ? (
        <ErrorState error={reportMutation.error} title="Report generation failed" />
      ) : null}

      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-xl font-semibold text-ink-primary">{p.canonical_name}</h2>
          {p.primary_ticker ? <Badge tone="info">{p.primary_ticker}</Badge> : null}
          {p.exchange ? <Badge tone="neutral">{p.exchange}</Badge> : null}
          {p.sector ? <Badge tone="neutral">{p.sector}</Badge> : null}
        </div>
        <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-ink-muted">
          <span>CIK: {p.cik ?? "Unavailable"}</span>
          <span>Country: {p.country_code ?? "Unavailable"}</span>
          <span>Documents: {p.data_coverage.document_count}</span>
          <span>Distinct Publishers: {p.data_coverage.distinct_publishers}</span>
          <span>Events: {p.data_coverage.event_count}</span>
        </div>
      </Card>

      <DisclaimerBanner text={p.market_price_note} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="space-y-3">
          <h3 className="text-sm font-semibold text-ink-primary">Extracted Financial Metrics</h3>
          {!p.financial_metrics.length ? (
            <EmptyState
              title="No metrics extracted"
              description="No structured figures were found in permitted document text for this period."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border-subtle text-[11px] text-ink-muted">
                  <tr>
                    <th className="py-2 pr-2">Metric</th>
                    <th className="py-2 pr-2">Value</th>
                    <th className="py-2 pr-2">Period</th>
                    <th className="py-2 pr-2">Basis</th>
                    <th className="py-2">Evidence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle">
                  {p.financial_metrics.map((m, idx) => (
                    <tr key={`${m.metric_name}-${m.document_id}-${idx}`}>
                      <td className="py-2 pr-2 font-medium text-ink-primary">
                        {humanizeToken(m.metric_name)}
                      </td>
                      <td className="py-2 pr-2 font-mono text-ink-secondary">
                        {m.display_value}
                        {m.currency ? ` (${m.currency})` : ""}
                      </td>
                      <td className="py-2 pr-2 text-ink-muted">{m.reporting_period ?? "—"}</td>
                      <td className="py-2 pr-2">
                        <Badge tone={m.value_basis === "actual" ? "success" : "warning"}>
                          {humanizeToken(m.value_basis)}
                        </Badge>
                      </td>
                      <td className="py-2 font-mono text-[11px] text-accent-strong">
                        {m.evidence_id}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink-primary">News Sentiment Intelligence</h3>
            <Badge tone="neutral">{humanizeToken(p.sentiment.recent_trend)}</Badge>
          </div>
          <SentimentBarChart data={p.sentiment.timeline} height={210} />
          <p className="text-[11px] text-ink-muted">{p.sentiment.disclaimer}</p>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="space-y-3">
          <h3 className="text-sm font-semibold text-ink-primary">Risk Findings ({p.risks.length})</h3>
          {!p.risks.length ? (
            <p className="text-xs text-ink-muted">No evidence-backed risks in this window.</p>
          ) : (
            <ul className="space-y-2.5 text-xs">
              {p.risks.map((r) => (
                <li
                  key={r.finding_id}
                  className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-3"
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
        </Card>

        <Card className="space-y-3">
          <h3 className="text-sm font-semibold text-ink-primary">
            Opportunity Findings ({p.opportunities.length})
          </h3>
          {!p.opportunities.length ? (
            <p className="text-xs text-ink-muted">
              No evidence-backed opportunities in this window.
            </p>
          ) : (
            <ul className="space-y-2.5 text-xs">
              {p.opportunities.map((o) => (
                <li
                  key={o.finding_id}
                  className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-3"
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
        </Card>
      </div>

      <Card className="space-y-3">
        <h3 className="text-sm font-semibold text-ink-primary">
          Recent Developments ({p.recent_developments.length})
        </h3>
        {!p.recent_developments.length ? (
          <EmptyState
            title="No developments in this window"
            description="Try expanding the analysis period or ingesting more coverage."
          />
        ) : (
          <ul className="divide-y divide-border-subtle text-xs">
            {p.recent_developments.map((d) => (
              <li key={d.document_id} className="py-2.5 first:pt-0 last:pb-0">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-ink-muted">
                    {d.publisher} · {formatDateOnly(d.published_at)}
                  </span>
                  <CompletenessBadge value={d.content_completeness} />
                </div>
                <Link
                  to={`/news/${d.document_id}`}
                  className="mt-1 block font-medium text-ink-primary hover:text-accent-strong"
                >
                  {d.title}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {p.contradictions.length ? (
        <Card className="space-y-2 border-amber-500/30">
          <h3 className="text-sm font-semibold text-amber-700 dark:text-amber-300">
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
        <CitationsList items={p.references} />
      </Card>

      <DisclaimerBanner text={p.disclaimer} />
    </div>
  );
}
