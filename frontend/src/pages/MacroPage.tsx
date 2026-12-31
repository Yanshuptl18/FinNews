import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { PageHeader } from "../components/ui/PageHeader";
import { fieldLabelClass, inputClass } from "../components/ui/FormControls";
import {
  ContentReveal,
  DisclaimerBanner,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { ProgressButton } from "../components/motion/ProgressButton";
import { MacroTrendChart } from "../components/charts/MacroTrendChart";
import {
  analyzeMacro,
  fetchEconomicSeries,
  fetchEconomicSeriesDetail,
} from "../services/macroApi";
import { formatDateOnly, formatNumber, humanizeToken } from "../utils/format";

export function MacroPage() {
  const [selectedSeriesId, setSelectedSeriesId] = useState<number | null>(null);
  const [seriesSearch, setSeriesSearch] = useState("");
  const [question, setQuestion] = useState("");
  const [since, setSince] = useState("2020-01-01");
  const [until, setUntil] = useState("");

  const listQuery = useQuery({
    queryKey: ["economics", "list"],
    queryFn: ({ signal }) => fetchEconomicSeries({ page: 1, page_size: 50 }, signal),
  });

  const filteredSeries = (listQuery.data?.items ?? []).filter((s) => {
    const q = seriesSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      s.series_code.toLowerCase().includes(q) ||
      s.name.toLowerCase().includes(q) ||
      (s.country_code ?? "").toLowerCase().includes(q)
    );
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

  const latestObs = (detailQuery.data?.observations ?? []).find((obs) => obs.value !== null);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Economic Data"
        title="Macroeconomic Intelligence"
        description="Official World Bank and FRED indicator series. Missing values stay null and appear as chart gaps rather than zero."
      />

      {listQuery.isLoading ? (
        <LoadingSkeleton rows={4} />
      ) : listQuery.isError ? (
        <ErrorState error={listQuery.error} onRetry={() => void listQuery.refetch()} />
      ) : !listQuery.data?.items.length ? (
        <EmptyState
          title="No macroeconomic series available"
          description="World Bank and FRED indicator series will appear here once ingested."
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Card flush className="flex flex-col lg:col-span-4">
            <div className="space-y-3 border-b border-border-subtle p-4">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
                  Indicator Series
                </h3>
                <span className="font-mono text-[11px] text-ink-muted">
                  {listQuery.data.total}
                </span>
              </div>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-ink-muted" />
                <input
                  type="search"
                  value={seriesSearch}
                  onChange={(e) => setSeriesSearch(e.target.value)}
                  placeholder="Filter by code, name, or country..."
                  aria-label="Filter macroeconomic series"
                  className={`${inputClass} h-8 pl-8`}
                />
              </div>
            </div>

            <ul className="max-h-[580px] divide-y divide-border-subtle overflow-y-auto text-xs">
              {filteredSeries.map((series) => {
                const active = series.id === activeSeriesId;
                return (
                  <li key={series.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedSeriesId(series.id)}
                      className={`relative w-full px-4 py-3 text-left transition-colors ${
                        active
                          ? "bg-accent-muted text-ink-primary"
                          : "text-ink-secondary hover:bg-surface-tint"
                      }`}
                    >
                      {active ? (
                        <span
                          className="absolute bottom-0 left-0 top-0 w-[3px] bg-accent"
                          aria-hidden="true"
                        />
                      ) : null}
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className={`font-mono text-[11px] font-semibold ${
                            active ? "text-accent-soft" : "text-ink-primary"
                          }`}
                        >
                          {series.series_code}
                        </span>
                        <span className="text-[10px] font-medium uppercase tracking-wider text-ink-muted">
                          {series.country_code || "GLOBAL"}
                        </span>
                      </div>
                      <p className="mt-1 line-clamp-2 leading-snug font-medium">
                        {series.name}
                      </p>
                    </button>
                  </li>
                );
              })}
              {!filteredSeries.length ? (
                <li className="p-4 text-center text-ink-muted">No matching series.</li>
              ) : null}
            </ul>
          </Card>

          <div className="space-y-6 lg:col-span-8">
            {detailQuery.isLoading ? (
              <LoadingSkeleton variant="chart" />
            ) : detailQuery.isError ? (
              <ErrorState error={detailQuery.error} onRetry={() => void detailQuery.refetch()} />
            ) : detailQuery.data ? (
              <ContentReveal className="space-y-6">
                <Card flush className="overflow-hidden">
                  <div className="fn-lowkey-panel flex flex-col gap-3 border-b border-chrome-border px-5 py-4 text-chrome-ink sm:flex-row sm:items-end sm:justify-between">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-[11px] font-semibold text-[#3FF3F5]">
                          {detailQuery.data.series_code}
                        </span>
                        <span className="rounded border border-chrome-border bg-chrome-surface px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-chrome-muted">
                          {detailQuery.data.country_code || "GLOBAL"}
                        </span>
                      </div>
                      <h3 className="text-base font-semibold tracking-tight text-chrome-ink">
                        {detailQuery.data.name}
                      </h3>
                      <p className="text-[11px] text-chrome-muted">
                        {humanizeToken(detailQuery.data.source_name)} ·{" "}
                        {detailQuery.data.frequency ?? "Frequency N/A"} · Unit:{" "}
                        {detailQuery.data.unit ?? "N/A"}
                      </p>
                    </div>
                    {latestObs ? (
                      <div className="text-left sm:text-right">
                        <p className="text-[10px] uppercase tracking-wider text-chrome-muted">
                          Latest ({latestObs.observation_date})
                        </p>
                        <p className="font-mono text-2xl font-semibold text-chrome-ink">
                          {formatNumber(Number(latestObs.value), 4)}
                        </p>
                      </div>
                    ) : null}
                  </div>

                  <div className="space-y-5 p-5">
                    <MacroTrendChart
                      data={chartData}
                      unit={detailQuery.data.unit}
                      label={detailQuery.data.series_code}
                    />

                    <div className="max-h-64 overflow-auto rounded-lg border border-border-subtle">
                      <table className="w-full text-left text-xs">
                        <thead className="sticky top-0 border-b border-border-subtle bg-surface-tint text-[11px] uppercase tracking-wider text-ink-muted">
                          <tr>
                            <th className="px-4 py-2.5">Date</th>
                            <th className="px-4 py-2.5 text-right">Value</th>
                            <th className="px-4 py-2.5">Unit</th>
                            <th className="px-4 py-2.5 text-right">Retrieved</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border-subtle">
                          {detailQuery.data.observations.map((obs) => (
                            <tr key={obs.id} className="hover:bg-surface-tint/60">
                              <td className="px-4 py-2 font-mono text-ink-secondary">
                                {obs.observation_date}
                              </td>
                              <td className="px-4 py-2 text-right font-mono font-medium text-ink-primary">
                                {obs.value === null
                                  ? "Missing (null)"
                                  : formatNumber(Number(obs.value), 4)}
                              </td>
                              <td className="px-4 py-2 text-ink-muted">
                                {obs.unit ?? detailQuery.data?.unit ?? "—"}
                              </td>
                              <td className="px-4 py-2 text-right text-ink-muted">
                                {formatDateOnly(obs.retrieved_at)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </Card>

                <Card flush>
                  <div className="border-b border-border-subtle px-5 py-3.5">
                    <h3 className="text-sm font-semibold text-ink-primary">
                      Run Macroeconomic Research Analysis
                    </h3>
                  </div>
                  <div className="space-y-4 p-5">
                    <form onSubmit={handleAnalyze} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <div className="sm:col-span-3">
                        <label htmlFor="macro-question" className={fieldLabelClass}>
                          Optional research question
                        </label>
                        <input
                          id="macro-question"
                          name="question"
                          type="text"
                          value={question}
                          onChange={(e) => setQuestion(e.target.value)}
                          placeholder="e.g. How has inflation trended over this period?"
                          className={inputClass}
                        />
                      </div>
                      <div>
                        <label htmlFor="macro-since" className={fieldLabelClass}>
                          Since
                        </label>
                        <input
                          id="macro-since"
                          name="since"
                          type="date"
                          value={since}
                          onChange={(e) => setSince(e.target.value)}
                          className={inputClass}
                        />
                      </div>
                      <div>
                        <label htmlFor="macro-until" className={fieldLabelClass}>
                          Until
                        </label>
                        <input
                          id="macro-until"
                          name="until"
                          type="date"
                          value={until}
                          onChange={(e) => setUntil(e.target.value)}
                          className={inputClass}
                        />
                      </div>
                      <div className="flex items-end">
                        <ProgressButton
                          type="submit"
                          isLoading={analyzeMutation.isPending}
                          isSuccess={analyzeMutation.isSuccess}
                          isError={analyzeMutation.isError}
                          loadingLabel="Analyzing..."
                          successLabel="Analyzed"
                          errorLabel="Failed"
                          className="w-full"
                        >
                          Analyze Series
                        </ProgressButton>
                      </div>
                    </form>

                    {analyzeMutation.isError ? (
                      <ErrorState error={analyzeMutation.error} />
                    ) : null}

                    {analyzeMutation.data ? (
                      <div className="space-y-3 border-t border-border-subtle pt-4 text-xs">
                        {analyzeMutation.data.indicators.map((ind) => (
                          <div
                            key={ind.series_id}
                            className="rounded-lg border border-border-subtle bg-surface-tint/60 p-3.5"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-ink-primary">
                                {ind.series_title}{" "}
                                <span className="font-mono text-ink-muted">
                                  ({ind.series_code})
                                </span>
                              </span>
                              <Badge tone="success">{humanizeToken(ind.trend)}</Badge>
                            </div>
                            <p className="mt-1.5 font-mono text-[11px] text-ink-secondary">
                              Latest: {formatNumber(ind.latest_value, 4)} {ind.unit ?? ""} (
                              {ind.latest_date ?? "N/A"}) · Change:{" "}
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
                  </div>
                </Card>
              </ContentReveal>
            ) : null}
          </div>
        </div>
      )}

      <DisclaimerBanner text="Macroeconomic indicators are periodic official releases, not real-time market prices." />
    </div>
  );
}
