import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, ExternalLink, Search } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import {
  CompletenessBadge,
  DisclaimerBanner,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { fetchNews } from "../services/newsApi";
import { formatDateTime, humanizeToken, safeExternalUrl } from "../utils/format";

export function NewsPage() {
  const [searchInput, setSearchInput] = useState("");
  const [q, setQ] = useState("");
  const [source, setSource] = useState("");
  const [completeness, setCompleteness] = useState("");
  const [publisher, setPublisher] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [page, setPage] = useState(1);

  const query = useQuery({
    queryKey: ["news", "list", { q, source, completeness, publisher, since, until, page }],
    queryFn: ({ signal }) =>
      fetchNews(
        {
          q: q || undefined,
          source: source || undefined,
          completeness: completeness || undefined,
          publisher: publisher || undefined,
          since: since ? `${since}T00:00:00Z` : undefined,
          until: until ? `${until}T23:59:59Z` : undefined,
          page,
          page_size: 15,
        },
        signal
      ),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setQ(searchInput.trim());
    setPage(1);
  };

  const resetFilters = () => {
    setSearchInput("");
    setQ("");
    setSource("");
    setCompleteness("");
    setPublisher("");
    setSince("");
    setUntil("");
    setPage(1);
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-ink-primary">Financial News Explorer</h2>
        <p className="mt-0.5 text-xs text-ink-muted">
          Filter normalized articles, announcements, and filings from{" "}
          <code className="font-mono text-[11px]">GET /api/v1/news</code>.
        </p>
      </div>

      <Card className="p-4">
        <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <label className="block lg:col-span-2">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Keyword</span>
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-ink-muted" />
              <input
                id="news-keyword"
                name="keyword"
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Headline, snippet, or publisher..."
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated py-1.5 pl-8 pr-3 text-xs text-ink-primary placeholder:text-ink-muted"
              />
            </div>
          </label>

          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Source</span>
            <select
              id="news-source"
              name="source"
              value={source}
              onChange={(e) => {
                setSource(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            >
              <option value="">All sources</option>
              <option value="gdelt">GDELT</option>
              <option value="rss">RSS</option>
              <option value="sec_edgar">SEC EDGAR</option>
            </select>
          </label>

          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Completeness</span>
            <select
              id="news-completeness"
              name="completeness"
              value={completeness}
              onChange={(e) => {
                setCompleteness(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            >
              <option value="">All access levels</option>
              <option value="metadata_only">Metadata only</option>
              <option value="snippet_only">Snippet only</option>
              <option value="permitted_full_text">Permitted full text</option>
            </select>
          </label>

          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Since</span>
            <input
              id="news-since"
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
              id="news-until"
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

          <label className="block sm:col-span-2 lg:col-span-3">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Publisher</span>
            <input
              id="news-publisher"
              name="publisher"
              type="text"
              value={publisher}
              onChange={(e) => {
                setPublisher(e.target.value);
                setPage(1);
              }}
              placeholder="e.g. Federal Reserve, SEC EDGAR"
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary placeholder:text-ink-muted"
            />
          </label>

          <div className="flex items-end gap-2 lg:col-span-3">
            <button
              type="submit"
              className="rounded-lg bg-accent px-4 py-1.5 text-xs font-semibold text-white hover:bg-accent-strong"
            >
              Search
            </button>
            <button
              type="button"
              onClick={resetFilters}
              className="rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-hover"
            >
              Reset
            </button>
          </div>
        </form>
      </Card>

      <DisclaimerBanner text="Company, event-category, and sentiment filters are not supported directly by GET /api/v1/news. Use the Companies or Events pages to inspect company-linked or event-clustered coverage. Respecting publisher licensing, full article text is shown only for permitted_full_text records." />

      {query.isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : !query.data?.items.length ? (
        <EmptyState
          title="No matching documents found"
          description="Try broadening your filters or ingesting additional sources."
        />
      ) : (
        <div className="space-y-3">
          <div className="flex items-center justify-between text-xs text-ink-muted">
            <span>
              Showing {query.data.items.length} of {query.data.total.toLocaleString("en-US")}{" "}
              document(s)
            </span>
            <span>Page {query.data.page}</span>
          </div>

          {query.data.items.map((doc) => {
            const safeHref = safeExternalUrl(doc.original_url);
            return (
              <Card key={doc.id} className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-ink-muted">
                    <span className="font-semibold text-ink-secondary">{doc.publisher}</span>
                    <span>·</span>
                    <span>{formatDateTime(doc.published_at)}</span>
                    <Badge tone="neutral">{humanizeToken(doc.source_name)}</Badge>
                    <Badge tone="neutral">{humanizeToken(doc.document_type)}</Badge>
                  </div>
                  <CompletenessBadge value={doc.content_completeness} />
                </div>

                <Link
                  to={`/news/${doc.id}`}
                  className="mt-2 block text-sm font-semibold text-ink-primary hover:text-accent-strong"
                >
                  {doc.title}
                </Link>

                {doc.content_completeness !== "metadata_only" && (doc.snippet || doc.description) ? (
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                    {doc.snippet ?? doc.description}
                  </p>
                ) : (
                  <p className="mt-1.5 text-[11px] italic text-ink-muted">
                    Metadata-only record — publisher text is not stored or reproduced.
                  </p>
                )}

                <div className="mt-3 flex flex-wrap items-center gap-4 text-[11px]">
                  <Link
                    to={`/news/${doc.id}`}
                    className="font-medium text-accent-strong hover:underline"
                  >
                    Inspect provenance
                  </Link>
                  {safeHref ? (
                    <a
                      href={safeHref}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-ink-muted hover:text-accent-strong"
                    >
                      Original source <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </a>
                  ) : null}
                </div>
              </Card>
            );
          })}

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-hover disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" /> Previous
            </button>
            <button
              type="button"
              disabled={!query.data.has_next}
              onClick={() => setPage((p) => p + 1)}
              className="inline-flex items-center gap-1 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-hover disabled:opacity-40"
            >
              Next <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
