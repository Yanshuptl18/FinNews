import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import {
  CompletenessBadge,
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
        <Link to="/news" className="inline-flex items-center gap-1 text-xs text-accent-strong hover:underline">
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
        <Link to="/news" className="inline-flex items-center gap-1 text-xs text-accent-strong hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to News
        </Link>
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      </div>
    );
  }

  const doc = query.data;
  const safeHref = safeExternalUrl(doc.original_url);

  return (
    <div className="space-y-5">
      <Link
        to="/news"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-strong hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Back to Financial News
      </Link>

      <Card className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <CompletenessBadge value={doc.content_completeness} />
          <Badge tone="neutral">{humanizeToken(doc.source_name)}</Badge>
          <Badge tone="neutral">{humanizeToken(doc.document_type)}</Badge>
          {doc.language ? <Badge tone="neutral">{doc.language.toUpperCase()}</Badge> : null}
        </div>

        <h2 className="text-xl font-semibold leading-snug text-ink-primary">{doc.title}</h2>

        <dl className="grid grid-cols-1 gap-3 rounded-lg border border-border-subtle bg-surface-elevated/50 p-3.5 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt className="text-ink-muted">Publisher</dt>
            <dd className="mt-0.5 font-medium text-ink-primary">{doc.publisher}</dd>
          </div>
          <div>
            <dt className="text-ink-muted">Published</dt>
            <dd className="mt-0.5 font-medium text-ink-primary">
              {formatDateTime(doc.published_at)}
            </dd>
          </div>
          <div>
            <dt className="text-ink-muted">Ingested</dt>
            <dd className="mt-0.5 font-medium text-ink-primary">
              {formatDateTime(doc.ingested_at)}
            </dd>
          </div>
          <div>
            <dt className="text-ink-muted">Content Hash</dt>
            <dd className="mt-0.5 truncate font-mono text-[11px] text-ink-secondary">
              {doc.content_hash.slice(0, 16)}…
            </dd>
          </div>
        </dl>

        {doc.content_completeness === "permitted_full_text" && doc.permitted_content ? (
          <section className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
              Permitted Content
            </h3>
            <p className="whitespace-pre-line text-sm leading-relaxed text-ink-secondary">
              {doc.permitted_content}
            </p>
          </section>
        ) : doc.snippet || doc.description ? (
          <section className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
              Available {doc.content_completeness === "snippet_only" ? "Snippet" : "Description"}
            </h3>
            <p className="text-sm leading-relaxed text-ink-secondary">
              {doc.snippet ?? doc.description}
            </p>
            <p className="text-[11px] text-ink-muted">
              Full article text is not stored because this record is classified as{" "}
              <code className="font-mono">{doc.content_completeness}</code>.
            </p>
          </section>
        ) : (
          <p className="text-xs italic text-ink-muted">
            Only headline and provenance metadata are stored for this record.
          </p>
        )}

        <div className="border-t border-border-subtle pt-4">
          {safeHref ? (
            <a
              href={safeHref}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3.5 py-2 text-xs font-semibold text-white hover:bg-accent-strong"
            >
              Read at original publisher
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
          ) : (
            <span className="text-xs text-ink-muted">Original URL unavailable.</span>
          )}
        </div>
      </Card>
    </div>
  );
}
