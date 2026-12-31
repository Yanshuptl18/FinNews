import { Link } from "react-router-dom";
import { ArrowRight, Trash2 } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { PageHeader } from "../components/ui/PageHeader";
import { DisclaimerBanner, EmptyState } from "../components/common/StateViews";
import { useWatchlistContext } from "../app/appContexts";
import { formatDateOnly } from "../utils/format";

export function WatchlistPage() {
  const { items, removeCompany } = useWatchlistContext();

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Saved Companies"
        title="Watchlist"
        description="Companies saved directly in your browser. No account required and no personal data leaves your device."
        actions={
          <Link
            to="/companies"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3.5 text-xs font-medium text-ink-primary shadow-card hover:bg-surface-tint"
          >
            Add Companies
          </Link>
        }
      />

      {!items.length ? (
        <EmptyState
          title="Your watchlist is empty"
          description="Browse the Companies directory and click Save to keep your favorite issuers here."
          action={
            <Link
              to="/companies"
              className="inline-flex h-9 items-center rounded-lg bg-accent px-4 text-xs font-medium text-white hover:bg-accent-strong"
            >
              Browse Companies
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => (
            <Card
              key={item.companyId}
              className="flex flex-col justify-between gap-4 border-l-2 border-l-accent p-5 transition-colors hover:border-border-strong"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <Link
                    to={`/companies/${item.companyId}`}
                    className="text-[15px] font-semibold text-ink-primary hover:text-accent-soft"
                  >
                    {item.name}
                  </Link>
                  {item.ticker ? <Badge tone="success">{item.ticker}</Badge> : null}
                </div>
                <p className="mt-1.5 text-xs text-ink-muted">
                  {item.sector ?? "Sector unavailable"} · Added {formatDateOnly(item.addedAt)}
                </p>
              </div>
              <div className="flex items-center justify-between gap-2 border-t border-border-subtle pt-3">
                <Link
                  to={`/companies/${item.companyId}`}
                  className="inline-flex items-center gap-1 text-xs font-medium text-accent-soft hover:underline"
                >
                  Open profile <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </Link>
                <button
                  type="button"
                  onClick={() => removeCompany(item.companyId)}
                  aria-label={`Remove ${item.name} from watchlist`}
                  className="inline-flex h-7 items-center gap-1 rounded-md border border-border-subtle bg-surface px-2.5 text-[11px] font-medium text-ink-muted hover:border-negative-border hover:bg-negative-muted hover:text-negative-soft"
                >
                  <Trash2 className="h-3 w-3" aria-hidden="true" /> Remove
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}

      <DisclaimerBanner text="Real-time stock-price alerts are unavailable because FinNews relies on free public sources without a live market-price feed." />
    </div>
  );
}
