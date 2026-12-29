import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bookmark, BookmarkCheck, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import { fetchCompanies } from "../services/companyApi";
import { useWatchlistContext } from "../app/appContexts";

export function CompaniesPage() {
  const [searchInput, setSearchInput] = useState("");
  const [q, setQ] = useState("");
  const [sector, setSector] = useState("");
  const [page, setPage] = useState(1);
  const { isSaved, addCompany, removeCompany } = useWatchlistContext();

  const query = useQuery({
    queryKey: ["companies", "list", { q, sector, page }],
    queryFn: ({ signal }) =>
      fetchCompanies(
        { q: q || undefined, sector: sector || undefined, page, page_size: 20 },
        signal
      ),
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setQ(searchInput.trim());
    setPage(1);
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-ink-primary">Company Intelligence Directory</h2>
        <p className="mt-0.5 text-xs text-ink-muted">
          Canonical company records resolved from SEC EDGAR and public disclosures.
        </p>
      </div>

      <Card className="p-4">
        <form onSubmit={onSubmit} className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <label className="block sm:col-span-2">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">
              Company name, ticker, or CIK
            </span>
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-ink-muted" />
              <input
                id="companies-search"
                name="search"
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search by name, ticker, or CIK..."
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated py-1.5 pl-8 pr-3 text-xs text-ink-primary placeholder:text-ink-muted"
              />
            </div>
          </label>
          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Sector</span>
            <input
              id="companies-sector"
              name="sector"
              type="text"
              value={sector}
              onChange={(e) => {
                setSector(e.target.value);
                setPage(1);
              }}
              placeholder="e.g. Technology"
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary placeholder:text-ink-muted"
            />
          </label>
          <div className="flex items-end">
            <button
              type="submit"
              className="w-full rounded-lg bg-accent px-4 py-1.5 text-xs font-semibold text-white hover:bg-accent-strong"
            >
              Search
            </button>
          </div>
        </form>
      </Card>

      {query.isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : !query.data?.items.length ? (
        <EmptyState
          title="No companies matched"
          description="No canonical company records matched your query. FinNews never generates placeholder companies."
        />
      ) : (
        <Card className="overflow-hidden p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border-subtle bg-surface-elevated text-[11px] uppercase tracking-wider text-ink-muted">
                <tr>
                  <th className="px-4 py-3">Company</th>
                  <th className="px-4 py-3">Ticker</th>
                  <th className="px-4 py-3">Sector</th>
                  <th className="px-4 py-3">CIK</th>
                  <th className="px-4 py-3 text-right">Watchlist</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {query.data.items.map((company) => {
                  const saved = isSaved(company.id);
                  return (
                    <tr key={company.id} className="hover:bg-surface-hover/60">
                      <td className="px-4 py-3 font-medium">
                        <Link
                          to={`/companies/${company.id}`}
                          className="text-ink-primary hover:text-accent-strong"
                        >
                          {company.canonical_name}
                        </Link>
                      </td>
                      <td className="px-4 py-3 font-mono text-ink-secondary">
                        {company.primary_ticker ? (
                          <Badge tone="info">{company.primary_ticker}</Badge>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="px-4 py-3 text-ink-secondary">{company.sector ?? "—"}</td>
                      <td className="px-4 py-3 font-mono text-ink-muted">{company.cik ?? "—"}</td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() =>
                            saved
                              ? removeCompany(company.id)
                              : addCompany({
                                  companyId: company.id,
                                  name: company.canonical_name,
                                  ticker: company.primary_ticker,
                                  sector: company.sector,
                                })
                          }
                          aria-label={
                            saved
                              ? `Remove ${company.canonical_name} from watchlist`
                              : `Add ${company.canonical_name} to watchlist`
                          }
                          className="inline-flex items-center gap-1 rounded-md border border-border-subtle bg-surface-elevated px-2 py-1 text-[11px] font-medium text-ink-secondary hover:bg-surface-hover"
                        >
                          {saved ? (
                            <>
                              <BookmarkCheck className="h-3.5 w-3.5 text-accent" /> Saved
                            </>
                          ) : (
                            <>
                              <Bookmark className="h-3.5 w-3.5" /> Save
                            </>
                          )}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-border-subtle px-4 py-3 text-xs text-ink-muted">
            <span>
              Total {query.data.total.toLocaleString("en-US")} · Page {query.data.page}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 rounded border border-border-subtle px-2.5 py-1 hover:bg-surface-hover disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={!query.data.has_next}
                onClick={() => setPage((p) => p + 1)}
                className="inline-flex items-center gap-1 rounded border border-border-subtle px-2.5 py-1 hover:bg-surface-hover disabled:opacity-40"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
