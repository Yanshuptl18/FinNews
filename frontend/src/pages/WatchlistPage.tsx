import { Link } from "react-router-dom";
import { Trash2 } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { DisclaimerBanner, EmptyState } from "../components/common/StateViews";
import { useWatchlistContext } from "../app/appContexts";
import { formatDateOnly } from "../utils/format";

export function WatchlistPage() {
  const { items, removeCompany } = useWatchlistContext();

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-ink-primary">Anonymous Watchlist</h2>
        <p className="mt-0.5 text-xs text-ink-muted">
          Saved strictly in your browser&apos;s <code className="font-mono">localStorage</code>{" "}
          (versioned schema, zero login, zero personal data stored on the server).
        </p>
      </div>

      <DisclaimerBanner text="Real-time stock-price alerts are unavailable because FinNews uses zero-cost public sources without a verified live market-price feed." />

      {!items.length ? (
        <EmptyState
          title="Your watchlist is empty"
          description="Browse Companies and click Save to track companies directly in this browser."
          action={
            <Link
              to="/companies"
              className="rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white hover:bg-accent-strong"
            >
              Browse Companies
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => (
            <Card key={item.companyId} className="flex flex-col justify-between gap-4 p-4">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <Link
                    to={`/companies/${item.companyId}`}
                    className="text-sm font-semibold text-ink-primary hover:text-accent-soft"
                  >
                    {item.name}
                  </Link>
                  {item.ticker ? <Badge tone="info">{item.ticker}</Badge> : null}
                </div>
                <p className="mt-1 text-xs text-ink-muted">
                  {item.sector ?? "Sector unavailable"} · Added {formatDateOnly(item.addedAt)}
                </p>
              </div>
              <div className="flex items-center justify-between gap-2 border-t border-border-subtle pt-3">
                <Link
                  to={`/companies/${item.companyId}`}
                  className="text-xs font-medium text-accent-soft hover:underline"
                >
                  Open profile
                </Link>
                <button
                  type="button"
                  onClick={() => removeCompany(item.companyId)}
                  aria-label={`Remove ${item.name} from watchlist`}
                  className="inline-flex items-center gap-1 rounded-md border border-border-subtle px-2 py-1 text-[11px] text-accent-soft hover:border-accent-border hover:bg-accent-muted"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" /> Remove
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
