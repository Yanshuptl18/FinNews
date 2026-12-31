import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bookmark, BookmarkCheck, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { PageHeader } from "../components/ui/PageHeader";
import { fieldLabelClass, inputClass } from "../components/ui/FormControls";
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
    <div className="space-y-6">
      <PageHeader
        eyebrow="Entity Directory"
        title="Company Intelligence Directory"
        description="Canonical company records resolved from SEC EDGAR filings and official public disclosures."
      />

      <Card className="p-4">
        <form onSubmit={onSubmit} className="grid grid-cols-1 gap-3 sm:grid-cols-12">
          <div className="sm:col-span-6">
            <label htmlFor="companies-search" className={fieldLabelClass}>
              Company name, ticker, or CIK
            </label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted" />
              <input
                id="companies-search"
                name="search"
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search e.g. Microsoft, MSFT, or CIK..."
                className={`${inputClass} pl-9`}
              />
            </div>
          </div>
          <div className="sm:col-span-4">
            <label htmlFor="companies-sector" className={fieldLabelClass}>
              Sector
            </label>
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
              className={inputClass}
            />
          </div>
          <div className="flex items-end sm:col-span-2">
            <Button type="submit" className="w-full">
              Search
            </Button>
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
          description="No canonical company records matched your query. Try clearing your filter or searching another name."
        />
      ) : (
        <Card flush className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border-subtle bg-surface-tint text-[11px] uppercase tracking-wider text-ink-muted">
                <tr>
                  <th className="px-5 py-3">Company</th>
                  <th className="px-4 py-3">Ticker</th>
                  <th className="px-4 py-3">Exchange</th>
                  <th className="px-4 py-3">Sector</th>
                  <th className="px-4 py-3">CIK</th>
                  <th className="px-5 py-3 text-right">Watchlist</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {query.data.items.map((company) => {
                  const saved = isSaved(company.id);
                  return (
                    <tr
                      key={company.id}
                      className="transition-colors hover:bg-surface-tint/60"
                    >
                      <td className="px-5 py-3.5">
                        <Link
                          to={`/companies/${company.id}`}
                          className="text-[13px] font-semibold text-ink-primary hover:text-accent-soft"
                        >
                          {company.canonical_name}
                        </Link>
                      </td>
                      <td className="px-4 py-3.5 font-mono">
                        {company.primary_ticker ? (
                          <Badge tone="success">{company.primary_ticker}</Badge>
                        ) : (
                          <span className="text-ink-muted">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3.5 text-ink-muted">{company.exchange ?? "—"}</td>
                      <td className="px-4 py-3.5 text-ink-secondary">
                        {company.sector ?? "—"}
                      </td>
                      <td className="px-4 py-3.5 font-mono text-ink-muted">
                        {company.cik ?? "—"}
                      </td>
                      <td className="px-5 py-3.5 text-right">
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
                          className={`inline-flex h-7 items-center gap-1.5 rounded-md border px-2.5 text-[11px] font-medium transition-colors ${
                            saved
                              ? "border-accent-border bg-accent-muted text-accent-soft"
                              : "border-border-subtle bg-surface text-ink-secondary hover:border-border-strong hover:text-ink-primary"
                          }`}
                        >
                          {saved ? (
                            <>
                              <BookmarkCheck className="h-3.5 w-3.5" aria-hidden="true" /> Saved
                            </>
                          ) : (
                            <>
                              <Bookmark className="h-3.5 w-3.5" aria-hidden="true" /> Save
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
          <div className="flex items-center justify-between border-t border-border-subtle bg-surface-tint/40 px-5 py-3 text-xs text-ink-muted">
            <span>
              Total{" "}
              <strong className="font-mono text-ink-primary">
                {query.data.total.toLocaleString("en-US")}
              </strong>{" "}
              companies · Page {query.data.page}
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
        </Card>
      )}
    </div>
  );
}
