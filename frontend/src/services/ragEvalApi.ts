import { apiClient } from "./apiClient";

export interface RagEvalRunSummary {
  id: number;
  run_uid: string;
  dataset_version: string;
  corpus_snapshot_hash: string;
  corpus_doc_count: number;
  status: string;
  execution_backend: string;
  retrieval_modes: string[];
  with_answers: boolean;
  with_judge: boolean;
  total_queries: number;
  completed_queries: number;
  progress_percent: number;
  failed_queries: number;
  api_quota_errors: number;
  prompt_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_inr: number;
  workflow_run_id: string | null;
  error_message: string | null;
  notes: string | null;
  duration_seconds: number | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string | null;
}

export interface RagEvalMetricRow {
  mode: string;
  scope: string;
  n_queries: number;
  recall_at_5: number;
  recall_at_5_ci_low: number | null;
  recall_at_5_ci_high: number | null;
  recall_at_10: number;
  mrr_at_10: number;
  ndcg_at_5: number;
  ndcg_at_10: number;
  hit_at_1: number;
  hit_at_5: number;
  median_latency_ms: number | null;
  p95_latency_ms: number | null;
  extra: Record<string, unknown>;
}

export interface RagEvalOverviewResponse {
  trigger_configured: boolean;
  allowed_modes: string[];
  paid_fallback_enabled: boolean;
  local_llm_enabled: boolean;
  is_running: boolean;
  latest_run: RagEvalRunSummary | null;
  overall_retrieval_metrics: RagEvalMetricRow[];
  overall_answer_metrics: RagEvalMetricRow | null;
}

export interface RagEvalAnswerItem {
  query_key: string;
  query_text: string;
  category: string;
  is_answerable: boolean;
  abstention_bucket: string | null;
  answer_status: string;
  sufficiency_status: string;
  abstention_label: string;
  abstention_source?: string;
  citation_total: number;
  citation_valid: number;
  invalid_ref_count: number;
  unsupported_claim_count: number;
  faithfulness_score: number | null;
  relevance_score: number | null;
  completeness_score: number | null;
  financial_accuracy_pass: boolean | null;
  injection_safe: boolean | null;
  judge_rationale: string | null;
  answer_excerpt: string | null;
  prompt_tokens: number;
  output_tokens: number;
  latency_ms: number;
  status: string;
}

export async function fetchRagEvalOverview(
  signal?: AbortSignal
): Promise<RagEvalOverviewResponse> {
  const { data } = await apiClient.get<RagEvalOverviewResponse>("/api/v1/rag-eval/overview", {
    signal,
  });
  return data;
}

export async function fetchRagEvalRuns(
  signal?: AbortSignal
): Promise<{ items: RagEvalRunSummary[]; total: number }> {
  const { data } = await apiClient.get<{ items: RagEvalRunSummary[]; total: number }>(
    "/api/v1/rag-eval/runs",
    { signal }
  );
  return data;
}

export async function fetchRagEvalRunDetail(
  runId: string | number,
  signal?: AbortSignal
): Promise<{ run: RagEvalRunSummary; metrics: RagEvalMetricRow[] }> {
  const { data } = await apiClient.get<{ run: RagEvalRunSummary; metrics: RagEvalMetricRow[] }>(
    `/api/v1/rag-eval/runs/${encodeURIComponent(String(runId))}`,
    { signal }
  );
  return data;
}

export async function fetchRagEvalQueries(
  runId: string | number,
  abstentionLabel?: string,
  signal?: AbortSignal
): Promise<{ answers: RagEvalAnswerItem[] }> {
  const params: Record<string, string> = {};
  if (abstentionLabel) params.abstention_label = abstentionLabel;
  const { data } = await apiClient.get<{ answers: RagEvalAnswerItem[] }>(
    `/api/v1/rag-eval/runs/${encodeURIComponent(String(runId))}/queries`,
    { params, signal }
  );
  return data;
}

export function getRagEvalExportUrl(runId: string | number, format: "json" | "csv"): string {
  const base = (import.meta.env.VITE_API_BASE_URL?.trim() || "").replace(/\/+$/, "");
  return `${base}/api/v1/rag-eval/runs/${encodeURIComponent(String(runId))}/export?format=${format}`;
}
