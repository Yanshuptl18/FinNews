import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, Sparkles } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import {
  CompletenessBadge,
  DisclaimerBanner,
  ErrorState,
  ImpactBadge,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { MagneticWrapper } from "../components/motion/MagneticWrapper";
import { ProgressButton } from "../components/motion/ProgressButton";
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
        <Link
          to="/events"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-soft hover:underline"
        >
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
      <Link
        to="/events"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-soft hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Events
      </Link>

      <section className="fn-lowkey-panel rounded-xl border border-chrome-border px-5 py-6 text-chrome-ink shadow-card sm:px-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-md border border-[#2e8b6c]/50 bg-[#176b50]/30 px-2 py-0.5 text-[11px] font-medium text-[#6cd0ad]">
                {humanizeToken(ev.event_type)}
              </span>
              <span className="rounded-md border border-chrome-border bg-chrome-surface px-2 py-0.5 text-[11px] text-chrome-muted">
                {humanizeToken(ev.status)}
              </span>
              <span className="font-mono text-xs text-chrome-muted">
                {formatDateOnly(ev.event_date)}
              </span>
            </div>
            <h2 className="text-xl font-semibold leading-snug tracking-tight text-chrome-ink sm:text-2xl">
              {ev.title}
            </h2>
            {ev.description ? (
              <p className="max-w-3xl text-[13px] leading-relaxed text-chrome-muted">
                {ev.description}
              </p>
            ) : null}
          </div>

          <MagneticWrapper className="shrink-0">
            <ProgressButton
              isLoading={analysisMutation.isPending}
              isSuccess={analysisMutation.isSuccess}
              isError={analysisMutation.isError}
              loadingLabel="Analyzing..."
              successLabel="Complete"
              errorLabel="Failed"
              onClick={() => analysisMutation.mutate()}
            >
              <Sparkles className="h-3.5 w-3.5" />
              Run Qualitative Impact Analysis
            </ProgressButton>
          </MagneticWrapper>
        </div>
      </section>

      {analysisMutation.isError ? (
        <ErrorState error={analysisMutation.error} title="Analysis failed" />
      ) : null}

      {analysis ? (
        <div className="space-y-5">
          <DisclaimerBanner text={analysis.market_price_impact} />
          <Card flush>
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle px-5 py-3.5">
              <h3 className="text-sm font-semibold text-ink-primary">Qualitative Assessment</h3>
              <div className="flex flex-wrap items-center gap-2">
                <ImpactBadge value={analysis.qualitative_impact} />
                <Badge tone="neutral">{humanizeToken(analysis.corroboration_label)}</Badge>
              </div>
            </div>
            <div className="space-y-4 p-5">
              <p className="text-[13px] leading-relaxed text-ink-secondary">
                {analysis.impact_rationale}
              </p>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {Object.entries(analysis.analytical_breakdown).map(([key, val]) => (
                  <div
                    key={key}
                    className="rounded-lg border border-border-subtle bg-surface-tint/60 p-3.5 text-xs"
                  >
                    <p className="font-semibold text-ink-primary">{humanizeToken(key)}</p>
                    <p className="mt-1 leading-relaxed text-ink-secondary">{val}</p>
                  </div>
                ))}
              </div>
            </div>
          </Card>

          {analysis.contradictions.length ? (
            <Card className="space-y-2 border-l-2 border-l-caution bg-caution-muted/30">
              <h3 className="text-sm font-semibold text-ink-primary">
                Detected Contradictions ({analysis.contradictions.length})
              </h3>
              <ul className="space-y-2 text-xs text-ink-secondary">
                {analysis.contradictions.map((c, idx) => (
                  <li key={idx} className="rounded-lg border border-border-subtle bg-surface p-3">
                    <strong className="text-ink-primary">{humanizeToken(c.label)}:</strong>{" "}
                    {c.explanation}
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

      <Card flush>
        <div className="flex items-center justify-between border-b border-border-subtle px-5 py-3.5">
          <h3 className="text-sm font-semibold text-ink-primary">Linked Documents</h3>
          <span className="font-mono text-[11px] text-ink-muted">
            {ev.documents.length} item(s)
          </span>
        </div>
        <div className="px-5">
          {!ev.documents.length ? (
            <p className="py-6 text-xs text-ink-muted">No documents linked to this event yet.</p>
          ) : (
            <ul className="divide-y divide-border-subtle text-xs">
              {ev.documents.map((doc) => (
                <li key={doc.document_id} className="py-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-ink-muted">
                      <strong className="text-ink-secondary">{doc.publisher}</strong> ·{" "}
                      {formatDateOnly(doc.published_at)}
                    </span>
                    <div className="flex items-center gap-2">
                      <Badge
                        tone={doc.relationship_type === "syndicated_duplicate" ? "warning" : "neutral"}
                      >
                        {humanizeToken(doc.relationship_type)}
                      </Badge>
                      <CompletenessBadge value={doc.content_completeness} />
                    </div>
                  </div>
                  <Link
                    to={`/news/${doc.document_id}`}
                    className="mt-1.5 block text-[13px] font-medium text-ink-primary hover:text-accent-soft"
                  >
                    {doc.title}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Card>
    </div>
  );
}
