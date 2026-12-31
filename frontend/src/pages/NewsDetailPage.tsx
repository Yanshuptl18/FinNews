import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ExternalLink, ShieldCheck } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import {
  CompletenessBadge,
  ContentReveal,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { fetchNewsDetail } from "../services/newsApi";
import { formatDateTime, humanizeToken, safeExternalUrl } from "../utils/format";

export function NewsDetailPage() {
  const { id } = useParams();
  const docId = Number(id);
  const validId = Number.isInteger(docId) && docId > 0;

  const query = useQuery({
    queryKey: ["news", "detail", docId],
    queryFn: ({ signal }) => fetchNewsDetail(docId, signal),
    enabled: validId,
  });

  if (!validId) {
    return (
      <div className="space-y-4">
        <Link
          to="/news"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-soft hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to News
        </Link>
        <ErrorState error={new Error("Invalid document ID.")} title="Invalid document URL" />
      </div>
    );
  }

  if (query.isLoading) return <LoadingSkeleton rows={5} />;
  if (query.isError || !query.data) {
    return (
      <div className="space-y-4">
        <Link
          to="/news"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-soft hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to News
        </Link>
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      </div>
    );
  }

  const doc = query.data;
  const safeHref = safeExternalUrl(doc.original_url);

  return (
    <ContentReveal className="space-y-5">
      <Link
        to="/news"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-soft hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Back to Financial News
      </Link>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="space-y-5 lg:col-span-8">
          <div className="flex flex-wrap items-center gap-2">
            <CompletenessBadge value={doc.content_completeness} />
            <Badge tone="neutral">{humanizeToken(doc.source_name)}</Badge>
            <Badge tone="neutral">{humanizeToken(doc.document_type)}</Badge>
            {doc.language ? <Badge tone="neutral">{doc.language.toUpperCase()}</Badge> : null}
          </div>

          <h2 className="text-2xl font-semibold leading-snug tracking-tight text-ink-primary">
            {doc.title}
          </h2>

          <p className="text-xs text-ink-muted">
            Published by <strong className="text-ink-secondary">{doc.publisher}</strong> on{" "}
            {formatDateTime(doc.published_at)}
          </p>

          <div className="border-t border-border-subtle pt-5">
            {doc.content_completeness === "permitted_full_text" && doc.permitted_content ? (
              <section className="max-w-prose space-y-2.5">
                <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-muted">
                  Permitted Content
                </h3>
                <p className="whitespace-pre-line text-[14px] leading-7 text-ink-secondary">
                  {doc.permitted_content}
                </p>
              </section>
            ) : doc.snippet || doc.description ? (
              <section className="max-w-prose space-y-2.5">
                <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-muted">
                  Available {doc.content_completeness === "snippet_only" ? "Snippet" : "Description"}
                </h3>
                <p className="text-[14px] leading-7 text-ink-secondary">
                  {doc.snippet ?? doc.description}
                </p>
                <p className="rounded-lg border border-border-subtle bg-surface-tint px-3 py-2 text-xs text-ink-muted">
                  Full article text is not stored because this record is classified as{" "}
                  <span className="font-mono text-ink-secondary">{doc.content_completeness}</span>.
                </p>
              </section>
            ) : (
              <p className="rounded-lg border border-border-subtle bg-surface-tint px-4 py-3 text-xs italic text-ink-muted">
                Only headline and provenance metadata are stored for this record. Open the original
                publisher link to read the full article.
              </p>
            )}
          </div>
        </Card>

        <aside className="lg:col-span-4">
          <Card className="sticky top-20 space-y-4">
            <div className="flex items-center gap-2 border-b border-border-subtle pb-3">
              <ShieldCheck className="h-4 w-4 text-accent-soft" aria-hidden="true" />
              <h3 className="text-sm font-semibold text-ink-primary">Record Provenance</h3>
            </div>

            <dl className="space-y-3 text-xs">
              <div>
                <dt className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                  Publisher
                </dt>
                <dd className="mt-0.5 font-medium text-ink-primary">{doc.publisher}</dd>
              </div>
              <div>
                <dt className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                  Published At
                </dt>
                <dd className="mt-0.5 font-mono text-ink-primary">
                  {formatDateTime(doc.published_at)}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                  Ingested At
                </dt>
                <dd className="mt-0.5 font-mono text-ink-secondary">
                  {formatDateTime(doc.ingested_at)}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                  Document Hash
                </dt>
                <dd className="mt-0.5 break-all rounded border border-border-subtle bg-surface-tint px-2 py-1 font-mono text-[11px] text-ink-secondary">
                  {doc.content_hash.slice(0, 24)}...
                </dd>
              </div>
            </dl>

            <div className="border-t border-border-subtle pt-4">
              {safeHref ? (
                <a
                  href={safeHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-lg bg-accent px-4 text-xs font-medium text-white hover:bg-accent-strong"
                >
                  Read at original publisher
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                </a>
              ) : (
                <p className="text-center text-xs text-ink-muted">Original URL unavailable.</p>
              )}
            </div>
          </Card>
        </aside>
      </div>
    </ContentReveal>
  );
}
