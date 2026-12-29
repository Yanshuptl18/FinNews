import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FlaskConical,
  History,
  Loader2,
  Lock,
  Play,
} from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge, type BadgeTone } from "../components/ui/Badge";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import { parseApiError } from "../services/apiClient";
import {
  fetchBenchmarkErrors,
  fetchBenchmarkOverview,
  fetchBenchmarkRunDetail,
  fetchBenchmarkRuns,
  getBenchmarkExportUrl,
  triggerBenchmarkRun,
  type BenchmarkStage,
} from "../services/benchmarkApi";
import { formatDateTime, humanizeToken } from "../utils/format";

type SortKey = "macro_f1" | "accuracy" | "mcc" | "median_latency_ms";

const STATUS_TONE: Record<string, BadgeTone> = {
  completed: "success",
  completed_binary_only: "info",
  running: "info",
  queued: "info",
  partially_completed: "warning",
  blocked_no_api_key: "warning",
  quota_exhausted: "warning",
  failed: "danger",
  permission_denied: "danger",
  billing_required: "danger",
  pending: "neutral",
  stale_recovered: "warning",
};

function fmt(val: number | null | undefined, digits = 4): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "N/A";
  return val.toFixed(digits);
}

export function BenchmarkPage() {
  const queryClient = useQueryClient();
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [stage, setStage] = useState<BenchmarkStage>("smoke10");
  const [selectedModels, setSelectedModels] = useState<string[]>([
    "existing_lexicon",
    "prosus_finbert",
    "finbert_tone",
    "cardiff_roberta",
    "siebert_roberta",
    "gemini-3.5-flash-lite",
  ]);
  // Kept strictly in ephemeral React state — NEVER persisted to localStorage.
  const [triggerSecret, setTriggerSecret] = useState("");
  const [confirmQuota, setConfirmQuota] = useState(false);
  const [sortKey, setSortKey] = useState<SortKey>("macro_f1");
  const [errorModelFilter, setErrorModelFilter] = useState("");
  const [errorCatFilter, setErrorCatFilter] = useState("");
  const [triggerFeedback, setTriggerFeedback] = useState<{
    tone: "ok" | "err";
    text: string;
  } | null>(null);

  const overviewQuery = useQuery({
    queryKey: ["benchmark", "overview"],
    queryFn: ({ signal }) => fetchBenchmarkOverview(signal),
    retry: 0,
    refetchInterval: (q) => (q.state.data?.summary.is_running ? 5_000 : false),
  });

  const runsQuery = useQuery({
    queryKey: ["benchmark", "runs"],
    queryFn: ({ signal }) => fetchBenchmarkRuns(signal),
    retry: 0,
  });

  const activeRunId = selectedRunId ?? overviewQuery.data?.latest_run?.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["benchmark", "run", activeRunId],
    queryFn: ({ signal }) => fetchBenchmarkRunDetail(activeRunId as number, signal),
    enabled: activeRunId !== null,
    retry: 0,
    refetchInterval: (q) => {
      const st = q.state.data?.run.status;
      return st === "queued" || st === "running" ? 5_000 : false;
    },
  });

  const errorsQuery = useQuery({
    queryKey: ["benchmark", "errors", activeRunId, errorModelFilter, errorCatFilter],
    queryFn: ({ signal }) =>
      fetchBenchmarkErrors(
        activeRunId as number,
        errorModelFilter || undefined,
        errorCatFilter || undefined,
        signal
      ),
    enabled: activeRunId !== null,
    retry: 0,
  });

  const triggerMutation = useMutation({
    mutationFn: () =>
      triggerBenchmarkRun(
        {
          stage,
          models: selectedModels,
          confirm_full_450_quota: confirmQuota,
        },
        triggerSecret
      ),
    onSuccess: (res) => {
      setTriggerFeedback({ tone: "ok", text: res.message });
      setTriggerSecret("");
      if (res.run) setSelectedRunId(res.run.id);
      void queryClient.invalidateQueries({ queryKey: ["benchmark"] });
    },
    onError: (err) => {
      setTriggerFeedback({ tone: "err", text: parseApiError(err).message });
    },
  });

  const toggleModel = (key: string) => {
    setSelectedModels((prev) =>
      prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key]
    );
  };

  const detail = detailQuery.data;
  const overview = overviewQuery.data;
  const modelMap = useMemo(() => {
    const map = new Map<string, NonNullable<typeof detail>["models"][number]>();
    detail?.models.forEach((m) => map.set(m.model_key, m));
    return map;
  }, [detail]);

  // Primary split rows (exclude duplicate test_69 rows in main comparison table).
  const primaryMetrics = useMemo(() => {
    const rows = (detail?.metrics ?? []).filter((m) => m.split_name !== "test_69");
    return [...rows].sort((a, b) => {
      const av = a[sortKey] ?? -1;
      const bv = b[sortKey] ?? -1;
      return sortKey === "median_latency_ms" ? av - bv : bv - av;
    });
  }, [detail, sortKey]);

  const threeClassMetrics = useMemo(
    () => primaryMetrics.filter((m) => m.split_name !== "binary_300" && m.split_name !== "binary_subset"),
    [primaryMetrics]
  );

  const chartData = useMemo(
    () =>
      threeClassMetrics.map((m) => ({
        name: modelMap.get(m.model_key)?.display_name ?? m.model_key,
        macro_f1: Number(m.macro_f1.toFixed(3)),
        accuracy: Number(m.accuracy.toFixed(3)),
        pos_f1: m.pos_f1 ?? 0,
        neg_f1: m.neg_f1 ?? 0,
        neu_f1: m.neu_f1 ?? 0,
        latency_ms: m.median_latency_ms ?? 0,
        tokens: modelMap.get(m.model_key)?.total_tokens ?? 0,
        success_rate: modelMap.get(m.model_key)?.success_rate_percent ?? 0,
      })),
    [threeClassMetrics, modelMap]
  );

  const summary = overview?.summary;
  const activeRun = detail?.run ?? overview?.latest_run ?? null;
  const needsQuotaConfirm =
    stage === "full450" && selectedModels.some((m) => m.startsWith("gemini-"));

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <FlaskConical className="h-5 w-5 text-accent" aria-hidden="true" />
            <h2 className="text-lg font-semibold tracking-tight text-ink-primary">
              Cloud Sentiment Model Benchmark
            </h2>
          </div>
          <p className="mt-0.5 text-xs text-ink-muted">
            All Transformer &amp; Gemini evaluations execute on GitHub Actions cloud runners — never
            on Render Free (512 MB) or your local laptop. Target cost: ₹0.
          </p>
        </div>
        {activeRun ? (
          <div className="flex items-center gap-2">
            <a
              href={getBenchmarkExportUrl(activeRun.id, "json")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-hover"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Export JSON
            </a>
            <a
              href={getBenchmarkExportUrl(activeRun.id, "csv")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-hover"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Export CSV
            </a>
          </div>
        ) : null}
      </div>

      {/* A. Benchmark Overview */}
      {overviewQuery.isLoading ? (
        <LoadingSkeleton rows={2} />
      ) : overviewQuery.isError ? (
        <ErrorState error={overviewQuery.error} onRetry={() => void overviewQuery.refetch()} />
      ) : (
        <section aria-label="Benchmark overview statistics" className="grid grid-cols-2 gap-3 lg:grid-cols-6">
          {[
            { label: "Candidates", val: summary?.total_candidate_models ?? 0 },
            { label: "Evaluated", val: summary?.successfully_evaluated_models ?? 0 },
            { label: "Pending / Blocked", val: summary?.pending_or_blocked_models ?? 0 },
            { label: "Failed", val: summary?.failed_models ?? 0 },
            { label: "Dataset Size", val: summary?.dataset_size ?? 450 },
            {
              label: "Latest Status",
              val: humanizeToken(summary?.latest_benchmark_status ?? "none"),
            },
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

      {/* B. Secure Cloud Benchmark Trigger */}
      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-accent" aria-hidden="true" />
            <h3 className="text-sm font-semibold text-ink-primary">Start Cloud Benchmark</h3>
          </div>
          <Badge tone={overview?.trigger_configured ? "success" : "warning"}>
            {overview?.trigger_configured
              ? "Cloud dispatch configured"
              : "Awaiting Render secret setup"}
          </Badge>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="space-y-2">
            <label htmlFor="bench-stage" className="block text-xs font-medium text-ink-secondary">
              Evaluation Stage
            </label>
            <select
              id="bench-stage"
              value={stage}
              onChange={(e) => setStage(e.target.value as BenchmarkStage)}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-2 text-xs text-ink-primary"
            >
              <option value="smoke10">Smoke test (10 samples)</option>
              <option value="pilot30">Pilot (30 samples)</option>
              <option value="full450">Full evaluation (450 samples)</option>
              <option value="finnews17">Real FinNews corpus (17 docs, qualitative)</option>
            </select>

            <label htmlFor="bench-secret" className="block pt-2 text-xs font-medium text-ink-secondary">
              Benchmark Trigger Secret (never stored in browser)
            </label>
            <input
              id="bench-secret"
              type="password"
              autoComplete="off"
              value={triggerSecret}
              onChange={(e) => setTriggerSecret(e.target.value)}
              placeholder="Enter BENCHMARK_TRIGGER_SECRET"
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-2 text-xs text-ink-primary"
            />
          </div>

          <div className="lg:col-span-2">
            <p className="mb-2 text-xs font-medium text-ink-secondary">Candidate Models</p>
            <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
              {(overview?.candidate_models ?? []).map((m) => (
                <label
                  key={m.model_key}
                  htmlFor={`model-${m.model_key}`}
                  className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-border-subtle bg-surface-elevated/40 px-2.5 py-1.5 text-xs"
                >
                  <span className="flex items-center gap-2">
                    <input
                      id={`model-${m.model_key}`}
                      type="checkbox"
                      checked={selectedModels.includes(m.model_key)}
                      onChange={() => toggleModel(m.model_key)}
                    />
                    <span className="font-medium text-ink-primary">{m.display_name}</span>
                  </span>
                  <Badge tone={m.three_class ? "neutral" : "info"}>
                    {m.three_class ? "3-class" : "binary"}
                  </Badge>
                </label>
              ))}
            </div>

            {needsQuotaConfirm ? (
              <label
                htmlFor="confirm-gemini-quota"
                className="mt-3 flex items-center gap-2 text-xs text-amber-700 dark:text-amber-300"
              >
                <input
                  id="confirm-gemini-quota"
                  type="checkbox"
                  checked={confirmQuota}
                  onChange={(e) => setConfirmQuota(e.target.checked)}
                />
                I confirm Gemini free-tier RPD/TPM quota allows 450 requests (zero paid fallback).
              </label>
            ) : null}

            <div className="mt-3 flex flex-wrap items-center gap-3">
              <button
                id="btn-trigger-benchmark"
                type="button"
                disabled={
                  triggerMutation.isPending ||
                  !triggerSecret.trim() ||
                  selectedModels.length === 0 ||
                  (needsQuotaConfirm && !confirmQuota) ||
                  Boolean(overview?.summary.is_running)
                }
                onClick={() => {
                  setTriggerFeedback(null);
                  triggerMutation.mutate();
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white hover:bg-accent-strong disabled:cursor-not-allowed disabled:opacity-50"
              >
                {triggerMutation.isPending ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : (
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                Dispatch Cloud Benchmark
              </button>
              {triggerFeedback ? (
                <p
                  role="status"
                  className={`flex items-center gap-1.5 text-xs ${
                    triggerFeedback.tone === "ok"
                      ? "text-emerald-600 dark:text-emerald-400"
                      : "text-rose-600 dark:text-rose-400"
                  }`}
                >
                  {triggerFeedback.tone === "ok" ? (
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : (
                    <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  {triggerFeedback.text}
                </p>
              ) : null}
            </div>
          </div>
        </div>
      </Card>

      {/* C. Live Execution Status */}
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
              <Badge tone="neutral">{activeRun.stage}</Badge>
              <Badge tone="info">{humanizeToken(activeRun.execution_backend)}</Badge>
            </div>
            <span className="text-[11px] text-ink-muted">
              Updated {formatDateTime(activeRun.updated_at)}
              {activeRun.duration_seconds !== null ? ` · ${activeRun.duration_seconds}s` : ""}
            </span>
          </div>
          <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-surface-elevated">
            <div
              className="h-full rounded-full bg-accent transition-all"
              style={{ width: `${activeRun.progress_percent}%` }}
            />
          </div>
          <div className="mt-2 flex flex-wrap gap-4 text-[11px] text-ink-muted">
            <span>
              Progress: <strong className="text-ink-primary">{activeRun.completed_samples}</strong> /{" "}
              {activeRun.total_samples} ({activeRun.progress_percent}%)
            </span>
            <span>OK: {activeRun.successful_predictions}</span>
            <span>Failed: {activeRun.failed_predictions}</span>
            <span>Quota 429s: {activeRun.api_quota_errors}</span>
            {activeRun.current_model ? <span>Current: {activeRun.current_model}</span> : null}
          </div>
          {activeRun.error_message ? (
            <p className="mt-2 text-xs text-rose-500">{activeRun.error_message}</p>
          ) : null}
        </Card>
      ) : (
        <EmptyState
          title="No benchmark runs recorded yet"
          description="Import Phase 16 results or trigger a cloud GitHub Actions benchmark run."
        />
      )}

      {/* D. Model Comparison Table */}
      {primaryMetrics.length > 0 ? (
        <Card>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink-primary">Model Comparison Matrix</h3>
            <div className="flex items-center gap-2 text-xs">
              <label htmlFor="sort-metric" className="text-ink-muted">
                Sort by
              </label>
              <select
                id="sort-metric"
                value={sortKey}
                onChange={(e) => setSortKey(e.target.value as SortKey)}
                className="rounded border border-border-subtle bg-surface-elevated px-2 py-1 text-xs"
              >
                <option value="macro_f1">Macro F1</option>
                <option value="accuracy">Accuracy</option>
                <option value="mcc">MCC</option>
                <option value="median_latency_ms">Median Latency</option>
              </select>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[920px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-[10px] uppercase tracking-wider text-ink-muted">
                  <th className="py-2 pr-3">Model</th>
                  <th className="py-2 pr-3">Split</th>
                  <th className="py-2 pr-3 text-right">Acc</th>
                  <th className="py-2 pr-3 text-right">Macro F1 (95% CI)</th>
                  <th className="py-2 pr-3 text-right">Bal Acc</th>
                  <th className="py-2 pr-3 text-right">MCC</th>
                  <th className="py-2 pr-3 text-right">Pos / Neg / Neu F1</th>
                  <th className="py-2 pr-3 text-right">Med / p95 ms</th>
                  <th className="py-2 pr-3 text-right">RAM MB</th>
                  <th className="py-2 pr-3 text-right">Tokens</th>
                  <th className="py-2 pr-3 text-right">OK %</th>
                  <th className="py-2 text-right">Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {primaryMetrics.map((m) => {
                  const meta = modelMap.get(m.model_key);
                  return (
                    <tr key={`${m.model_key}-${m.split_name}`} className="hover:bg-surface-hover/50">
                      <td className="py-2 pr-3 font-medium text-ink-primary">
                        {meta?.display_name ?? m.model_key}
                        <span className="ml-1.5">
                          <Badge tone={STATUS_TONE[meta?.status ?? "completed"] ?? "neutral"}>
                            {meta?.three_class === false ? "binary" : "3-class"}
                          </Badge>
                        </span>
                      </td>
                      <td className="py-2 pr-3 font-mono text-[11px] text-ink-muted">
                        {m.split_name} (n={m.n_samples})
                      </td>
                      <td className="py-2 pr-3 text-right font-mono">{fmt(m.accuracy)}</td>
                      <td className="py-2 pr-3 text-right font-mono font-semibold text-accent-strong">
                        {fmt(m.macro_f1)}
                        {m.macro_f1_ci_low !== null && m.macro_f1_ci_high !== null
                          ? ` (${m.macro_f1_ci_low.toFixed(2)}–${m.macro_f1_ci_high.toFixed(2)})`
                          : ""}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono">{fmt(m.balanced_accuracy)}</td>
                      <td className="py-2 pr-3 text-right font-mono">{fmt(m.mcc)}</td>
                      <td className="py-2 pr-3 text-right font-mono">
                        {fmt(m.pos_f1, 2)} / {fmt(m.neg_f1, 2)} / {fmt(m.neu_f1, 2)}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono">
                        {fmt(m.median_latency_ms, 1)} / {fmt(m.p95_latency_ms, 1)}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono">
                        {meta?.peak_ram_mb ? meta.peak_ram_mb.toFixed(0) : "N/A"}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono">
                        {meta?.total_tokens ? meta.total_tokens.toLocaleString() : "N/A"}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono">
                        {meta?.success_rate_percent !== null && meta?.success_rate_percent !== undefined
                          ? `${meta.success_rate_percent}%`
                          : "N/A"}
                      </td>
                      <td className="py-2 text-right font-mono">₹{meta?.cost_inr ?? 0}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      ) : null}

      {/* E. Charts */}
      {chartData.length > 0 ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card>
            <h3 className="mb-3 text-sm font-semibold text-ink-primary">
              Macro F1 &amp; Accuracy Comparison (3-Class)
            </h3>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                  <YAxis domain={[0, 1]} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="macro_f1" name="Macro F1" fill="#3b82f6" />
                  <Bar dataKey="accuracy" name="Accuracy" fill="#10b981" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card>
            <h3 className="mb-3 text-sm font-semibold text-ink-primary">
              Per-Class F1 Comparison
            </h3>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                  <YAxis domain={[0, 1]} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="pos_f1" name="Positive" fill="#16a34a" />
                  <Bar dataKey="neg_f1" name="Negative" fill="#dc2626" />
                  <Bar dataKey="neu_f1" name="Neutral" fill="#64748b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card>
            <h3 className="mb-3 text-sm font-semibold text-ink-primary">
              Macro F1 vs. Median Latency Trade-off
            </h3>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis type="number" dataKey="latency_ms" name="Latency (ms)" tick={{ fontSize: 10 }} />
                  <YAxis type="number" dataKey="macro_f1" name="Macro F1" domain={[0, 1]} tick={{ fontSize: 10 }} />
                  <Tooltip cursor={{ strokeDasharray: "3 3" }} />
                  <Scatter name="Models" data={chartData} fill="#3b82f6" />
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card>
            <h3 className="mb-3 text-sm font-semibold text-ink-primary">
              Reliability (%) &amp; Gemini Tokens
            </h3>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="success_rate" name="Success %" fill="#0ea5e9" />
                  <Bar dataKey="tokens" name="Gemini Tokens" fill="#f59e0b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>
      ) : null}

      {/* Confusion Matrices */}
      {threeClassMetrics.length > 0 ? (
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-ink-primary">Confusion Matrices</h3>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {threeClassMetrics.map((m) => (
              <div key={m.model_key} className="rounded-lg border border-border-subtle p-3">
                <p className="mb-2 truncate text-xs font-semibold text-ink-primary">
                  {modelMap.get(m.model_key)?.display_name ?? m.model_key}
                </p>
                <table className="w-full text-center font-mono text-[11px]">
                  <thead>
                    <tr className="text-ink-muted">
                      <th />
                      <th>Pos</th>
                      <th>Neg</th>
                      <th>Neu</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(["positive", "negative", "neutral"] as const).map((t) => (
                      <tr key={t}>
                        <td className="pr-1 text-left font-sans text-[10px] capitalize text-ink-muted">
                          {t.slice(0, 3)}
                        </td>
                        {(["positive", "negative", "neutral"] as const).map((p) => (
                          <td
                            key={p}
                            className={`rounded p-1 ${
                              t === p ? "bg-accent-muted font-bold text-accent-strong" : "text-ink-secondary"
                            }`}
                          >
                            {m.confusion_matrix?.[t]?.[p] ?? 0}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        </Card>
      ) : null}

      {/* F. Error Analysis */}
      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-ink-primary">Error Analysis Inspector</h3>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              aria-label="Filter errors by model"
              value={errorModelFilter}
              onChange={(e) => setErrorModelFilter(e.target.value)}
              className="rounded border border-border-subtle bg-surface-elevated px-2 py-1 text-xs"
            >
              <option value="">All models</option>
              {(detail?.models ?? []).map((m) => (
                <option key={m.model_key} value={m.model_key}>
                  {m.display_name}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter errors by category"
              value={errorCatFilter}
              onChange={(e) => setErrorCatFilter(e.target.value)}
              className="rounded border border-border-subtle bg-surface-elevated px-2 py-1 text-xs"
            >
              <option value="">All categories</option>
              <option value="positive_as_neutral">positive → neutral</option>
              <option value="negative_as_neutral">negative → neutral</option>
              <option value="positive_as_negative">positive → negative</option>
              <option value="negative_as_positive">negative → positive</option>
              <option value="neutral_as_positive">neutral → positive</option>
              <option value="neutral_as_negative">neutral → negative</option>
            </select>
          </div>
        </div>
        {errorsQuery.isLoading ? (
          <LoadingSkeleton rows={3} />
        ) : !errorsQuery.data?.items.length ? (
          <EmptyState title="No errors matched filters" description="Select another model or run." />
        ) : (
          <div className="max-h-96 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-surface text-[10px] uppercase text-ink-muted">
                <tr className="border-b border-border-subtle">
                  <th className="py-2 pr-2">Model</th>
                  <th className="py-2 pr-2">Sample</th>
                  <th className="py-2 pr-2">True → Pred</th>
                  <th className="py-2">Excerpt</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {errorsQuery.data.items.slice(0, 60).map((err) => (
                  <tr key={`${err.model_key}-${err.sample_id}`}>
                    <td className="py-2 pr-2 font-mono text-[11px]">{err.model_key}</td>
                    <td className="py-2 pr-2 font-mono text-[11px] text-ink-muted">
                      {err.sample_id}
                    </td>
                    <td className="py-2 pr-2 whitespace-nowrap">
                      <Badge tone="danger">
                        {err.true_label} → {err.predicted_label}
                      </Badge>
                    </td>
                    <td className="py-2 text-ink-secondary">{err.sample_text}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* G. Benchmark History */}
      <Card>
        <div className="mb-3 flex items-center gap-2">
          <History className="h-4 w-4 text-accent" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-ink-primary">Benchmark Run History</h3>
        </div>
        {!runsQuery.data?.items.length ? (
          <EmptyState title="No historical runs" description="Historical runs appear here." />
        ) : (
          <ul className="divide-y divide-border-subtle text-xs">
            {runsQuery.data.items.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <button
                  type="button"
                  onClick={() => setSelectedRunId(r.id)}
                  className="text-left font-medium text-ink-primary hover:text-accent-strong"
                >
                  <span className="font-mono">{r.run_uid}</span> · {r.stage} ·{" "}
                  {humanizeToken(r.execution_backend)}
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
