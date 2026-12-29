import { apiClient } from "./apiClient";

export type BenchmarkStage = "smoke10" | "pilot30" | "full450" | "finnews17";

export interface BenchmarkCandidateModel {
  model_key: string;
  model_id: string;
  display_name: string;
  model_type: "lexicon" | "transformer" | "gemini_cloud";
  three_class: boolean;
  license: string;
  eligible_default: boolean;
}

export interface BenchmarkRunSummary {
  id: number;
  run_uid: string;
  stage: BenchmarkStage;
  dataset_id: string;
  dataset_hash: string;
  code_version: string;
  status: string;
  execution_backend: string;
  selected_models: string[];
  current_model: string | null;
  total_samples: number;
  completed_samples: number;
  progress_percent: number;
  successful_predictions: number;
  failed_predictions: number;
  api_quota_errors: number;
  resumed_from_run_id: number | null;
  workflow_run_id: string | null;
  error_message: string | null;
  notes: string | null;
  duration_seconds: number | null;
  started_at: string | null;
  completed_at: string | null;
  updated_at: string | null;
  created_at: string | null;
}

export interface BenchmarkModelRow {
  model_key: string;
  model_id: string;
  display_name: string;
  model_version: string | null;
  model_type: string;
  three_class: boolean;
  status: string;
  samples_completed: number;
  samples_total: number;
  successful_predictions: number;
  failed_predictions: number;
  success_rate_percent: number | null;
  api_quota_errors: number;
  prompt_tokens: number;
  output_tokens: number;
  total_tokens: number;
  peak_ram_mb: number | null;
  download_size_mb: number | null;
  load_time_seconds: number | null;
  cost_inr: number;
  license: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface BenchmarkMetricRow {
  model_key: string;
  split_name: string;
  n_samples: number;
  accuracy: number;
  macro_precision: number;
  macro_recall: number;
  macro_f1: number;
  macro_f1_ci_low: number | null;
  macro_f1_ci_high: number | null;
  weighted_f1: number;
  balanced_accuracy: number;
  mcc: number;
  pos_f1: number | null;
  neg_f1: number | null;
  neu_f1: number | null;
  median_latency_ms: number | null;
  p95_latency_ms: number | null;
  roc_auc_ovr: number | null;
  log_loss: number | null;
  brier_score: number | null;
  ece: number | null;
  confusion_matrix: Record<string, Record<string, number>>;
  per_class: Record<string, { precision: number; recall: number; f1: number; support: number }>;
  pairwise_stats: Array<Record<string, unknown>>;
}

export interface BenchmarkOverviewResponse {
  trigger_configured: boolean;
  secret_gate_configured: boolean;
  github_dispatch_configured: boolean;
  execution_architecture: string;
  transformers_on_render: boolean;
  paid_fallback_enabled: boolean;
  candidate_models: BenchmarkCandidateModel[];
  stages: Record<string, number>;
  summary: {
    total_candidate_models: number;
    successfully_evaluated_models: number;
    pending_or_blocked_models: number;
    failed_models: number;
    dataset_size: number;
    latest_benchmark_date: string | null;
    latest_benchmark_status: string;
    is_running: boolean;
  };
  latest_run: BenchmarkRunSummary | null;
}

export interface BenchmarkRunDetailResponse {
  run: BenchmarkRunSummary;
  models: BenchmarkModelRow[];
  metrics: BenchmarkMetricRow[];
}

export interface BenchmarkErrorItem {
  model_key: string;
  sample_id: string;
  sample_text: string;
  true_label: string;
  predicted_label: string;
  error_category: string;
  probabilities: Record<string, number> | null;
  rationale: string | null;
}

export async function fetchBenchmarkOverview(
  signal?: AbortSignal
): Promise<BenchmarkOverviewResponse> {
  const { data } = await apiClient.get<BenchmarkOverviewResponse>("/api/v1/benchmark/overview", {
    signal,
  });
  return data;
}

export async function fetchBenchmarkRuns(
  signal?: AbortSignal
): Promise<{ items: BenchmarkRunSummary[]; total: number }> {
  const { data } = await apiClient.get<{ items: BenchmarkRunSummary[]; total: number }>(
    "/api/v1/benchmark/runs",
    { signal }
  );
  return data;
}

export async function fetchBenchmarkRunDetail(
  runId: string | number,
  signal?: AbortSignal
): Promise<BenchmarkRunDetailResponse> {
  const { data } = await apiClient.get<BenchmarkRunDetailResponse>(
    `/api/v1/benchmark/runs/${encodeURIComponent(String(runId))}`,
    { signal }
  );
  return data;
}

export async function fetchBenchmarkErrors(
  runId: string | number,
  modelKey?: string,
  errorCategory?: string,
  signal?: AbortSignal
): Promise<{ total: number; items: BenchmarkErrorItem[] }> {
  const params: Record<string, string | number> = { limit: 100 };
  if (modelKey) params.model_key = modelKey;
  if (errorCategory) params.error_category = errorCategory;
  const { data } = await apiClient.get<{ total: number; items: BenchmarkErrorItem[] }>(
    `/api/v1/benchmark/runs/${encodeURIComponent(String(runId))}/errors`,
    { params, signal }
  );
  return data;
}

export async function triggerBenchmarkRun(
  payload: {
    stage: BenchmarkStage;
    models: string[];
    resume_from_run_id?: number;
    confirm_full_450_quota?: boolean;
  },
  secretHeader: string
): Promise<{ accepted: boolean; message: string; run?: BenchmarkRunSummary }> {
  // Secret is transmitted strictly in the request header — NEVER stored in localStorage.
  const { data } = await apiClient.post<{
    accepted: boolean;
    message: string;
    run?: BenchmarkRunSummary;
  }>("/api/v1/benchmark/runs/trigger", payload, {
    headers: { "X-Benchmark-Secret": secretHeader },
  });
  return data;
}

export interface BenchmarkPredictionItem {
  model_key: string;
  sample_id: string;
  true_label: string | null;
  predicted_label: string | null;
  is_correct: boolean | null;
  latency_ms: number | null;
  probabilities: Record<string, number> | null;
  evidence_phrase: string | null;
  rationale: string | null;
  status: string;
  error_category: string | null;
}

export async function fetchBenchmarkPredictions(
  runId: string | number,
  modelKey?: string,
  limit = 200,
  signal?: AbortSignal
): Promise<{ total: number; items: BenchmarkPredictionItem[] }> {
  const params: Record<string, string | number> = { limit };
  if (modelKey) params.model_key = modelKey;
  const { data } = await apiClient.get<{ total: number; items: BenchmarkPredictionItem[] }>(
    `/api/v1/benchmark/runs/${encodeURIComponent(String(runId))}/predictions`,
    { params, signal }
  );
  return data;
}

export function getBenchmarkExportUrl(runId: string | number, format: "json" | "csv"): string {
  const base = (import.meta.env.VITE_API_BASE_URL?.trim() || "").replace(/\/+$/, "");
  return `${base}/api/v1/benchmark/runs/${encodeURIComponent(String(runId))}/export?format=${format}`;
}
