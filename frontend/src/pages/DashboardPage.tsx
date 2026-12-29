import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Building2,
  CalendarClock,
  ExternalLink,
  FileText,
  Globe2,
  Newspaper,
  RefreshCw,
} from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { ManualRefreshCard } from "../components/dashboard/ManualRefreshCard";
import { SourceCoveragePanel } from "../components/dashboard/SourceCoveragePanel";
import {
  CompletenessBadge,
  DisclaimerBanner,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { SentimentBarChart } from "../components/charts/SentimentBarChart";
import { fetchIntelligenceStatus, fetchSourcesHealth } from "../services/healthApi";
import { fetchNews } from "../services/newsApi";
import { fetchCompanies, fetchSentimentOverview } from "../services/companyApi";
import { fetchResearchEvents } from "../services/eventApi";
import { fetchEconomicSeries } from "../services/macroApi";
import { fetchReports } from "../services/reportsApi";
import { formatDateOnly, formatDateTime, humanizeToken, safeExternalUrl } from "../utils/format";

function MetricTile({
  label,
  value,
  icon: Icon,
  hint,
}: {
  label: string;
  value: string;
  icon: typeof Newspaper;
  hint: string;
}) {
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-2">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
          {label}
        </p>
        <Icon className="h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
      </div>
      <p className="mt-2 font-mono text-2xl font-semibold text-ink-primary">{value}</p>
      <p className="mt-1 text-[11px] text-ink-muted">{hint}</p>
    </Card>
  );
}

export function DashboardPage() {
  const statusQuery = useQuery({
    queryKey: ["intelligence", "status"],
    queryFn: ({ signal }) => fetchIntelligenceStatus(signal),
    retry: 0,
  });
  const sourcesQuery = useQuery({
    queryKey: ["sources", "health"],
    queryFn: ({ signal }) => fetchSourcesHealth(signal),
    retry: 0,
  });
  const newsQuery = useQuery({
    queryKey: ["news", "dashboard"],
    queryFn: ({ signal }) => fetchNews({ page: 1, page_size: 6 }, signal),
    retry: 0,
  });
  const eventsQuery = useQuery({
    queryKey: ["events", "dashboard"],
    queryFn: ({ signal }) => fetchResearchEvents({ page: 1, page_size: 5 }, signal),
    retry: 0,
  });
  const companiesQuery = useQuery({
    queryKey: ["companies", "dashboard"],
    queryFn: ({ signal }) => fetchCompanies({ sort: "updated", page: 1, page_size: 5 }, signal),
    retry: 0,
  });
  const econQuery = useQuery({
    queryKey: ["economics", "dashboard"],
    queryFn: ({ signal }) => fetchEconomicSeries({ page: 1, page_size: 5 }, signal),
    retry: 0,
  });
  const reportsQuery = useQuery({
    queryKey: ["reports", "dashboard"],
    queryFn: ({ signal }) => fetchReports({ page: 1, page_size: 4 }, signal),
    retry: 0,
  });
  const sentimentQuery = useQuery({
    queryKey: ["sentiment", "overview"],
    queryFn: ({ signal }) => fetchSentimentOverview(signal),
    retry: 0,
  });

  const refetchAll = () => {
    void statusQuery.refetch();
    void sourcesQuery.refetch();
    void newsQuery.refetch();
    void eventsQuery.refetch();
    void companiesQuery.refetch();
    void econQuery.refetch();
    void reportsQuery.refetch();
    void sentimentQuery.refetch();
  };

  const countOrDash = (loading: boolean, failed: boolean, val: number | undefined) =>
    loading ? "…" : failed || val === undefined ? "—" : val.toLocaleString("en-US");

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-ink-primary">
            Global Financial Intelligence Overview
          </h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Live data sourced exclusively from FinNews backend APIs. Zero fabricated figures.
          </p>
        </div>
        <button
          type="button"
          onClick={refetchAll}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-hover hover:text-ink-primary"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Refresh
        </button>
      </div>

      <ManualRefreshCard onCompleted={refetchAll} />

      <section
        aria-label="Platform coverage statistics"
        className="grid grid-cols-2 gap-3 lg:grid-cols-6"
      >
        <MetricTile
          label="Documents"
          value={countOrDash(
            newsQuery.isLoading,
            newsQuery.isError,
            newsQuery.data?.total ?? statusQuery.data?.documents_total
          )}
          icon={Newspaper}
          hint="Ingested records"
        />
        <MetricTile
          label="Events"
          value={countOrDash(
            eventsQuery.isLoading,
            eventsQuery.isError,
            eventsQuery.data?.total ?? statusQuery.data?.events_total
          )}
          icon={CalendarClock}
          hint="Clustered events"
        />
        <MetricTile
          label="Companies"
          value={countOrDash(
            companiesQuery.isLoading,
            companiesQuery.isError,
            companiesQuery.data?.total ?? statusQuery.data?.companies_total
          )}
          icon={Building2}
          hint="Canonical entities"
        />
        <MetricTile
          label="Macro Series"
          value={countOrDash(econQuery.isLoading, econQuery.isError, econQuery.data?.total)}
          icon={Globe2}
          hint="World Bank & FRED"
        />
        <MetricTile
          label="Reports"
          value={countOrDash(reportsQuery.isLoading, reportsQuery.isError, reportsQuery.data?.total)}
          icon={FileText}
          hint="Saved JSON reports"
        />
        <MetricTile
          label="Sources Ready"
          value={
            sourcesQuery.isLoading
              ? "…"
              : sourcesQuery.isError || !sourcesQuery.data
                ? "—"
                : `${sourcesQuery.data.configured_sources}/${sourcesQuery.data.total_sources}`
          }
          icon={Activity}
          hint="Configured providers"
        />
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-4 flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink-primary">Latest Financial Developments</h3>
            <Link to="/news" className="text-xs font-medium text-accent-strong hover:underline">
              Explore all
            </Link>
          </div>
          {newsQuery.isLoading ? (
            <LoadingSkeleton rows={4} />
          ) : newsQuery.isError ? (
            <ErrorState error={newsQuery.error} onRetry={() => void newsQuery.refetch()} />
          ) : !newsQuery.data?.items.length ? (
            <EmptyState
              title="No ingested news records yet"
              description="Run the Phase 2 ingestion CLI or configure a live PostgreSQL database to populate financial news."
            />
          ) : (
            <ul className="divide-y divide-border-subtle">
              {newsQuery.data.items.map((doc) => {
                const href = safeExternalUrl(doc.original_url);
                return (
                  <li key={doc.id} className="py-3 first:pt-0 last:pb-0">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11px] font-medium text-ink-muted">
                        {doc.publisher} · {formatDateTime(doc.published_at)}
                      </span>
                      <CompletenessBadge value={doc.content_completeness} />
                    </div>
                    <Link
                      to={`/news/${doc.id}`}
                      className="mt-1 block text-sm font-medium text-ink-primary hover:text-accent-strong"
                    >
                      {doc.title}
                    </Link>
                    {href ? (
                      <a
                        href={href}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-1 inline-flex items-center gap-1 text-[11px] text-ink-muted hover:text-accent-strong"
                      >
                        Original source <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </a>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <Card>
          <div className="mb-4 flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink-primary">Observed News Sentiment</h3>
            <Badge tone="neutral">Not price prediction</Badge>
          </div>
          {sentimentQuery.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : sentimentQuery.isError ? (
            <ErrorState
              error={sentimentQuery.error}
              onRetry={() => void sentimentQuery.refetch()}
            />
          ) : !sentimentQuery.data || sentimentQuery.data.total === 0 ? (
            <EmptyState
              title="No sentiment data"
              description="Run Phase 3 intelligence processing to populate document sentiment."
            />
          ) : (
            <div className="space-y-3">
              <SentimentBarChart data={sentimentQuery.data.timeline} height={210} />
              <div className="grid grid-cols-3 gap-2 text-center text-xs">
                <div className="rounded-lg bg-surface-elevated p-2">
                  <p className="text-ink-muted">Positive</p>
                  <p className="font-mono font-semibold text-emerald-500">
                    {sentimentQuery.data.positive}
                  </p>
                </div>
                <div className="rounded-lg bg-surface-elevated p-2">
                  <p className="text-ink-muted">Neutral</p>
                  <p className="font-mono font-semibold text-ink-secondary">
                    {sentimentQuery.data.neutral}
                  </p>
                </div>
                <div className="rounded-lg bg-surface-elevated p-2">
                  <p className="text-ink-muted">Negative</p>
                  <p className="font-mono font-semibold text-rose-500">
                    {sentimentQuery.data.negative}
                  </p>
                </div>
              </div>
              <p className="text-[11px] text-ink-muted">{sentimentQuery.data.disclaimer}</p>
            </div>
          )}
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card>
          <div className="mb-3 flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink-primary">Important Events</h3>
            <Link to="/events" className="text-xs font-medium text-accent-strong hover:underline">
              View all
            </Link>
          </div>
          {eventsQuery.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : eventsQuery.isError ? (
            <ErrorState error={eventsQuery.error} onRetry={() => void eventsQuery.refetch()} />
          ) : !eventsQuery.data?.items.length ? (
            <EmptyState
              title="No clustered events"
              description="No financial events have been detected yet."
            />
          ) : (
            <ul className="space-y-2.5 text-xs">
              {eventsQuery.data.items.map((ev) => (
                <li
                  key={ev.id}
                  className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone="info">{humanizeToken(ev.event_type)}</Badge>
                    <span className="text-[11px] text-ink-muted">
                      {formatDateOnly(ev.event_date)}
                    </span>
                  </div>
                  <Link
                    to={`/events/${ev.id}`}
                    className="mt-1.5 block font-medium text-ink-primary hover:text-accent-strong"
                  >
                    {ev.title}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <div className="mb-3 flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink-primary">Macroeconomic Series</h3>
            <Link to="/macro" className="text-xs font-medium text-accent-strong hover:underline">
              Analyze
            </Link>
          </div>
          {econQuery.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : econQuery.isError ? (
            <ErrorState error={econQuery.error} onRetry={() => void econQuery.refetch()} />
          ) : !econQuery.data?.items.length ? (
            <EmptyState
              title="No economic series"
              description="World Bank and FRED series appear here once ingested. Macro indicators are not live market prices."
            />
          ) : (
            <ul className="space-y-2.5 text-xs">
              {econQuery.data.items.map((s) => (
                <li
                  key={s.id}
                  className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[11px] font-semibold text-accent-strong">
                      {s.series_code}
                    </span>
                    <span className="text-[11px] text-ink-muted">
                      {s.source_name} · {s.country_code || "GLOBAL"}
                    </span>
                  </div>
                  <p className="mt-1 font-medium text-ink-primary">{s.name}</p>
                  <p className="mt-0.5 text-[11px] text-ink-muted">
                    Updated {formatDateOnly(s.updated_at)}
                    {s.unit ? ` · ${s.unit}` : ""}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <div className="mb-3 flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink-primary">Recent Research Reports</h3>
            <Link to="/reports" className="text-xs font-medium text-accent-strong hover:underline">
              Manage
            </Link>
          </div>
          {reportsQuery.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : reportsQuery.isError ? (
            <ErrorState error={reportsQuery.error} onRetry={() => void reportsQuery.refetch()} />
          ) : !reportsQuery.data?.items.length ? (
            <EmptyState
              title="No reports saved yet"
              description="Generate a structured JSON research report from any company, event, macro series, or sector."
            />
          ) : (
            <ul className="space-y-2.5 text-xs">
              {reportsQuery.data.items.map((rep) => (
                <li
                  key={rep.report_uid}
                  className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone="neutral">{humanizeToken(rep.report_type)}</Badge>
                    <span className="text-[11px] text-ink-muted">
                      {formatDateOnly(rep.generated_at)}
                    </span>
                  </div>
                  <Link
                    to={`/reports/${rep.report_uid}`}
                    className="mt-1.5 block font-medium text-ink-primary hover:text-accent-strong"
                  >
                    {rep.title}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <SourceCoveragePanel />

      <DisclaimerBanner text="FinNews presents observed news, filings, and economic series stored in PostgreSQL. Macroeconomic indicators are not live market prices, and news sentiment does not predict stock returns." />
    </div>
  );
}
