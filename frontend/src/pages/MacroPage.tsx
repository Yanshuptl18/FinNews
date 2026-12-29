import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import {
  DisclaimerBanner,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { MacroTrendChart } from "../components/charts/MacroTrendChart";
import {
  analyzeMacro,
  fetchEconomicSeries,
  fetchEconomicSeriesDetail,
} from "../services/macroApi";
import { formatDateOnly, formatNumber, humanizeToken } from "../utils/format";

export function MacroPage() {
  const [selectedSeriesId, setSelectedSeriesId] = useState<number | null>(null);
  const [question, setQuestion] = useState("");
  const [since, setSince] = useState("2020-01-01");
  const [until, setUntil] = useState("");

  const listQuery = useQuery({
    queryKey: ["economics", "list"],
    queryFn: ({ signal }) => fetchEconomicSeries({ page: 1, page_size: 50 }, signal),
  });

  const activeSeriesId = selectedSeriesId ?? listQuery.data?.items[0]?.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["economics", "detail", activeSeriesId],
    queryFn: ({ signal }) => fetchEconomicSeriesDetail(activeSeriesId ?? 0, 1, 60, signal),
    enabled: activeSeriesId !== null,
  });

  const analyzeMutation = useMutation({
    mutationFn: () =>
      analyzeMacro({
        series_ids: detailQuery.data ? [detailQuery.data.series_code] : undefined,
        since: since ? `${since}T00:00:00Z` : undefined,
        until: until ? `${until}T23:59:59Z` : undefined,
        research_question: question.trim() || undefined,
        use_llm: false,
      }),
  });

  const handleAnalyze = (e: FormEvent) => {
    e.preventDefault();
    analyzeMutation.mutate();
  };

  const chartData = [...(detailQuery.data?.observations ?? [])]
    .reverse()
    .map((obs) => ({
      date: obs.observation_date,
      value: obs.value === null ? null : Number(obs.value),
    }));

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-ink-primary">Macroeconomic Intelligence</h2>
        <p className="mt-0.5 text-xs text-ink-muted">
          Observed World Bank and FRED series. Missing values stay <code className="font-mono">null</code>{" "}
          and render as gaps — never converted to zero or interpolated.
        </p>
      </div>

      <DisclaimerBanner text="Macroeconomic indicators are periodic official releases, not real-time market prices. FRED ingestion requires an optional free FRED_API_KEY." />

      {listQuery.isLoading ? (
        <LoadingSkeleton rows={4} />
      ) : listQuery.isError ? (
        <ErrorState error={listQuery.error} onRetry={() => void listQuery.refetch()} />
      ) : !listQuery.data?.items.length ? (
        <EmptyState
          title="No macroeconomic series ingested"
          description="Run the World Bank or FRED ingestion job to populate indicator series."
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card className="space-y-2 p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
              Available Series ({listQuery.data.total})
            </h3>
            <ul className="max-h-[480px] space-y-1.5 overflow-y-auto text-xs">
              {listQuery.data.items.map((series) => {
                const active = series.id === activeSeriesId;
                return (
                  <li key={series.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedSeriesId(series.id)}
                      className={`w-full rounded-lg border px-3 py-2 text-left transition-colors ${
                        active
                          ? "border-accent bg-accent-muted text-ink-primary"
                          : "border-border-subtle bg-surface-elevated/40 text-ink-secondary hover:bg-surface-hover"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[11px] font-semibold">
                          {series.series_code}
                        </span>
                        <span className="text-[10px] text-ink-muted">
                          {series.country_code || "GLOBAL"}
                        </span>
                      </div>
                      <p className="mt-0.5 line-clamp-2 font-medium">{series.name}</p>
                    </button>
                  </li>
                );
              })}
            </ul>
          </Card>

          <div className="space-y-5 lg:col-span-2">
            {detailQuery.isLoading ? (
              <LoadingSkeleton rows={4} />
            ) : detailQuery.isError ? (
              <ErrorState error={detailQuery.error} onRetry={() => void detailQuery.refetch()} />
            ) : detailQuery.data ? (
              <>
                <Card className="space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-ink-primary">
                        {detailQuery.data.name}
                      </h3>
                      <p className="mt-0.5 text-[11px] text-ink-muted">
                        {detailQuery.data.series_code} · {detailQuery.data.source_name} ·{" "}
                        {detailQuery.data.frequency ?? "Frequency N/A"} · Unit:{" "}
                        {detailQuery.data.unit ?? "N/A"}
                      </p>
                    </div>
                    <Badge tone="neutral">{detailQuery.data.country_code || "GLOBAL"}</Badge>
                  </div>

                  <MacroTrendChart
                    data={chartData}
                    unit={detailQuery.data.unit}
                    label={detailQuery.data.series_code}
                  />

                  <div className="max-h-60 overflow-auto rounded-lg border border-border-subtle">
                    <table className="w-full text-left text-xs">
                      <thead className="sticky top-0 bg-surface-elevated text-[11px] text-ink-muted">
                        <tr>
                          <th className="px-3 py-2">Date</th>
                          <th className="px-3 py-2">Value</th>
                          <th className="px-3 py-2">Unit</th>
                          <th className="px-3 py-2">Retrieved</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border-subtle">
                        {detailQuery.data.observations.map((obs) => (
                          <tr key={obs.id}>
                            <td className="px-3 py-1.5 font-mono text-ink-secondary">
                              {obs.observation_date}
                            </td>
                            <td className="px-3 py-1.5 font-mono text-ink-primary">
                              {obs.value === null
                                ? "Missing (null)"
                                : formatNumber(Number(obs.value), 4)}
                            </td>
                            <td className="px-3 py-1.5 text-ink-muted">
                              {obs.unit ?? detailQuery.data?.unit ?? "—"}
                            </td>
                            <td className="px-3 py-1.5 text-ink-muted">
                              {formatDateOnly(obs.retrieved_at)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>

                <Card className="space-y-3">
                  <h3 className="text-sm font-semibold text-ink-primary">
                    Run Macroeconomic Research Analysis
                  </h3>
                  <form onSubmit={handleAnalyze} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <label className="block sm:col-span-3">
                      <span className="mb-1 block text-[11px] font-medium text-ink-muted">
                        Optional research question
                      </span>
                      <input
                        id="macro-question"
                        name="question"
                        type="text"
                        value={question}
                        onChange={(e) => setQuestion(e.target.value)}
                        placeholder="e.g. How has inflation trended recently?"
                        className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
                      />
                    </label>
                    <label className="block">
                      <span className="mb-1 block text-[11px] font-medium text-ink-muted">
                        Since
                      </span>
                      <input
                        id="macro-since"
                        name="since"
                        type="date"
                        value={since}
                        onChange={(e) => setSince(e.target.value)}
                        className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
                      />
                    </label>
                    <label className="block">
                      <span className="mb-1 block text-[11px] font-medium text-ink-muted">
                        Until
                      </span>
                      <input
                        id="macro-until"
                        name="until"
                        type="date"
                        value={until}
                        onChange={(e) => setUntil(e.target.value)}
                        className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
                      />
                    </label>
                    <div className="flex items-end">
                      <button
                        type="submit"
                        disabled={analyzeMutation.isPending}
                        className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-accent px-4 py-1.5 text-xs font-semibold text-white hover:bg-accent-strong disabled:opacity-50"
                      >
                        {analyzeMutation.isPending ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : null}
                        Analyze
                      </button>
                    </div>
                  </form>

                  {analyzeMutation.isError ? (
                    <ErrorState error={analyzeMutation.error} />
                  ) : null}

                  {analyzeMutation.data ? (
                    <div className="space-y-3 border-t border-border-subtle pt-3 text-xs">
                      {analyzeMutation.data.indicators.map((ind) => (
                        <div
                          key={ind.series_id}
                          className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-3"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-ink-primary">
                              {ind.series_title} ({ind.series_code})
                            </span>
                            <Badge tone="info">{humanizeToken(ind.trend)}</Badge>
                          </div>
                          <p className="mt-1 font-mono text-[11px] text-ink-secondary">
                            Latest: {formatNumber(ind.latest_value, 4)} {ind.unit ?? ""} (
                            {ind.latest_date ?? "N/A"}) · Δ%:{" "}
                            {ind.period_change_pct === null
                              ? "N/A"
                              : `${ind.period_change_pct}%`}{" "}
                            · Missing: {ind.missing_observation_count}
                          </p>
                          <p className="mt-1 text-[11px] text-ink-muted">
                            {ind.change_validity_note}
                          </p>
                        </div>
                      ))}
                      {analyzeMutation.data.limitations.length ? (
                        <ul className="list-disc space-y-1 pl-4 text-[11px] text-ink-muted">
                          {analyzeMutation.data.limitations.map((l, i) => (
                            <li key={i}>{l}</li>
                          ))}
                        </ul>
                      ) : null}
                    </div>
                  ) : null}
                </Card>
              </>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
