import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { PageHeader } from "../components/ui/PageHeader";
import { fieldLabelClass, inputClass, selectClass } from "../components/ui/FormControls";
import {
  CompletenessBadge,
  ContentReveal,
  DisclaimerBanner,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { SlidingTabs } from "../components/motion/SlidingTabs";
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
  const [showAdvanced, setShowAdvanced] = useState(false);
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

  const activeAdvancedCount = [publisher, since, until].filter(Boolean).length;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Market Wire"
        title="Financial News Explorer"
        description="Search and inspect financial articles, company announcements, and official regulatory filings."
      />

      <Card className="p-4">
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
            <div className="md:col-span-5">
              <label htmlFor="news-keyword" className={fieldLabelClass}>
                Keyword
              </label>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted" />
                <input
                  id="news-keyword"
                  name="keyword"
                  type="search"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Search headline, snippet, or publisher..."
                  className={`${inputClass} pl-9`}
                />
              </div>
            </div>

            <div className="md:col-span-2">
              <label htmlFor="news-source" className={fieldLabelClass}>
                Source
              </label>
              <select
                id="news-source"
                name="source"
                value={source}
                onChange={(e) => {
                  setSource(e.target.value);
                  setPage(1);
                }}
                className={selectClass}
              >
                <option value="">All sources</option>
                <option value="gdelt">GDELT</option>
                <option value="rss">RSS Feeds</option>
                <option value="sec_edgar">SEC EDGAR</option>
              </select>
            </div>

            <div className="md:col-span-2">
              <label htmlFor="news-completeness" className={fieldLabelClass}>
                Access Level
              </label>
              <select
                id="news-completeness"
                name="completeness"
                value={completeness}
                onChange={(e) => {
                  setCompleteness(e.target.value);
                  setPage(1);
                }}
                className={selectClass}
              >
                <option value="">All levels</option>
                <option value="metadata_only">Metadata only</option>
                <option value="snippet_only">Snippet only</option>
                <option value="permitted_full_text">Full text</option>
              </select>
            </div>

            <div className="flex items-end gap-2 md:col-span-3">
              <Button type="submit" className="flex-1">
                Search
              </Button>
              <Button
                variant="secondary"
                onClick={() => setShowAdvanced((prev) => !prev)}
                aria-expanded={showAdvanced}
                title="More filters"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                {activeAdvancedCount > 0 ? `(${activeAdvancedCount})` : null}
              </Button>
              <Button variant="ghost" onClick={resetFilters}>
                Reset
              </Button>
            </div>
          </div>

          {showAdvanced ? (
            <div className="grid grid-cols-1 gap-3 border-t border-border-subtle pt-3 sm:grid-cols-3">
              <div>
                <label htmlFor="news-publisher" className={fieldLabelClass}>
                  Publisher
                </label>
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
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="news-since" className={fieldLabelClass}>
                  Published since
                </label>
                <input
                  id="news-since"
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
                <label htmlFor="news-until" className={fieldLabelClass}>
                  Published until
                </label>
                <input
                  id="news-until"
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
          ) : null}
        </form>
      </Card>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <SlidingTabs
          ariaLabel="Filter news by source"
          activeId={source || "all"}
          onChange={(id) => {
            setSource(id === "all" ? "" : id);
            setPage(1);
          }}
          items={[
            { id: "all", label: "All Sources" },
            { id: "gdelt", label: "GDELT" },
            { id: "rss", label: "RSS Feeds" },
            { id: "sec_edgar", label: "SEC EDGAR" },
          ]}
        />
      </div>

      {query.isLoading ? (
        <LoadingSkeleton variant="wire" rows={6} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : !query.data?.items.length ? (
        <EmptyState
          title="No matching documents found"
          description="Try broadening your search keywords or clearing active filters."
          action={
            <Button variant="secondary" onClick={resetFilters}>
              Clear filters
            </Button>
          }
        />
      ) : (
        <ContentReveal>
          <Card flush className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-border-subtle bg-surface-tint/60 px-5 py-2.5 text-xs text-ink-muted">
            <span>
              Showing <strong className="font-mono text-ink-primary">{query.data.items.length}</strong>{" "}
              of <strong className="font-mono text-ink-primary">{query.data.total.toLocaleString("en-US")}</strong>{" "}
              document(s)
            </span>
            <span className="font-mono">Page {query.data.page}</span>
          </div>

          <ul className="divide-y divide-border-subtle">
            {query.data.items.map((doc) => {
              const safeHref = safeExternalUrl(doc.original_url);
              return (
                <li
                  key={doc.id}
                  className="px-5 py-4 transition-colors hover:bg-surface-tint/50"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-ink-muted">
                      <span className="font-semibold text-ink-secondary">{doc.publisher}</span>
                      <span aria-hidden="true">·</span>
                      <span className="font-mono">{formatDateTime(doc.published_at)}</span>
                      <Badge tone="neutral">{humanizeToken(doc.source_name)}</Badge>
                      <Badge tone="neutral">{humanizeToken(doc.document_type)}</Badge>
                    </div>
                    <CompletenessBadge value={doc.content_completeness} />
                  </div>

                  <Link
                    to={`/news/${doc.id}`}
                    className="mt-2 block text-[15px] font-semibold leading-snug text-ink-primary hover:text-accent-soft"
                  >
                    {doc.title}
                  </Link>

                  {doc.content_completeness !== "metadata_only" &&
                  (doc.snippet || doc.description) ? (
                    <p className="mt-1.5 max-w-4xl text-[13px] leading-relaxed text-ink-secondary">
                      {doc.snippet ?? doc.description}
                    </p>
                  ) : (
                    <p className="mt-1.5 text-xs italic text-ink-muted">
                      Metadata-only record — publisher text is not stored or reproduced.
                    </p>
                  )}

                  <div className="mt-3 flex flex-wrap items-center gap-4 text-xs">
                    <Link
                      to={`/news/${doc.id}`}
                      className="font-medium text-accent-soft hover:underline"
                    >
                      View provenance
                    </Link>
                    {safeHref ? (
                      <a
                        href={safeHref}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-ink-muted hover:text-ink-primary"
                      >
                        Original source <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </a>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>

          <div className="flex items-center justify-between border-t border-border-subtle bg-surface-tint/40 px-5 py-3">
            <span className="text-[11px] text-ink-muted">
              Page {query.data.page}
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Previous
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
        </ContentReveal>
      )}

      <DisclaimerBanner text="To browse coverage by company or event category, use the Companies and Events sections. Respecting publisher licensing, full text is displayed only when permitted." />
    </div>
  );
}
