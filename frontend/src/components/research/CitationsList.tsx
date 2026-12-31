import { ExternalLink } from "lucide-react";
import type { EvidenceReference, ServerCitationRecord } from "../../types/research_citations";
import { formatDateOnly, safeExternalUrl } from "../../utils/format";
import { CompletenessBadge } from "../common/StateViews";

export function CitationsList({
  items,
  title = "Verified Sources & Citations",
}: {
  items: Array<EvidenceReference | ServerCitationRecord>;
  title?: string;
}) {
  if (!items.length) {
    return (
      <p className="text-xs text-ink-muted">No verified source citations are attached.</p>
    );
  }

  return (
    <section aria-label={title} className="space-y-3">
      <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-muted">
        {title} ({items.length})
      </h3>
      <ol className="space-y-2.5">
        {items.map((item) => {
          const safeHref = safeExternalUrl(item.source_url);
          const completeness =
            "content_completeness" in item
              ? item.content_completeness
              : item.source_completeness;
          return (
            <li
              key={`${item.evidence_id}-${item.document_id}-${item.chunk_id ?? "doc"}`}
              className="rounded-xl border border-border-subtle bg-surface-tint/60 p-3.5 text-xs transition-colors hover:border-border-strong hover:bg-surface-tint"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-md border border-border-strong bg-surface-elevated px-2 py-0.5 font-mono text-[11px] font-semibold text-ink-primary">
                    {item.evidence_id}
                  </span>
                  <span className="font-semibold text-ink-primary">{item.publisher}</span>
                  <span className="text-ink-muted">
                    {formatDateOnly(item.published_at)}
                  </span>
                </div>
                <CompletenessBadge value={completeness} />
              </div>
              <p className="mt-2 font-medium leading-snug text-ink-secondary">{item.title}</p>
              {safeHref ? (
                <a
                  href={safeHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-ink-secondary hover:text-ink-primary hover:underline"
                >
                  Open original source
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </a>
              ) : (
                <span className="mt-2 inline-block text-[11px] text-ink-muted">
                  Original URL unavailable or invalid.
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
