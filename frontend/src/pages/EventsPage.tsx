import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/common/StateViews";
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
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-ink-primary">Event Intelligence</h2>
        <p className="mt-0.5 text-xs text-ink-muted">
          Clustered financial events detected across ingested news and filings.
        </p>
      </div>

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Category</span>
            <select
              id="events-category"
              name="eventType"
              value={eventType}
              onChange={(e) => {
                setEventType(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            >
              <option value="">All categories</option>
              {EVENT_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {humanizeToken(cat)}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Company ID</span>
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
              placeholder="Optional ID"
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Since</span>
            <input
              id="events-since"
              name="since"
              type="date"
              value={since}
              onChange={(e) => {
                setSince(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Until</span>
            <input
              id="events-until"
              name="until"
              type="date"
              value={until}
              onChange={(e) => {
                setUntil(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            />
          </label>
        </div>
      </Card>

      {query.isLoading ? (
        <LoadingSkeleton rows={5} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : !query.data?.items.length ? (
        <EmptyState
          title="No events found"
          description="No clustered financial events match your filters."
        />
      ) : (
        <div className="space-y-3">
          {query.data.items.map((ev) => (
            <Card key={ev.id} className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="info">{humanizeToken(ev.event_type)}</Badge>
                  <Badge tone="neutral">{humanizeToken(ev.status)}</Badge>
                  <span className="text-[11px] text-ink-muted">
                    {formatDateOnly(ev.event_date)}
                  </span>
                </div>
                <span className="font-mono text-[11px] text-ink-muted">
                  {ev.document_count} linked doc(s)
                </span>
              </div>
              <Link
                to={`/events/${ev.id}`}
                className="mt-2 block text-sm font-semibold text-ink-primary hover:text-accent-strong"
              >
                {ev.title}
              </Link>
              {ev.description ? (
                <p className="mt-1 text-xs text-ink-secondary">{ev.description}</p>
              ) : null}
            </Card>
          ))}

          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs hover:bg-surface-hover disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" /> Prev
            </button>
            <button
              type="button"
              disabled={!query.data.has_next}
              onClick={() => setPage((p) => p + 1)}
              className="inline-flex items-center gap-1 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs hover:bg-surface-hover disabled:opacity-40"
            >
              Next <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
