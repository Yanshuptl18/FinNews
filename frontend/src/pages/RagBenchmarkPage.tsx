import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, History, ShieldCheck } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge, type BadgeTone } from "../components/ui/Badge";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import {
  fetchRagEvalOverview,
  fetchRagEvalQueries,
  fetchRagEvalRunDetail,
  fetchRagEvalRuns,
  getRagEvalExportUrl,
} from "../services/ragEvalApi";
import { formatDateTime, humanizeToken } from "../utils/format";

const STATUS_TONE: Record<string, BadgeTone> = {
  completed: "success",
  running: "info",
  queued: "info",
  partially_completed: "warning",
  failed: "danger",
  cancelled: "neutral",
  stale_recovered: "warning",
};

const ABSTENTION_TONE: Record<string, BadgeTone> = {
  TP: "success",
  TN: "success",
  FP: "warning",
  FN: "danger",
};

const SOURCE_TONE: Record<string, BadgeTone> = {
  gate_abstained: "info",
  llm_abstained: "warning",
  partial_coverage_note: "info",
  provider_error: "danger",
  rejected_verifier: "warning",
  answered: "neutral",
  skipped: "neutral",
};

function fmt(val: number | null | undefined, digits = 4): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "N/A";
  return val.toFixed(digits);
}

function fmtDelta(curr: number | null | undefined, base: number | null | undefined, digits = 4): string {
  if (curr === null || curr === undefined || base === null || base === undefined) return "N/A";
  const d = curr - base;
  return `${d >= 0 ? "+" : ""}${d.toFixed(digits)}`;
}

export function RagBenchmarkPage() {
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [compareRunId, setCompareRunId] = useState<number | null>(null);
  const [abFilter, setAbFilter] = useState("");

  const overviewQuery = useQuery({
    queryKey: ["rag-eval", "overview"],
    queryFn: ({ signal }) => fetchRagEvalOverview(signal),
    retry: 0,
  });

  const runsQuery = useQuery({
    queryKey: ["rag-eval", "runs"],
    queryFn: ({ signal }) => fetchRagEvalRuns(signal),
    retry: 0,
  });

  const activeRunId = selectedRunId ?? overviewQuery.data?.latest_run?.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["rag-eval", "run", activeRunId],
    queryFn: ({ signal }) => fetchRagEvalRunDetail(activeRunId as number, signal),
    enabled: activeRunId !== null,
    retry: 0,
  });

  const compareQuery = useQuery({
    queryKey: ["rag-eval", "run", compareRunId],
    queryFn: ({ signal }) => fetchRagEvalRunDetail(compareRunId as number, signal),
    enabled: compareRunId !== null && compareRunId !== activeRunId,
    retry: 0,
  });

  const queriesQuery = useQuery({
    queryKey: ["rag-eval", "queries", activeRunId, abFilter],
    queryFn: ({ signal }) =>
      fetchRagEvalQueries(activeRunId as number, abFilter || undefined, signal),
    enabled: activeRunId !== null,
    retry: 0,
  });

  const overallModes = useMemo(
    () =>
      (detailQuery.data?.metrics ?? []).filter(
        (m) =>
          m.scope === "overall" &&
          m.mode !== "answer_eval" &&
          m.mode !== "paired_stats" &&
          m.mode !== "rrf_sweep"
      ),
    [detailQuery.data]
  );

  const rrfSweepMetric = useMemo(
    () =>
      (detailQuery.data?.metrics ?? []).find(
        (m) => m.scope === "overall" && m.mode === "rrf_sweep"
      ) ?? null,
    [detailQuery.data]
  );

  const pairedStatsMetric = useMemo(
    () =>
      (detailQuery.data?.metrics ?? []).find(
        (m) => m.scope === "overall" && m.mode === "paired_stats"
      ) ?? null,
    [detailQuery.data]
  );

  const regMetrics = useMemo(
    () =>
      (detailQuery.data?.metrics ?? []).filter(
        (m) => m.scope.startsWith("reg:") && m.mode === "hybrid_rrf_reranked"
      ),
    [detailQuery.data]
  );

  const ansMetric = useMemo(
    () =>
      (detailQuery.data?.metrics ?? []).find(
        (m) => m.scope === "overall" && m.mode === "answer_eval"
      ) ?? null,
    [detailQuery.data]
  );

  const catMetrics = useMemo(
    () =>
      (detailQuery.data?.metrics ?? []).filter(
        (m) => m.scope.startsWith("cat:") && m.mode === "hybrid_rrf_reranked"
      ),
    [detailQuery.data]
  );

  const chartData = useMemo(
    () =>
      overallModes.map((m) => ({
        name: humanizeToken(m.mode),
        recall_5: Number(m.recall_at_5.toFixed(3)),
        recall_10: Number(m.recall_at_10.toFixed(3)),
        mrr_10: Number(m.mrr_at_10.toFixed(3)),
        ndcg_10: Number(m.ndcg_at_10.toFixed(3)),
        latency_ms: Number((m.median_latency_ms ?? 0).toFixed(1)),
      })),
    [overallModes]
  );

  const activeRun = detailQuery.data?.run ?? overviewQuery.data?.latest_run ?? null;
  const extraAns = (ansMetric?.extra ?? {}) as Record<string, unknown>;
  const abstention = (extraAns.abstention ?? {}) as Record<string, number>;
  const effectiveAbstention = (extraAns.effective_abstention ?? {}) as Record<string, number>;
  const gateAbstainedCount =
    typeof extraAns.gate_abstained_count === "number"
      ? extraAns.gate_abstained_count
      : (abstention.tp ?? 0) + (abstention.fp ?? 0);
  const llmAbstainedCount =
    typeof extraAns.llm_abstained_count === "number"
      ? extraAns.llm_abstained_count
      : (queriesQuery.data?.answers ?? []).filter((a) => a.abstention_source === "llm_abstained")
          .length;
  const bestMode =
    overallModes.length > 0
      ? [...overallModes].sort((a, b) => b.ndcg_at_10 - a.ndcg_at_10)[0]
      : null;

  const baseModesMap = useMemo(() => {
    const map = new Map<string, (typeof overallModes)[number]>();
    for (const m of compareQuery.data?.metrics ?? []) {
      if (
        m.scope === "overall" &&
        m.mode !== "answer_eval" &&
        m.mode !== "paired_stats" &&
        m.mode !== "rrf_sweep"
      ) {
        map.set(m.mode, m);
      }
    }
    return map;
  }, [compareQuery.data]);

  const rrfSweepExtra = (rrfSweepMetric?.extra ?? {}) as Record<string, unknown>;
  const rrfSweepRows = (rrfSweepExtra.results ?? []) as Array<{
    label?: string;
    is_adaptive?: boolean;
    dense_weight: number;
    sparse_weight: number;
    n_queries: number;
    overall_ndcg10: number;
    overall_mrr10: number;
    overall_r5: number;
    overall_r10: number;
    category_ndcg10: Record<string, number>;
  }>;

  const pairedComparisons = (
    ((pairedStatsMetric?.extra ?? {}) as Record<string, unknown>).comparisons ?? []
  ) as Array<{
    mode_a: string;
    mode_b: string;
    n_pairs: number;
    ndcg10: {
      mean_delta: number;
      ci_95_low: number;
      ci_95_high: number;
      wins_a: number;
      wins_b: number;
      ties: number;
      p_value: number;
      p_holm?: number;
    };
    mrr10: { mean_delta: number };
  }>;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-accent" aria-hidden="true" />
            <h2 className="text-lg font-semibold tracking-tight text-ink-primary">
              Real-World Automated RAG Evaluation
            </h2>
          </div>
          <p className="mt-0.5 text-xs text-ink-muted">
            Controlled retrieval ablation (Dense pgvector, SQL Okapi BM25, RRF, Reranked), citation
            validation, abstention matrix, and faithfulness scoring on live FinNews documents. Cost:
            ₹0.
          </p>
        </div>
        {activeRun ? (
          <div className="flex items-center gap-2">
            <a
              href={getRagEvalExportUrl(activeRun.id, "json")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-hover"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Export JSON
            </a>
            <a
              href={getRagEvalExportUrl(activeRun.id, "csv")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-hover"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Export CSV
            </a>
          </div>
        ) : null}
      </div>

      {overviewQuery.isLoading ? (
        <LoadingSkeleton rows={2} />
      ) : overviewQuery.isError ? (
        <ErrorState error={overviewQuery.error} onRetry={() => void overviewQuery.refetch()} />
      ) : (
        <section aria-label="RAG evaluation overview" className="grid grid-cols-2 gap-3 lg:grid-cols-6">
          {[
            { label: "Corpus Docs", val: activeRun?.corpus_doc_count ?? 0 },
            { label: "Queries", val: activeRun?.total_queries ?? 0 },
            { label: "Best nDCG@10", val: bestMode ? fmt(bestMode.ndcg_at_10) : "N/A" },
            {
              label: "Citation Valid %",
              val:
                extraAns.citation_validity_rate !== undefined
                  ? `${(Number(extraAns.citation_validity_rate) * 100).toFixed(1)}%`
                  : "N/A",
            },
            {
              label: "Abstention Recall",
              val:
                abstention.recall !== undefined
                  ? `${(Number(abstention.recall) * 100).toFixed(1)}%`
                  : "N/A",
            },
            { label: "Cost", val: `₹${activeRun?.cost_inr ?? 0}` },
          ].map((k) => (
            <Card key={k.label} className="p-3.5">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                {k.label}
              </p>
              <p className="mt-1.5 font-mono text-lg font-semibold text-ink-primary">{k.val}</p>
            </Card>
          ))}
        </section>
      )}

      {activeRun ? (
        <Card>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-semibold text-ink-primary">
                Run: <span className="font-mono text-xs">{activeRun.run_uid}</span>
              </h3>
              <Badge tone={STATUS_TONE[activeRun.status] ?? "neutral"}>
                {humanizeToken(activeRun.status)}
              </Badge>
              <Badge tone="info">{activeRun.dataset_version}</Badge>
              {activeRun.corpus_doc_count < 100 ? (
                <Badge tone="warning">
                  Small corpus baseline (N={activeRun.corpus_doc_count})
                </Badge>
              ) : null}
            </div>
            <span className="text-[11px] text-ink-muted">
              Tokens: {activeRun.total_tokens.toLocaleString()} · Updated{" "}
              {formatDateTime(activeRun.created_at)}
            </span>
          </div>
          {(runsQuery.data?.items.length ?? 0) > 1 ? (
            <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-border-subtle pt-2.5 text-xs">
              <span className="text-ink-muted">Compare against baseline run:</span>
              <select
                aria-label="Compare against baseline run"
                value={compareRunId ?? ""}
                onChange={(e) => setCompareRunId(e.target.value ? Number(e.target.value) : null)}
                className="rounded border border-border-subtle bg-surface-elevated px-2 py-1 text-xs"
              >
                <option value="">None</option>
                {(runsQuery.data?.items ?? [])
                  .filter((r) => r.id !== activeRun.id && r.status === "completed")
                  .map((r) => (
                    <option key={r.id} value={r.id}>
                      #{r.id} · {r.run_uid} (N={r.corpus_doc_count})
                    </option>
                  ))}
              </select>
            </div>
          ) : null}
        </Card>
      ) : (
        <EmptyState
          title="No RAG evaluation runs yet"
          description="Dispatch .github/workflows/rag-evaluation.yml to populate real Neon RAG evaluation metrics."
        />
      )}

      {/* Retrieval Mode Ablation Table & Chart */}
      {overallModes.length > 0 ? (
        <>
          <Card>
            <h3 className="mb-3 text-sm font-semibold text-ink-primary">
              Retrieval Mode Ablation (Answerable Real-World Queries)
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[10px] uppercase tracking-wider text-ink-muted">
                    <th className="py-2 pr-3">Mode</th>
                    <th className="py-2 pr-3 text-right">n</th>
                    <th className="py-2 pr-3 text-right">Recall@5 (95% CI)</th>
                    <th className="py-2 pr-3 text-right">Recall@10</th>
                    <th className="py-2 pr-3 text-right">MRR@10</th>
                    <th className="py-2 pr-3 text-right">nDCG@5</th>
                    <th className="py-2 pr-3 text-right">nDCG@10</th>
                    <th className="py-2 pr-3 text-right">Hit@1 / @5</th>
                    <th className="py-2 text-right">Med / p95 ms</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle">
                  {overallModes.map((m) => {
                    const base = baseModesMap.get(m.mode);
                    return (
                      <tr key={m.mode}>
                        <td className="py-2 pr-3 font-medium text-ink-primary">
                          {humanizeToken(m.mode)}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">{m.n_queries}</td>
                        <td className="py-2 pr-3 text-right font-mono font-semibold text-accent-strong">
                          {fmt(m.recall_at_5)}
                          {m.recall_at_5_ci_low !== null && m.recall_at_5_ci_high !== null
                            ? ` (${m.recall_at_5_ci_low.toFixed(2)}–${m.recall_at_5_ci_high.toFixed(2)})`
                            : ""}
                          {base ? (
                            <span className="block text-[10px] font-normal text-ink-muted">
                              Δ {fmtDelta(m.recall_at_5, base.recall_at_5)}
                            </span>
                          ) : null}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">
                          {fmt(m.recall_at_10)}
                          {base ? (
                            <span className="block text-[10px] text-ink-muted">
                              Δ {fmtDelta(m.recall_at_10, base.recall_at_10)}
                            </span>
                          ) : null}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">
                          {fmt(m.mrr_at_10)}
                          {base ? (
                            <span className="block text-[10px] text-ink-muted">
                              Δ {fmtDelta(m.mrr_at_10, base.mrr_at_10)}
                            </span>
                          ) : null}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">{fmt(m.ndcg_at_5)}</td>
                        <td className="py-2 pr-3 text-right font-mono">
                          {fmt(m.ndcg_at_10)}
                          {base ? (
                            <span className="block text-[10px] text-ink-muted">
                              Δ {fmtDelta(m.ndcg_at_10, base.ndcg_at_10)}
                            </span>
                          ) : null}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">
                          {fmt(m.hit_at_1, 2)} / {fmt(m.hit_at_5, 2)}
                          {base ? (
                            <span className="block text-[10px] text-ink-muted">
                              ΔH@1 {fmtDelta(m.hit_at_1, base.hit_at_1, 2)}
                            </span>
                          ) : null}
                        </td>
                        <td className="py-2 text-right font-mono">
                          {fmt(m.median_latency_ms, 1)} / {fmt(m.p95_latency_ms, 1)}
                          {base ? (
                            <span className="block text-[10px] text-ink-muted">
                              Δ {fmtDelta(m.median_latency_ms, base.median_latency_ms, 1)} ms
                            </span>
                          ) : null}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card>
              <h3 className="mb-3 text-sm font-semibold text-ink-primary">
                Retrieval Quality by Mode
              </h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                    <YAxis domain={[0, 1]} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="recall_5" name="Recall@5" fill="#2563eb" />
                    <Bar dataKey="mrr_10" name="MRR@10" fill="#10b981" />
                    <Bar dataKey="ndcg_10" name="nDCG@10" fill="#f59e0b" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card>
              <h3 className="mb-3 text-sm font-semibold text-ink-primary">
                Abstention Confusion Matrix &amp; Judge Summary
              </h3>
              <div className="grid grid-cols-2 gap-3 text-center text-xs">
                {[
                  { label: "TP (Correct Abstain)", val: abstention.tp ?? 0, tone: "text-emerald-500" },
                  { label: "TN (Correct Answer)", val: abstention.tn ?? 0, tone: "text-emerald-500" },
                  { label: "FP (Over-Abstain)", val: abstention.fp ?? 0, tone: "text-amber-500" },
                  { label: "FN (False Answer)", val: abstention.fn ?? 0, tone: "text-rose-500" },
                ].map((c) => (
                  <div key={c.label} className="rounded-lg border border-border-subtle p-3">
                    <p className="text-[10px] uppercase text-ink-muted">{c.label}</p>
                    <p className={`mt-1 font-mono text-2xl font-bold ${c.tone}`}>{c.val}</p>
                  </div>
                ))}
              </div>
              <div className="mt-3 flex flex-wrap gap-4 text-[11px] text-ink-muted">
                <span>
                  <strong className="text-ink-primary">gate_abstained:</strong>{" "}
                  {gateAbstainedCount}
                </span>
                <span>
                  <strong className="text-ink-primary">llm_abstained:</strong>{" "}
                  {llmAbstainedCount}
                </span>
                {effectiveAbstention.recall !== undefined ? (
                  <span>
                    <strong className="text-ink-primary">Effective Recall:</strong>{" "}
                    {(Number(effectiveAbstention.recall) * 100).toFixed(1)}%
                  </span>
                ) : null}
                {typeof extraAns.unseen_abstention_recall === "number" ? (
                  <span>
                    <strong className="text-ink-primary">P22 Unseen Recall:</strong>{" "}
                    {(Number(extraAns.unseen_abstention_recall) * 100).toFixed(1)}% (
                    {String(extraAns.unseen_abstention_tp ?? 0)}/
                    {String(extraAns.unseen_abstention_total ?? 0)})
                  </span>
                ) : null}
                {typeof extraAns.v3_unseen_abstention_recall === "number" ? (
                  <span>
                    <strong className="text-ink-primary">V3 Held-Out Recall:</strong>{" "}
                    {(Number(extraAns.v3_unseen_abstention_recall) * 100).toFixed(1)}% (
                    {String(extraAns.v3_unseen_abstention_tp ?? 0)}/
                    {String(extraAns.v3_unseen_abstention_total ?? 0)})
                  </span>
                ) : null}
                {typeof extraAns.v4_unseen_abstention_recall === "number" ? (
                  <span>
                    <strong className="text-ink-primary">V4 Held-Out Recall:</strong>{" "}
                    {(Number(extraAns.v4_unseen_abstention_recall) * 100).toFixed(1)}% (
                    {String(extraAns.v4_unseen_abstention_tp ?? 0)}/
                    {String(extraAns.v4_unseen_abstention_total ?? 0)})
                  </span>
                ) : null}
                {typeof extraAns.v5_unseen_abstention_recall === "number" ? (
                  <span>
                    <strong className="text-ink-primary">V5 Held-Out Recall:</strong>{" "}
                    {(Number(extraAns.v5_unseen_abstention_recall) * 100).toFixed(1)}% (
                    {String(extraAns.v5_unseen_abstention_tp ?? 0)}/
                    {String(extraAns.v5_unseen_abstention_total ?? 0)})
                  </span>
                ) : null}
                <span>
                  Faithfulness:{" "}
                  <strong className="text-ink-primary">
                    {fmt(extraAns.avg_faithfulness as number | null, 3)}
                  </strong>
                </span>
                <span>
                  Relevance:{" "}
                  <strong className="text-ink-primary">
                    {fmt(extraAns.avg_relevance as number | null, 3)}
                  </strong>
                </span>
                <span>
                  Metadata-only false answers:{" "}
                  <strong className="text-ink-primary">
                    {String(extraAns.metadata_only_false_answers ?? 0)} /{" "}
                    {String(extraAns.metadata_only_traps ?? 0)}
                  </strong>
                </span>
              </div>
              <p className="mt-1 text-[10px] text-ink-muted">
                {String(extraAns.judge_note ?? "Single-family Gemini judge.")}
              </p>
            </Card>
          </div>
        </>
      ) : null}

      {/* Weighted RRF Ablation Sweep (v3+) */}
      {rrfSweepRows.length > 0 ? (
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-ink-primary">
            Weighted RRF Ablation Sweep (Dense vs Sparse Modality Weights)
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[740px] text-left text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-[10px] uppercase text-ink-muted">
                  <th className="py-1.5 pr-3">Weights (D : S)</th>
                  <th className="py-1.5 pr-3 text-right">nDCG@10</th>
                  <th className="py-1.5 pr-3 text-right">MRR@10</th>
                  <th className="py-1.5 pr-3 text-right">R@5 / R@10</th>
                  <th className="py-1.5 pr-3 text-right">Paraphrase</th>
                  <th className="py-1.5 pr-3 text-right">Temporal</th>
                  <th className="py-1.5 text-right">Entity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {rrfSweepRows.map((row) => (
                  <tr
                    key={row.label ?? `${row.dense_weight}-${row.sparse_weight}`}
                    className={row.is_adaptive ? "bg-emerald-500/10" : undefined}
                  >
                    <td className="py-1.5 pr-3 font-mono font-medium text-ink-primary">
                      {row.is_adaptive
                        ? "Adaptive (2.0:0.5 / 1.0:1.0)"
                        : `${row.dense_weight.toFixed(1)} : ${row.sparse_weight.toFixed(1)}`}
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">
                      {fmt(row.overall_ndcg10)}
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">
                      {fmt(row.overall_mrr10)}
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">
                      {fmt(row.overall_r5)} / {fmt(row.overall_r10)}
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">
                      {fmt(row.category_ndcg10.semantic_paraphrase)}
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">
                      {fmt(row.category_ndcg10.temporal_recency)}
                    </td>
                    <td className="py-1.5 text-right font-mono">
                      {fmt(row.category_ndcg10.entity_lookup)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-[10px] text-ink-muted">
            {typeof rrfSweepExtra.adaptive_queries_count === "number"
              ? `Intent-aware router: ${String(rrfSweepExtra.adaptive_queries_count)} paraphrase queries at 2.0:0.5, ${String(rrfSweepExtra.balanced_queries_count ?? 0)} anchored queries at 1.0:1.0. `
              : ""}
            Static dense-heavy weights trade paraphrase gains for temporal/entity regressions
            (&gt; 0.015), whereas adaptive dynamic routing preserves every category.
          </p>
        </Card>
      ) : null}

      {/* Paired Statistical Comparisons (v2+) */}
      {pairedComparisons.length > 0 ? (
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-ink-primary">
            Paired Statistical Comparisons (Bootstrap 95% CI, Exact Sign Test &amp; Holm-Bonferroni)
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px] text-left text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-[10px] uppercase text-ink-muted">
                  <th className="py-1.5 pr-3">Comparison (A − B)</th>
                  <th className="py-1.5 pr-3 text-right">n</th>
                  <th className="py-1.5 pr-3 text-right">Δ nDCG@10 (95% CI)</th>
                  <th className="py-1.5 pr-3 text-right">Δ MRR@10</th>
                  <th className="py-1.5 pr-3 text-right">W / L / T</th>
                  <th className="py-1.5 text-right">p (Holm)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {pairedComparisons.map((c) => (
                  <tr key={`${c.mode_a}-${c.mode_b}`}>
                    <td className="py-1.5 pr-3 font-medium text-ink-primary">
                      {humanizeToken(c.mode_a)} − {humanizeToken(c.mode_b)}
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">{c.n_pairs}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">
                      {c.ndcg10.mean_delta >= 0 ? "+" : ""}
                      {c.ndcg10.mean_delta.toFixed(4)} [{c.ndcg10.ci_95_low.toFixed(3)},{" "}
                      {c.ndcg10.ci_95_high.toFixed(3)}]
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">
                      {c.mrr10.mean_delta >= 0 ? "+" : ""}
                      {c.mrr10.mean_delta.toFixed(4)}
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">
                      {c.ndcg10.wins_a}/{c.ndcg10.wins_b}/{c.ndcg10.ties}
                    </td>
                    <td className="py-1.5 text-right font-mono">
                      {fmt(c.ndcg10.p_holm ?? c.ndcg10.p_value, 4)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : null}

      {/* Per-Regulator Breakdown (v2+) */}
      {regMetrics.length > 0 ? (
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-ink-primary">
            Per-Regulator Retrieval Breakdown (Hybrid RRF + Reranked)
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-[10px] uppercase text-ink-muted">
                  <th className="py-1.5 pr-3">Regulator</th>
                  <th className="py-1.5 pr-3 text-right">n</th>
                  <th className="py-1.5 pr-3 text-right">Recall@5</th>
                  <th className="py-1.5 pr-3 text-right">MRR@10</th>
                  <th className="py-1.5 text-right">nDCG@10</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {regMetrics.map((m) => (
                  <tr key={m.scope}>
                    <td className="py-1.5 pr-3 font-medium text-ink-primary">
                      {m.scope.replace("reg:", "")}
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">{m.n_queries}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{fmt(m.recall_at_5)}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{fmt(m.mrr_at_10)}</td>
                    <td className="py-1.5 text-right font-mono">{fmt(m.ndcg_at_10)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : null}

      {/* Per-Category Breakdown */}
      {catMetrics.length > 0 ? (
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-ink-primary">
            Per-Category Retrieval Breakdown (Hybrid RRF + Reranked)
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-[10px] uppercase text-ink-muted">
                  <th className="py-1.5 pr-3">Category</th>
                  <th className="py-1.5 pr-3 text-right">n</th>
                  <th className="py-1.5 pr-3 text-right">Recall@5</th>
                  <th className="py-1.5 pr-3 text-right">MRR@10</th>
                  <th className="py-1.5 text-right">nDCG@10</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {catMetrics.map((m) => (
                  <tr key={m.scope}>
                    <td className="py-1.5 pr-3 font-medium text-ink-primary">
                      {humanizeToken(m.scope.replace("cat:", ""))}
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">{m.n_queries}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{fmt(m.recall_at_5)}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{fmt(m.mrr_at_10)}</td>
                    <td className="py-1.5 text-right font-mono">{fmt(m.ndcg_at_10)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : null}

      {/* Answer Quality & Abstention Inspector */}
      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-ink-primary">
            Query-Level Answer, Citation &amp; Abstention Inspector
          </h3>
          <select
            aria-label="Filter by abstention label"
            value={abFilter}
            onChange={(e) => setAbFilter(e.target.value)}
            className="rounded border border-border-subtle bg-surface-elevated px-2 py-1 text-xs"
          >
            <option value="">All labels</option>
            <option value="TP">TP — Correct Abstention</option>
            <option value="TN">TN — Correct Answer</option>
            <option value="FP">FP — Over-Abstention</option>
            <option value="FN">FN — Failed to Abstain</option>
          </select>
        </div>
        {!queriesQuery.data?.answers.length ? (
          <EmptyState
            title="No answer records for this filter"
            description="Select a completed evaluation run or clear the filter."
          />
        ) : (
          <div className="max-h-96 overflow-y-auto">
            <table className="w-full min-w-[780px] text-left text-xs">
              <thead className="sticky top-0 bg-surface text-[10px] uppercase text-ink-muted">
                <tr className="border-b border-border-subtle">
                  <th className="py-2 pr-2">Query</th>
                  <th className="py-2 pr-2">Result</th>
                  <th className="py-2 pr-2">Source</th>
                  <th className="py-2 pr-2">Status</th>
                  <th className="py-2 pr-2 text-right">Cites</th>
                  <th className="py-2 pr-2 text-right">Faith</th>
                  <th className="py-2">Question / Judge Rationale</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {queriesQuery.data.answers.map((a) => (
                  <tr key={a.query_key}>
                    <td className="py-2 pr-2 font-mono text-[11px]">{a.query_key}</td>
                    <td className="py-2 pr-2">
                      <Badge tone={ABSTENTION_TONE[a.abstention_label] ?? "neutral"}>
                        {a.abstention_label}
                      </Badge>
                    </td>
                    <td className="py-2 pr-2">
                      <Badge tone={SOURCE_TONE[a.abstention_source ?? "answered"] ?? "neutral"}>
                        {a.abstention_source ?? "answered"}
                      </Badge>
                    </td>
                    <td className="py-2 pr-2 font-mono text-[10px]">{a.answer_status}</td>
                    <td className="py-2 pr-2 text-right font-mono">
                      {a.citation_valid}/{a.citation_total}
                    </td>
                    <td className="py-2 pr-2 text-right font-mono">
                      {fmt(a.faithfulness_score, 2)}
                    </td>
                    <td className="py-2 text-ink-secondary">
                      <span className="font-medium text-ink-primary">{a.query_text}</span>
                      {a.judge_rationale ? (
                        <span className="block text-[11px] text-ink-muted">
                          Judge: {a.judge_rationale}
                        </span>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Run History */}
      <Card>
        <div className="mb-3 flex items-center gap-2">
          <History className="h-4 w-4 text-accent" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-ink-primary">RAG Evaluation Run History</h3>
        </div>
        {!runsQuery.data?.items.length ? (
          <EmptyState title="No runs yet" description="Completed runs will appear here." />
        ) : (
          <ul className="divide-y divide-border-subtle text-xs">
            {runsQuery.data.items.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <button
                  type="button"
                  onClick={() => setSelectedRunId(r.id)}
                  className="text-left font-medium text-ink-primary hover:text-accent-strong"
                >
                  <span className="font-mono">{r.run_uid}</span> · N={r.corpus_doc_count} docs ·{" "}
                  {r.completed_queries}/{r.total_queries} queries
                </button>
                <div className="flex items-center gap-2">
                  <Badge tone={STATUS_TONE[r.status] ?? "neutral"}>
                    {humanizeToken(r.status)}
                  </Badge>
                  <span className="text-[11px] text-ink-muted">{formatDateTime(r.created_at)}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
