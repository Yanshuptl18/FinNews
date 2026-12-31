import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  Bot,
  Building2,
  CalendarClock,
  ExternalLink,
  FilePlus2,
  FileText,
  Globe2,
  Newspaper,
  RefreshCw,
} from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import {
  CompletenessBadge,
  ContentReveal,
  DisclaimerBanner,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { MagneticWrapper } from "../components/motion/MagneticWrapper";
import { ScrollReveal } from "../components/motion/ScrollReveal";
import { VelocityTilt } from "../components/motion/VelocityTilt";
import { SentimentBarChart } from "../components/charts/SentimentBarChart";
import { fetchIntelligenceStatus } from "../services/healthApi";
import { fetchNews } from "../services/newsApi";
import { fetchCompanies, fetchSentimentOverview } from "../services/companyApi";
import { fetchResearchEvents } from "../services/eventApi";
import { fetchEconomicSeries } from "../services/macroApi";
import { fetchReports } from "../services/reportsApi";
import { formatDateOnly, formatDateTime, humanizeToken, safeExternalUrl } from "../utils/format";

function HeroMetric({
  label,
  value,
  hint,
  icon: Icon,
  to,
}: {
  label: string;
  value: string;
  hint: string;
  icon: typeof Newspaper;
  to: string;
}) {
  return (
    <Link
      to={to}
      className="group flex flex-col justify-between gap-2 px-4 py-3.5 transition-colors hover:bg-chrome-surface sm:px-5"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium text-chrome-muted">{label}</span>
        <Icon
          className="h-3.5 w-3.5 text-chrome-muted transition-colors group-hover:text-[#3FF3F5]"
          aria-hidden="true"
        />
      </div>
      <div className="flex items-baseline justify-between gap-2">
        <span className="font-mono text-2xl font-semibold leading-none tracking-tight text-chrome-ink">
          {value}
        </span>
        <ArrowUpRight
          className="h-3.5 w-3.5 text-chrome-muted opacity-0 transition-opacity group-hover:text-[#3FF3F5] group-hover:opacity-100"
          aria-hidden="true"
        />
      </div>
      <span className="text-[11px] text-chrome-muted">{hint}</span>
    </Link>
  );
}

export function DashboardPage() {
  const statusQuery = useQuery({
    queryKey: ["intelligence", "status"],
    queryFn: ({ signal }) => fetchIntelligenceStatus(signal),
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
    void newsQuery.refetch();
    void eventsQuery.refetch();
    void companiesQuery.refetch();
    void econQuery.refetch();
    void reportsQuery.refetch();
    void sentimentQuery.refetch();
  };

  const countOrDash = (loading: boolean, failed: boolean, val: number | undefined) =>
    loading ? "..." : failed || val === undefined ? "-" : val.toLocaleString("en-US");

  const sentTotal = sentimentQuery.data?.total ?? 0;
  const posPct = sentTotal ? Math.round(((sentimentQuery.data?.positive ?? 0) / sentTotal) * 100) : 0;
  const neuPct = sentTotal ? Math.round(((sentimentQuery.data?.neutral ?? 0) / sentTotal) * 100) : 0;
  const negPct = sentTotal ? Math.max(0, 100 - posPct - neuPct) : 0;

  return (
    <div className="space-y-6">
      <section className="fn-lowkey-panel overflow-hidden rounded-xl border border-chrome-border text-chrome-ink shadow-card">
        <div className="flex flex-col gap-5 px-5 py-6 sm:flex-row sm:items-end sm:justify-between sm:px-6">
          <div className="max-w-2xl">
            <p className="inline-flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-[#3FF3F5]">
              <span className="h-1.5 w-1.5 rounded-full bg-[#3FF3F5]" aria-hidden="true" />
              Research Desk
            </p>
            <h2 className="mt-1.5 text-xl font-semibold tracking-tight text-chrome-ink sm:text-[24px]">
              Global Financial Intelligence Overview
            </h2>
            <p className="mt-1.5 text-[13px] leading-relaxed text-chrome-muted">
              Track regulatory filings, market developments, corporate events, and official
              macroeconomic indicators with source-backed citations.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <MagneticWrapper>
              <Link
                to="/assistant"
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-accent px-3.5 text-xs font-medium text-white hover:bg-accent-strong"
              >
                <Bot className="h-3.5 w-3.5" aria-hidden="true" />
                Ask Assistant
              </Link>
            </MagneticWrapper>
            <Link
              to="/reports"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-chrome-border bg-chrome-surface px-3.5 text-xs font-medium text-chrome-ink hover:border-[#277F78]"
            >
              <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
              New Report
            </Link>
            <Button
              variant="dark"
              size="md"
              onClick={refetchAll}
              className="px-3"
              aria-label="Refresh overview data"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Refresh</span>
            </Button>
          </div>
        </div>

        <div
          aria-label="Research coverage summary"
          className="grid grid-cols-2 divide-x divide-y divide-chrome-border border-t border-chrome-border sm:grid-cols-3 lg:grid-cols-5 lg:divide-y-0"
        >
          <HeroMetric
            label="Documents"
            value={countOrDash(
              newsQuery.isLoading,
              newsQuery.isError,
              newsQuery.data?.total ?? statusQuery.data?.documents_total
            )}
            hint="Articles & filings"
            icon={Newspaper}
            to="/news"
          />
          <HeroMetric
            label="Events"
            value={countOrDash(
              eventsQuery.isLoading,
              eventsQuery.isError,
              eventsQuery.data?.total ?? statusQuery.data?.events_total
            )}
            hint="Clustered timelines"
            icon={CalendarClock}
            to="/events"
          />
          <HeroMetric
            label="Companies"
            value={countOrDash(
              companiesQuery.isLoading,
              companiesQuery.isError,
              companiesQuery.data?.total ?? statusQuery.data?.companies_total
            )}
            hint="Tracked entities"
            icon={Building2}
            to="/companies"
          />
          <HeroMetric
            label="Macro Series"
            value={countOrDash(econQuery.isLoading, econQuery.isError, econQuery.data?.total)}
            hint="World Bank & FRED"
            icon={Globe2}
            to="/macro"
          />
          <HeroMetric
            label="Reports"
            value={countOrDash(reportsQuery.isLoading, reportsQuery.isError, reportsQuery.data?.total)}
            hint="Saved briefings"
            icon={FileText}
            to="/reports"
          />
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card flush className="lg:col-span-7">
          <div className="flex items-center justify-between gap-2 border-b border-border-subtle px-5 py-3.5">
            <div>
              <h3 className="text-sm font-semibold text-ink-primary">
                Latest Financial Developments
              </h3>
              <p className="text-[11px] text-ink-muted">Recent news, announcements, and filings</p>
            </div>
            <Link
              to="/news"
              className="inline-flex items-center gap-1 text-xs font-medium text-accent-soft hover:underline"
            >
              View wire <ArrowRight className="h-3 w-3" aria-hidden="true" />
            </Link>
          </div>
          <div className="px-5">
            {newsQuery.isLoading ? (
              <div className="py-5">
                <LoadingSkeleton variant="wire" rows={5} />
              </div>
            ) : newsQuery.isError ? (
              <div className="py-5">
                <ErrorState error={newsQuery.error} onRetry={() => void newsQuery.refetch()} />
              </div>
            ) : !newsQuery.data?.items.length ? (
              <div className="py-5">
                <EmptyState
                  title="No news records yet"
                  description="No financial news or filings are available right now."
                />
              </div>
            ) : (
              <ContentReveal>
                <ul className="divide-y divide-border-subtle">
                {newsQuery.data.items.map((doc) => {
                  const href = safeExternalUrl(doc.original_url);
                  return (
                    <li
                      key={doc.id}
                      className="group -mx-5 px-5 py-3.5 transition-colors hover:bg-surface-tint/60"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[11px] font-medium text-ink-muted">
                          <span className="font-semibold text-ink-secondary">{doc.publisher}</span>{" "}
                          · {formatDateTime(doc.published_at)}
                        </span>
                        <CompletenessBadge value={doc.content_completeness} />
                      </div>
                      <Link
                        to={`/news/${doc.id}`}
                        className="mt-1.5 block text-[14px] font-semibold leading-snug text-ink-primary group-hover:text-accent-soft"
                      >
                        {doc.title}
                      </Link>
                      {href ? (
                        <a
                          href={href}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="mt-1.5 inline-flex items-center gap-1 text-[11px] text-ink-muted hover:text-ink-primary"
                        >
                          Original source <ExternalLink className="h-3 w-3" aria-hidden="true" />
                        </a>
                      ) : null}
                      </li>
                    );
                  })}
                </ul>
              </ContentReveal>
            )}
          </div>
        </Card>

        <VelocityTilt maxTilt={2.2} className="lg:col-span-5">
          <Card flush className="flex h-full flex-col">
            <div className="flex items-center justify-between gap-2 border-b border-border-subtle px-5 py-3.5">
              <div>
                <h3 className="text-sm font-semibold text-ink-primary">Observed News Sentiment</h3>
                <p className="text-[11px] text-ink-muted">Aggregate tone across analyzed documents</p>
              </div>
              <Badge tone="neutral">Descriptive</Badge>
            </div>
            <div className="flex-1 p-5">
              {sentimentQuery.isLoading ? (
                <LoadingSkeleton variant="chart" />
              ) : sentimentQuery.isError ? (
                <ErrorState
                  error={sentimentQuery.error}
                  onRetry={() => void sentimentQuery.refetch()}
                />
              ) : !sentimentQuery.data || sentimentQuery.data.total === 0 ? (
                <EmptyState
                  title="No sentiment data"
                  description="No sentiment records are available yet."
                />
              ) : (
                <ContentReveal className="space-y-5">
                <div className="space-y-2">
                  <div className="flex h-2 w-full overflow-hidden rounded-full bg-surface-tint">
                    <div
                      className="bg-[var(--fn-chart-positive)] transition-all"
                      style={{ width: `${posPct}%` }}
                      title={`Positive: ${posPct}%`}
                    />
                    <div
                      className="bg-[var(--fn-chart-neutral)] transition-all"
                      style={{ width: `${neuPct}%` }}
                      title={`Neutral: ${neuPct}%`}
                    />
                    <div
                      className="bg-[var(--fn-chart-negative)] transition-all"
                      style={{ width: `${negPct}%` }}
                      title={`Negative: ${negPct}%`}
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-2 pt-1 text-xs">
                    <div>
                      <p className="flex items-center gap-1.5 text-[11px] text-ink-muted">
                        <span className="h-2 w-2 rounded-sm bg-[var(--fn-chart-positive)]" />
                        Positive
                      </p>
                      <p className="mt-0.5 font-mono text-base font-semibold text-ink-primary">
                        {sentimentQuery.data.positive}{" "}
                        <span className="text-[11px] font-normal text-ink-muted">{posPct}%</span>
                      </p>
                    </div>
                    <div>
                      <p className="flex items-center gap-1.5 text-[11px] text-ink-muted">
                        <span className="h-2 w-2 rounded-sm bg-[var(--fn-chart-neutral)]" />
                        Neutral
                      </p>
                      <p className="mt-0.5 font-mono text-base font-semibold text-ink-primary">
                        {sentimentQuery.data.neutral}{" "}
                        <span className="text-[11px] font-normal text-ink-muted">{neuPct}%</span>
                      </p>
                    </div>
                    <div>
                      <p className="flex items-center gap-1.5 text-[11px] text-ink-muted">
                        <span className="h-2 w-2 rounded-sm bg-[var(--fn-chart-negative)]" />
                        Negative
                      </p>
                      <p className="mt-0.5 font-mono text-base font-semibold text-ink-primary">
                        {sentimentQuery.data.negative}{" "}
                        <span className="text-[11px] font-normal text-ink-muted">{negPct}%</span>
                      </p>
                    </div>
                  </div>
                </div>

                <SentimentBarChart data={sentimentQuery.data.timeline} height={210} />

                <p className="text-[11px] leading-relaxed text-ink-muted">
                  {sentimentQuery.data.disclaimer}
                </p>
                </ContentReveal>
              )}
            </div>
          </Card>
        </VelocityTilt>
      </div>

      <ScrollReveal>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card flush>
          <div className="flex items-center justify-between gap-2 border-b border-border-subtle px-5 py-3.5">
            <h3 className="text-sm font-semibold text-ink-primary">Important Events</h3>
            <Link to="/events" className="text-xs font-medium text-accent-soft hover:underline">
              All events
            </Link>
          </div>
          <div className="p-5">
            {eventsQuery.isLoading ? (
              <LoadingSkeleton variant="timeline" rows={3} />
            ) : eventsQuery.isError ? (
              <ErrorState error={eventsQuery.error} onRetry={() => void eventsQuery.refetch()} />
            ) : !eventsQuery.data?.items.length ? (
              <EmptyState
                title="No clustered events"
                description="No financial events have been detected yet."
              />
            ) : (
              <ContentReveal>
                <ol className="relative space-y-4 border-l border-border-subtle pl-4 text-xs">
                {eventsQuery.data.items.map((ev) => (
                  <li key={ev.id} className="relative">
                    <span
                      className="absolute -left-[21px] top-1 h-2 w-2 rounded-full border-2 border-surface bg-accent"
                      aria-hidden="true"
                    />
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-medium text-ink-muted">
                        {humanizeToken(ev.event_type)}
                      </span>
                      <span className="font-mono text-[10px] text-ink-muted">
                        {formatDateOnly(ev.event_date)}
                      </span>
                    </div>
                    <Link
                      to={`/events/${ev.id}`}
                      className="mt-0.5 block text-[13px] font-medium leading-snug text-ink-primary hover:text-accent-soft"
                    >
                      {ev.title}
                    </Link>
                  </li>
                ))}
                </ol>
              </ContentReveal>
            )}
          </div>
        </Card>

        <Card flush>
          <div className="flex items-center justify-between gap-2 border-b border-border-subtle px-5 py-3.5">
            <h3 className="text-sm font-semibold text-ink-primary">Macroeconomic Series</h3>
            <Link to="/macro" className="text-xs font-medium text-accent-soft hover:underline">
              Open explorer
            </Link>
          </div>
          <div className="px-5">
            {econQuery.isLoading ? (
              <div className="py-5">
                <LoadingSkeleton rows={3} />
              </div>
            ) : econQuery.isError ? (
              <div className="py-5">
                <ErrorState error={econQuery.error} onRetry={() => void econQuery.refetch()} />
              </div>
            ) : !econQuery.data?.items.length ? (
              <div className="py-5">
                <EmptyState
                  title="No economic series"
                  description="World Bank and FRED series appear here once available."
                />
              </div>
            ) : (
              <ul className="divide-y divide-border-subtle text-xs">
                {econQuery.data.items.map((s) => (
                  <li key={s.id} className="py-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-semibold text-accent-soft">
                        {s.series_code}
                      </span>
                      <span className="text-[10px] font-medium uppercase tracking-wider text-ink-muted">
                        {s.country_code || "GLOBAL"}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-1 font-medium text-ink-primary">{s.name}</p>
                    <p className="mt-0.5 text-[11px] text-ink-muted">
                      {humanizeToken(s.source_name)} · Updated {formatDateOnly(s.updated_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>

        <Card flush>
          <div className="flex items-center justify-between gap-2 border-b border-border-subtle px-5 py-3.5">
            <h3 className="text-sm font-semibold text-ink-primary">Recent Reports</h3>
            <Link to="/reports" className="text-xs font-medium text-accent-soft hover:underline">
              Library
            </Link>
          </div>
          <div className="p-5">
            {reportsQuery.isLoading ? (
              <LoadingSkeleton rows={3} />
            ) : reportsQuery.isError ? (
              <ErrorState error={reportsQuery.error} onRetry={() => void reportsQuery.refetch()} />
            ) : !reportsQuery.data?.items.length ? (
              <EmptyState
                title="No reports saved yet"
                description="Generate a structured research report for any company, event, macro series, or sector."
                action={
                  <Link
                    to="/reports"
                    className="inline-flex h-8 items-center rounded-lg bg-accent px-3 text-xs font-medium text-white hover:bg-accent-strong"
                  >
                    Create Report
                  </Link>
                }
              />
            ) : (
              <ul className="space-y-3 text-xs">
                {reportsQuery.data.items.map((rep) => (
                  <li
                    key={rep.report_uid}
                    className="rounded-lg border border-border-subtle bg-surface-tint/60 p-3 transition-colors hover:border-border-strong"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <Badge tone="neutral">{humanizeToken(rep.report_type)}</Badge>
                      <span className="font-mono text-[10px] text-ink-muted">
                        {formatDateOnly(rep.generated_at)}
                      </span>
                    </div>
                    <Link
                      to={`/reports/${rep.report_uid}`}
                      className="mt-1.5 block text-[13px] font-medium leading-snug text-ink-primary hover:text-accent-soft"
                    >
                      {rep.title}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>
      </ScrollReveal>

      <ScrollReveal delayMs={60}>
        <section
          aria-label="Research workflow"
          className="fn-lowkey-panel grid grid-cols-1 divide-y divide-chrome-border overflow-hidden rounded-xl border border-chrome-border text-chrome-ink md:grid-cols-3 md:divide-x md:divide-y-0"
        >
          {[
            {
              step: "01",
              title: "Retrieve Evidence",
              detail: "Search filings, market wire, and economic series.",
              to: "/news",
              cta: "Explore news",
            },
            {
              step: "02",
              title: "Verify & Analyze",
              detail: "Run grounded research with coverage checks.",
              to: "/assistant",
              cta: "Open assistant",
            },
            {
              step: "03",
              title: "Save Cited Briefings",
              detail: "Compile printable reports linked to publishers.",
              to: "/reports",
              cta: "View reports",
            },
          ].map((item) => (
            <Link
              key={item.step}
              to={item.to}
              className="group flex flex-col justify-between gap-3 p-5 transition-colors hover:bg-chrome-surface"
            >
              <div>
                <span className="font-mono text-[11px] font-semibold text-[#3FF3F5]">
                  {item.step}
                </span>
                <h3 className="mt-1.5 text-sm font-semibold text-chrome-ink">{item.title}</h3>
                <p className="mt-1 text-xs text-chrome-muted">{item.detail}</p>
              </div>
              <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#3FF3F5]">
                {item.cta}
                <ArrowRight
                  className="h-3 w-3 transition-transform group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </span>
            </Link>
          ))}
        </section>
      </ScrollReveal>

      <DisclaimerBanner text="FinNews presents observed news, filings, and official economic series. Macroeconomic indicators are not live market prices, and news sentiment does not predict stock returns." />
    </div>
  );
}
