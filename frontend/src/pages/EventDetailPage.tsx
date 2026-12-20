import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, Loader2, Sparkles } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import {
  CompletenessBadge,
  DisclaimerBanner,
  ErrorState,
  ImpactBadge,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { CitationsList } from "../components/research/CitationsList";
import { analyzeEvent, fetchEventDetail } from "../services/eventApi";
import { formatDateOnly, humanizeToken } from "../utils/format";

export function EventDetailPage() {
  const { eventId } = useParams();
  const id = Number(eventId);
  const validId = Number.isInteger(id) && id > 0;

  const detailQuery = useQuery({
    queryKey: ["research", "event", id],
    queryFn: ({ signal }) => fetchEventDetail(id, signal),
    enabled: validId,
  });

  const analysisMutation = useMutation({
    mutationFn: () => analyzeEvent(id, { use_llm: false }),
  });

  if (!validId) {
    return <ErrorState error={new Error("Invalid event ID.")} title="Invalid event route" />;
  }

  if (detailQuery.isLoading) return <LoadingSkeleton rows={5} />;
  if (detailQuery.isError || !detailQuery.data) {
    return (
      <div className="space-y-4">
        <Link to="/events" className="inline-flex items-center gap-1 text-xs text-accent-strong hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Events
        </Link>
        <ErrorState error={detailQuery.error} onRetry={() => void detailQuery.refetch()} />
      </div>
    );
  }

  const ev = detailQuery.data;
  const analysis = analysisMutation.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/events"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-strong hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Events
        </Link>
        <button
          type="button"
          disabled={analysisMutation.isPending}
          onClick={() => analysisMutation.mutate()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-accent-strong disabled:opacity-60"
        >
          {analysisMutation.isPending ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Sparkles className="h-3.5 w-3.5" />
          )}
          Run Qualitative Impact Analysis
        </button>
      </div>

      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="info">{humanizeToken(ev.event_type)}</Badge>
          <Badge tone="neutral">{humanizeToken(ev.status)}</Badge>
          <span className="text-xs text-ink-muted">Event date: {formatDateOnly(ev.event_date)}</span>
        </div>
        <h2 className="text-xl font-semibold text-ink-primary">{ev.title}</h2>
        {ev.description ? <p className="text-sm text-ink-secondary">{ev.description}</p> : null}
      </Card>

      {analysisMutation.isError ? (
        <ErrorState error={analysisMutation.error} title="Analysis failed" />
      ) : null}

      {analysis ? (
        <div className="space-y-5">
          <DisclaimerBanner text={analysis.market_price_impact} />
          <Card className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-ink-primary">Qualitative Assessment</h3>
              <div className="flex flex-wrap items-center gap-2">
                <ImpactBadge value={analysis.qualitative_impact} />
                <Badge tone="neutral">{humanizeToken(analysis.corroboration_label)}</Badge>
              </div>
            </div>
            <p className="text-xs text-ink-secondary">{analysis.impact_rationale}</p>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {Object.entries(analysis.analytical_breakdown).map(([key, val]) => (
                <div
                  key={key}
                  className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-3 text-xs"
                >
                  <p className="font-semibold text-ink-primary">{humanizeToken(key)}</p>
                  <p className="mt-1 text-ink-secondary">{val}</p>
                </div>
              ))}
            </div>
          </Card>

          {analysis.contradictions.length ? (
            <Card className="space-y-2 border-amber-500/30">
              <h3 className="text-sm font-semibold text-amber-700 dark:text-amber-300">
                Detected Contradictions ({analysis.contradictions.length})
              </h3>
              <ul className="space-y-2 text-xs text-ink-secondary">
                {analysis.contradictions.map((c, idx) => (
                  <li key={idx} className="rounded bg-surface-elevated p-2.5">
                    <strong>{humanizeToken(c.label)}:</strong> {c.explanation}
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}

          <Card>
            <CitationsList items={analysis.references} />
          </Card>
        </div>
      ) : null}

      <Card className="space-y-3">
        <h3 className="text-sm font-semibold text-ink-primary">
          Linked Documents ({ev.documents.length})
        </h3>
        <ul className="divide-y divide-border-subtle text-xs">
          {ev.documents.map((doc) => (
            <li key={doc.document_id} className="py-2.5 first:pt-0 last:pb-0">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-ink-muted">
                  {doc.publisher} · {formatDateOnly(doc.published_at)}
                </span>
                <div className="flex items-center gap-2">
                  <Badge tone={doc.relationship_type === "syndicated_duplicate" ? "warning" : "neutral"}>
                    {humanizeToken(doc.relationship_type)}
                  </Badge>
                  <CompletenessBadge value={doc.content_completeness} />
                </div>
              </div>
              <Link
                to={`/news/${doc.document_id}`}
                className="mt-1 block font-medium text-ink-primary hover:text-accent-strong"
              >
                {doc.title}
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
