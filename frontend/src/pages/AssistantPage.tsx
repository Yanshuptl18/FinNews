import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Send } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { PageHeader } from "../components/ui/PageHeader";
import { textareaClass } from "../components/ui/FormControls";
import { DisclaimerBanner, ErrorState, ContentReveal } from "../components/common/StateViews";
import { MagneticWrapper } from "../components/motion/MagneticWrapper";
import { OriginMenu } from "../components/motion/OriginMenu";
import { ProgressButton } from "../components/motion/ProgressButton";
import { CitationsList } from "../components/research/CitationsList";
import {
  askAssistant,
  fetchAssistantQuota,
  fetchAssistantStatus,
} from "../services/assistantApi";
import type { AnswerStyle } from "../types/assistant";
import { humanizeToken } from "../utils/format";

const EXAMPLE_PROMPTS = [
  "What are the latest financial developments affecting Microsoft?",
  "Compare recent developments at two technology companies.",
  "What major regulatory risks have recently been reported?",
  "Summarize recent central bank interest-rate developments.",
  "Explain the evidence behind a recent earnings announcement.",
];

const ANSWER_STYLES: AnswerStyle[] = [
  "detailed",
  "concise",
  "executive_brief",
  "technical",
  "comparison",
  "timeline",
  "risk_analysis",
];

export function AssistantPage() {
  const [queryText, setQueryText] = useState("");
  const [lastAsked, setLastAsked] = useState("");
  const [answerStyle, setAnswerStyle] = useState<AnswerStyle>("detailed");

  const statusQuery = useQuery({
    queryKey: ["assistant", "status"],
    queryFn: ({ signal }) => fetchAssistantStatus(signal),
    retry: 0,
  });
  const quotaQuery = useQuery({
    queryKey: ["assistant", "quota"],
    queryFn: ({ signal }) => fetchAssistantQuota(signal),
    retry: 0,
  });

  const mutation = useMutation({
    mutationFn: (text: string) => askAssistant({ query: text, answer_style: answerStyle }),
    onSuccess: () => {
      void quotaQuery.refetch();
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = queryText.trim();
    if (!cleaned) return;
    setLastAsked(cleaned);
    mutation.mutate(cleaned);
  };

  const quota = quotaQuery.data?.quota;
  const llmStatus = statusQuery.data?.llm;
  const answer = mutation.data;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        eyebrow="Grounded Research"
        title="AI Financial Research Assistant"
        description="Ask questions about companies, filings, events, risks, and economic trends. Every claim is grounded in retrieved sources."
        actions={
          statusQuery.isLoading ? (
            <Badge tone="neutral">Checking availability...</Badge>
          ) : statusQuery.isError ? (
            <Badge tone="danger">Unavailable</Badge>
          ) : llmStatus?.configured ? (
            <Badge tone="success">Sources &amp; AI Ready</Badge>
          ) : (
            <Badge tone="warning">Evidence-only mode</Badge>
          )
        }
      />

      {quota?.disabled_category ? (
        <div className="rounded-lg border border-negative-border bg-negative-muted px-4 py-3 text-xs leading-relaxed text-ink-primary">
          <strong className="text-negative-soft">AI answers temporarily unavailable:</strong>{" "}
          {quota.disabled_reason ??
            "Showing matching evidence and sources only until service capacity resets."}
        </div>
      ) : null}

      <Card flush className="overflow-hidden">
        <form onSubmit={handleSubmit} className="space-y-4 p-5">
          <div>
            <label
              htmlFor="assistant-query"
              className="mb-1.5 block text-xs font-medium text-ink-secondary"
            >
              Research Question
            </label>
            <textarea
              id="assistant-query"
              name="query"
              rows={3}
              value={queryText}
              onChange={(e) => setQueryText(e.target.value)}
              maxLength={500}
              placeholder="Ask about a company, filing, financial event, risk, or macro trend..."
              className={textareaClass}
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs text-ink-muted">
              <span className="font-medium">Response Style</span>
              <OriginMenu<AnswerStyle>
                ariaLabel="Response style"
                align="left"
                value={answerStyle}
                onChange={setAnswerStyle}
                options={ANSWER_STYLES.map((style) => ({
                  value: style,
                  label: humanizeToken(style),
                }))}
              />
            </div>

            <MagneticWrapper>
              <ProgressButton
                type="submit"
                disabled={!queryText.trim()}
                isLoading={mutation.isPending}
                isSuccess={mutation.isSuccess}
                isError={mutation.isError}
                loadingLabel="Researching..."
                successLabel="Answered"
                errorLabel="Failed"
              >
                <Send className="h-3.5 w-3.5" />
                Submit Question
              </ProgressButton>
            </MagneticWrapper>
          </div>
        </form>

        <div className="border-t border-border-subtle bg-surface-tint/60 px-5 py-3.5">
          <p className="mb-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-ink-muted">
            Suggested Questions
          </p>
          <div className="flex flex-wrap gap-1.5">
            {EXAMPLE_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => setQueryText(prompt)}
                className="rounded-md border border-border-subtle bg-surface px-2.5 py-1 text-[11px] text-ink-secondary hover:border-border-strong hover:text-ink-primary"
              >
                {prompt}
              </button>
            ))}
          </div>
        </div>
      </Card>

      {mutation.isPending ? (
        <Card className="fn-lowkey-panel space-y-4 border-accent-border text-chrome-ink">
          <div className="flex items-center justify-between gap-2">
            <p className="inline-flex items-center gap-2 text-xs font-semibold text-[#3FF3F5]">
              <span className="h-2 w-2 animate-pulse rounded-full bg-[#3FF3F5]" aria-hidden="true" />
              Building grounded research brief
            </p>
            <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-chrome-muted">
              {humanizeToken(answerStyle)}
            </span>
          </div>
          <div className="relative h-1 w-full overflow-hidden rounded-full bg-chrome-surface">
            <span className="fn-progress-sweep absolute inset-y-0 left-0 w-1/3 rounded-full bg-[#3FF3F5]" />
          </div>
          <div className="grid grid-cols-1 gap-2 text-[11px] text-chrome-muted sm:grid-cols-3">
            <div className="rounded-lg border border-chrome-border bg-chrome-surface/70 px-3 py-2">
              <span className="mr-1.5 font-mono text-[#3FF3F5]">01</span>
              Retrieving evidence
            </div>
            <div className="rounded-lg border border-chrome-border bg-chrome-surface/70 px-3 py-2">
              <span className="mr-1.5 font-mono text-[#3FF3F5]">02</span>
              Checking source coverage
            </div>
            <div className="rounded-lg border border-chrome-border bg-chrome-surface/70 px-3 py-2">
              <span className="mr-1.5 font-mono text-[#3FF3F5]">03</span>
              Validating citations
            </div>
          </div>
        </Card>
      ) : null}

      {mutation.isError ? (
        <ErrorState error={mutation.error} title="Assistant request failed" />
      ) : null}

      {answer ? (
        <ContentReveal className="space-y-5">
          {lastAsked ? (
            <div className="flex justify-end">
              <div className="max-w-2xl rounded-xl border border-accent-border bg-accent-muted px-4 py-3 text-sm text-ink-primary">
                <p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-accent-soft">
                  Your Question
                </p>
                <p>{lastAsked}</p>
              </div>
            </div>
          ) : null}
          <Card flush className="overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle bg-surface-tint px-5 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <Badge
                  tone={
                    answer.answer_status === "grounded"
                      ? "success"
                      : answer.answer_status === "grounded_with_limitations"
                        ? "info"
                        : "warning"
                  }
                >
                  {humanizeToken(answer.answer_status)}
                </Badge>
                <Badge tone="neutral">
                  Sufficiency: {humanizeToken(answer.evidence_sufficiency)}
                </Badge>
                <Badge tone="neutral">{humanizeToken(answer.retrieval_mode)}</Badge>
                {answer.cache_hit ? <Badge tone="success">Cached</Badge> : null}
              </div>
              <span className="font-mono text-[11px] text-ink-muted">
                {answer.evidence_count} source(s) · {Math.round(answer.end_to_end_latency_ms)} ms
              </span>
            </div>

            <div className="space-y-5 p-5 sm:p-6">
              {answer.executive_summary ? (
                <section className="rounded-lg border border-border-subtle border-l-2 border-l-accent bg-surface-tint/60 p-4">
                  <h3 className="text-[10px] font-semibold uppercase tracking-[0.14em] text-accent-soft">
                    Executive Summary
                  </h3>
                  <p className="mt-1.5 text-[14px] leading-relaxed text-ink-primary">
                    {answer.executive_summary}
                  </p>
                </section>
              ) : null}

              {answer.answer ? (
                <section>
                  <h3 className="text-[10px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                    Detailed Answer
                  </h3>
                  <p className="mt-2 whitespace-pre-line text-[14px] leading-7 text-ink-secondary">
                    {answer.answer}
                  </p>
                </section>
              ) : (
                <div className="rounded-lg border border-border-strong bg-surface-tint p-3.5 text-xs text-ink-secondary">
                  No synthesized answer was generated. Review the evidence sufficiency status,
                  limitations, and sources below.
                </div>
              )}

              {answer.key_findings.length ? (
                <section className="space-y-2.5 border-t border-border-subtle pt-4">
                  <h3 className="text-[10px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                    Verified Key Findings
                  </h3>
                  <ul className="space-y-2 text-xs">
                    {answer.key_findings.map((finding) => (
                      <li
                        key={finding.claim_id}
                        className="rounded-lg border border-border-subtle bg-surface-tint/40 p-3"
                      >
                        <p className="text-[13px] text-ink-primary">{finding.claim_text}</p>
                        <p className="mt-1 font-mono text-[10px] text-ink-muted">
                          {humanizeToken(finding.claim_type)} ·{" "}
                          {humanizeToken(finding.verification_status)} ·{" "}
                          {finding.evidence_ids.join(", ") || "no refs"}
                        </p>
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}

              {answer.financial_metrics.length ? (
                <section className="space-y-2.5 border-t border-border-subtle pt-4">
                  <h3 className="text-[10px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                    Financial Metrics Mentioned
                  </h3>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 md:grid-cols-3">
                    {answer.financial_metrics.map((m, i) => (
                      <div
                        key={i}
                        className="rounded-lg border border-border-subtle bg-surface-tint/60 p-3 text-xs"
                      >
                        <p className="font-medium text-ink-secondary">{m.metric_name}</p>
                        <p className="mt-0.5 font-mono text-sm font-semibold text-ink-primary">
                          {m.value} {m.currency ?? ""} {m.unit ?? ""}
                        </p>
                        <p className="mt-0.5 font-mono text-[10px] text-ink-muted">
                          {m.reporting_period ?? "period N/A"}
                        </p>
                      </div>
                    ))}
                  </div>
                </section>
              ) : null}

              {answer.risks.length || answer.opportunities.length ? (
                <div className="grid grid-cols-1 gap-4 border-t border-border-subtle pt-4 md:grid-cols-2">
                  {answer.risks.length ? (
                    <section>
                      <h3 className="mb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-negative-soft">
                        Risks
                      </h3>
                      <ul className="list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-secondary">
                        {answer.risks.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </section>
                  ) : null}
                  {answer.opportunities.length ? (
                    <section>
                      <h3 className="mb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-accent-soft">
                        Opportunities
                      </h3>
                      <ul className="list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-secondary">
                        {answer.opportunities.map((o, i) => (
                          <li key={i}>{o}</li>
                        ))}
                      </ul>
                    </section>
                  ) : null}
                </div>
              ) : null}

              {answer.contradictions_summary.length ? (
                <section className="rounded-lg border border-caution-border border-l-2 border-l-caution bg-caution-muted/40 p-3.5 text-xs">
                  <h3 className="font-semibold text-ink-primary">Contradictions</h3>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4 text-ink-secondary">
                    {answer.contradictions_summary.map((c, i) => (
                      <li key={i}>{c}</li>
                    ))}
                  </ul>
                </section>
              ) : null}

              {answer.limitations.length ? (
                <section className="border-t border-border-subtle pt-4 text-xs text-ink-muted">
                  <h3 className="font-semibold text-ink-secondary">Limitations</h3>
                  <ul className="mt-1 list-disc space-y-1 pl-4">
                    {answer.limitations.map((l, i) => (
                      <li key={i}>{l}</li>
                    ))}
                  </ul>
                </section>
              ) : null}
            </div>
          </Card>

          <Card>
            <CitationsList items={answer.citations} />
          </Card>

          <DisclaimerBanner text={answer.disclaimer} />
        </ContentReveal>
      ) : null}

      <DisclaimerBanner text="FinNews uses cloud-hosted Gemini free-tier models with citation verification. When unavailable, FinNews safely switches to evidence-only mode." />
    </div>
  );
}
