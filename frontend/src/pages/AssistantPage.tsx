import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Loader2, Send } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { DisclaimerBanner, ErrorState } from "../components/common/StateViews";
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
    mutationFn: (text: string) =>
      askAssistant({ query: text, answer_style: answerStyle }),
    onSuccess: () => {
      void quotaQuery.refetch();
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = queryText.trim();
    if (!cleaned) return;
    mutation.mutate(cleaned);
  };

  const quota = quotaQuery.data?.quota;
  const llmStatus = statusQuery.data?.llm;
  const answer = mutation.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-ink-primary">AI Financial Research Assistant</h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Evidence-grounded cloud-LLM research powered by{" "}
            <code className="font-mono text-[11px]">POST /api/v1/assistant/answer</code>.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {statusQuery.isLoading ? (
            <Badge tone="neutral">Checking LLM…</Badge>
          ) : statusQuery.isError ? (
            <Badge tone="danger">Status unavailable</Badge>
          ) : llmStatus?.configured ? (
            <Badge tone="success">
              {String(llmStatus.model_name ?? "Gemini")} · Free Tier
            </Badge>
          ) : (
            <Badge tone="warning">Evidence-only (no API key)</Badge>
          )}
          {quota ? (
            <Badge tone={quota.disabled_category ? "danger" : "neutral"}>
              RPM {quota.used_requests_last_minute ?? 0}/{quota.max_requests_per_minute ?? "—"} ·
              RPD {quota.used_requests_last_day ?? 0}/{quota.max_requests_per_day ?? "—"}
            </Badge>
          ) : null}
        </div>
      </div>

      {quota?.disabled_category ? (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-xs text-rose-800 dark:text-rose-200">
          <strong>Free-tier generation disabled ({quota.disabled_category}):</strong>{" "}
          {quota.disabled_reason ??
            "No paid fallback or automatic billing switch is enabled. FinNews continues serving evidence-only results."}
        </div>
      ) : null}

      <Card className="space-y-4">
        <form onSubmit={handleSubmit} className="space-y-3">
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-ink-secondary">
              Research Question
            </span>
            <textarea
              id="assistant-query"
              name="query"
              rows={3}
              value={queryText}
              onChange={(e) => setQueryText(e.target.value)}
              maxLength={500}
              placeholder="Ask about a company, filing, financial event, risk, or macro trend..."
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated p-3 text-sm text-ink-primary placeholder:text-ink-muted"
            />
          </label>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="flex items-center gap-2 text-xs text-ink-muted">
              <span>Style</span>
              <select
                id="assistant-answer-style"
                name="answerStyle"
                value={answerStyle}
                onChange={(e) => setAnswerStyle(e.target.value as AnswerStyle)}
                className="rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
              >
                {ANSWER_STYLES.map((style) => (
                  <option key={style} value={style}>
                    {humanizeToken(style)}
                  </option>
                ))}
              </select>
            </label>

            <button
              type="submit"
              disabled={!queryText.trim() || mutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white hover:bg-accent-strong disabled:opacity-50"
            >
              {mutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Send className="h-3.5 w-3.5" />
              )}
              Submit Question
            </button>
          </div>
        </form>

        <div className="border-t border-border-subtle pt-3">
          <p className="mb-2 text-[11px] font-medium text-ink-muted">
            Example prompts (sent live to the backend — not prewritten answers)
          </p>
          <div className="flex flex-wrap gap-1.5">
            {EXAMPLE_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => setQueryText(prompt)}
                className="rounded-full border border-border-subtle bg-surface-elevated px-3 py-1 text-[11px] text-ink-secondary hover:border-border-strong hover:text-ink-primary"
              >
                {prompt}
              </button>
            ))}
          </div>
        </div>
      </Card>

      {mutation.isError ? (
        <ErrorState error={mutation.error} title="Assistant request failed" />
      ) : null}

      {answer ? (
        <div className="space-y-5">
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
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
                {answer.cache_hit ? <Badge tone="success">Cache hit</Badge> : null}
              </div>
              <span className="font-mono text-[11px] text-ink-muted">
                {answer.evidence_count} evidence item(s) · {Math.round(answer.end_to_end_latency_ms)} ms
              </span>
            </div>

            {answer.executive_summary ? (
              <section className="rounded-lg border border-border-subtle bg-surface-elevated/60 p-3">
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Executive Summary
                </h3>
                <p className="mt-1 text-sm text-ink-primary">{answer.executive_summary}</p>
              </section>
            ) : null}

            {answer.answer ? (
              <section>
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Detailed Answer
                </h3>
                <p className="mt-1 whitespace-pre-line text-sm leading-relaxed text-ink-secondary">
                  {answer.answer}
                </p>
              </section>
            ) : (
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-800 dark:text-amber-200">
                No synthesized answer was generated. Review the evidence sufficiency status,
                limitations, and backend warnings below.
              </div>
            )}

            {answer.key_findings.length ? (
              <section className="space-y-2">
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Verified Key Findings
                </h3>
                <ul className="space-y-2 text-xs">
                  {answer.key_findings.map((finding) => (
                    <li
                      key={finding.claim_id}
                      className="rounded-lg border border-border-subtle bg-surface-elevated/40 p-2.5"
                    >
                      <p className="text-ink-primary">{finding.claim_text}</p>
                      <p className="mt-1 font-mono text-[10px] text-ink-muted">
                        {humanizeToken(finding.claim_type)} · {humanizeToken(finding.verification_status)} ·{" "}
                        {finding.evidence_ids.join(", ") || "no refs"}
                      </p>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            {answer.financial_metrics.length ? (
              <section className="space-y-2">
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Financial Metrics Mentioned
                </h3>
                <div className="flex flex-wrap gap-2 text-xs">
                  {answer.financial_metrics.map((m, i) => (
                    <div
                      key={i}
                      className="rounded-lg border border-border-subtle bg-surface-elevated px-3 py-2"
                    >
                      <p className="font-medium text-ink-primary">{m.metric_name}</p>
                      <p className="font-mono text-ink-secondary">
                        {m.value} {m.currency ?? ""} {m.unit ?? ""} ({m.reporting_period ?? "period?"})
                      </p>
                    </div>
                  ))}
                </div>
              </section>
            ) : null}

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {answer.risks.length ? (
                <section>
                  <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                    Risks
                  </h3>
                  <ul className="list-disc space-y-1 pl-4 text-xs text-ink-secondary">
                    {answer.risks.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </section>
              ) : null}
              {answer.opportunities.length ? (
                <section>
                  <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                    Opportunities
                  </h3>
                  <ul className="list-disc space-y-1 pl-4 text-xs text-ink-secondary">
                    {answer.opportunities.map((o, i) => (
                      <li key={i}>{o}</li>
                    ))}
                  </ul>
                </section>
              ) : null}
            </div>

            {answer.contradictions_summary.length ? (
              <section className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs">
                <h3 className="font-semibold text-amber-800 dark:text-amber-300">
                  Contradictions
                </h3>
                <ul className="mt-1 list-disc space-y-1 pl-4 text-amber-900 dark:text-amber-200">
                  {answer.contradictions_summary.map((c, i) => (
                    <li key={i}>{c}</li>
                  ))}
                </ul>
              </section>
            ) : null}

            {answer.limitations.length ? (
              <section className="text-xs text-ink-muted">
                <h3 className="font-semibold text-ink-secondary">Limitations</h3>
                <ul className="mt-1 list-disc space-y-1 pl-4">
                  {answer.limitations.map((l, i) => (
                    <li key={i}>{l}</li>
                  ))}
                </ul>
              </section>
            ) : null}
          </Card>

          <Card>
            <CitationsList items={answer.citations} />
          </Card>

          <DisclaimerBanner text={answer.disclaimer} />
        </div>
      ) : null}

      <DisclaimerBanner text="FinNews uses cloud-only free-tier Gemini APIs (no Ollama, no local LLM, no paid fallback). When free quota is exhausted or billing is required, FinNews displays evidence-only mode." />
    </div>
  );
}
