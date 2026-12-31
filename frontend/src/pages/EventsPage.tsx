import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { PageHeader } from "../components/ui/PageHeader";
import { fieldLabelClass, inputClass, selectClass } from "../components/ui/FormControls";
import { EmptyState, ErrorState, LoadingSkeleton, ContentReveal } from "../components/common/StateViews";
import { fetchResearchEvents } from "../services/eventApi";
import { formatDateOnly, humanizeToken } from "../utils/format";

const EVENT_CATEGORIES = [
  "annual_filing",
  "quarterly_filing",
  "current_report",
  "earnings_announcement",
  "revenue_update",
  "profit_loss_announcement",
  "merger_acquisition",
  "product_launch",
  "product_failure",
  "executive_appointment",
  "executive_departure",
  "regulatory_investigation",
  "legal_proceeding",
  "government_policy_change",
  "interest_rate_announcement",
  "inflation_development",
  "layoffs",
  "bankruptcy",
  "debt_announcement",
  "fundraising",
  "stock_buyback",
  "dividend",
  "supply_chain_disruption",
  "geopolitical_development",
];

export function EventsPage() {
  const [eventType, setEventType] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [page, setPage] = useState(1);

  const parsedCompanyId = Number(companyId);

  const query = useQuery({
    queryKey: ["research", "events", { eventType, companyId, since, until, page }],
    queryFn: ({ signal }) =>
      fetchResearchEvents(
        {
          event_type: eventType || undefined,
          company_id:
            companyId && Number.isInteger(parsedCompanyId) && parsedCompanyId > 0
              ? parsedCompanyId
              : undefined,
          since: since ? `${since}T00:00:00Z` : undefined,
          until: until ? `${until}T23:59:59Z` : undefined,
          page,
          page_size: 15,
        },
        signal
      ),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Event Timeline"
        title="Financial Events"
        description="Clustered corporate, regulatory, and macroeconomic events detected across ingested sources."
      />

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label htmlFor="events-category" className={fieldLabelClass}>
              Category
            </label>
            <select
              id="events-category"
              name="eventType"
              value={eventType}
              onChange={(e) => {
                setEventType(e.target.value);
                setPage(1);
              }}
              className={selectClass}
            >
              <option value="">All categories</option>
              {EVENT_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {humanizeToken(cat)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="events-company-id" className={fieldLabelClass}>
              Company ID
            </label>
            <input
              id="events-company-id"
              name="companyId"
              type="number"
              min={1}
              value={companyId}
              onChange={(e) => {
                setCompanyId(e.target.value);
                setPage(1);
              }}
              placeholder="Optional numeric ID"
              className={inputClass}
            />
          </div>
          <div>
            <label htmlFor="events-since" className={fieldLabelClass}>
              Since
            </label>
            <input
              id="events-since"
              name="since"
              type="date"
              value={since}
              onChange={(e) => {
                setSince(e.target.value);
                setPage(1);
              }}
              className={inputClass}
            />
          </div>
          <div>
            <label htmlFor="events-until" className={fieldLabelClass}>
              Until
            </label>
            <input
              id="events-until"
              name="until"
              type="date"
              value={until}
              onChange={(e) => {
                setUntil(e.target.value);
                setPage(1);
              }}
              className={inputClass}
            />
          </div>
        </div>
      </Card>

      {query.isLoading ? (
        <LoadingSkeleton variant="timeline" rows={5} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : !query.data?.items.length ? (
        <EmptyState
          title="No events found"
          description="No clustered financial events match your selected filters."
        />
      ) : (
        <ContentReveal className="space-y-4">
          <Card flush className="px-5 py-6 sm:px-7">
            <ol className="relative space-y-6 border-l border-border-strong pl-6">
              {query.data.items.map((ev) => (
                <li key={ev.id} className="relative">
                  <span
                    className="absolute -left-[29px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-surface bg-accent"
                    aria-hidden="true"
                  />
                  <div className="rounded-lg border border-border-subtle bg-surface-tint/40 p-4 transition-colors hover:border-border-strong hover:bg-surface-tint">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-[11px] font-semibold text-ink-secondary">
                          {formatDateOnly(ev.event_date)}
                        </span>
                        <Badge tone="success">{humanizeToken(ev.event_type)}</Badge>
                        <Badge tone="neutral">{humanizeToken(ev.status)}</Badge>
                      </div>
                      <span className="font-mono text-[11px] text-ink-muted">
                        {ev.document_count} linked doc(s)
                      </span>
                    </div>
                    <Link
                      to={`/events/${ev.id}`}
                      className="mt-2 block text-[15px] font-semibold leading-snug text-ink-primary hover:text-accent-soft"
                    >
                      {ev.title}
                    </Link>
                    {ev.description ? (
                      <p className="mt-1 text-xs leading-relaxed text-ink-secondary">
                        {ev.description}
                      </p>
                    ) : null}
                  </div>
                </li>
              ))}
            </ol>
          </Card>

          <div className="flex items-center justify-between">
            <span className="font-mono text-xs text-ink-muted">
              Page {query.data.page} · {query.data.total.toLocaleString("en-US")} event(s)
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
                disabled={!query.data.has_next}
                onClick={() => setPage((p) => p + 1)}
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        </ContentReveal>
      )}
    </div>
  );
}
