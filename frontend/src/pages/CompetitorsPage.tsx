import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Loader2, Plus, X } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import {
  DisclaimerBanner,
  ErrorState,
} from "../components/common/StateViews";
import { CitationsList } from "../components/research/CitationsList";
import { compareCompaniesApi } from "../services/researchApi";
import type { ResearchPeriod } from "../types/research";
import { humanizeToken } from "../utils/format";

const DIMENSION_OPTIONS = [
  "company_overview",
  "recent_financial_developments",
  "available_financial_metrics",
  "revenue_trends",
  "profitability",
  "debt_and_liquidity",
  "financial_news_sentiment",
  "significant_events",
  "regulatory_developments",
  "product_and_business_developments",
  "risks",
  "opportunities",
  "evidence_coverage_and_freshness",
];

export function CompetitorsPage() {
  const [inputToken, setInputToken] = useState("");
  const [companies, setCompanies] = useState<string[]>([]);
  const [period, setPeriod] = useState<ResearchPeriod>("last_30_days");
  const [selectedDims, setSelectedDims] = useState<string[]>([
    "company_overview",
    "available_financial_metrics",
    "financial_news_sentiment",
    "risks",
    "opportunities",
  ]);
  const [includeSectorCandidates, setIncludeSectorCandidates] = useState(true);

  const mutation = useMutation({
    mutationFn: () =>
      compareCompaniesApi({
        companies,
        dimensions: selectedDims,
        period,
        include_sector_candidates: includeSectorCandidates,
        use_llm: false,
      }),
  });

  const addCompany = () => {
    const trimmed = inputToken.trim();
    if (!trimmed || companies.length >= 4 || companies.includes(trimmed)) return;
    setCompanies((prev) => [...prev, trimmed]);
    setInputToken("");
  };

  const toggleDim = (dim: string) => {
    setSelectedDims((prev) =>
      prev.includes(dim) ? prev.filter((d) => d !== dim) : [...prev, dim]
    );
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (companies.length < 2) return;
    mutation.mutate();
  };

  const res = mutation.data;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-ink-primary">
          Competitor Intelligence &amp; Comparison
        </h2>
        <p className="mt-0.5 text-xs text-ink-muted">
          Compatibility-checked comparison powered by{" "}
          <code className="font-mono text-[11px]">POST /api/v1/research/companies/compare</code>.
        </p>
      </div>

      <Card>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-[11px] font-medium text-ink-muted">
                Add company name, ticker, or CIK (2–4 companies)
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={inputToken}
                  onChange={(e) => setInputToken(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addCompany();
                    }
                  }}
                  placeholder="e.g. Microsoft or MSFT"
                  className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary placeholder:text-ink-muted"
                />
                <button
                  type="button"
                  onClick={addCompany}
                  disabled={companies.length >= 4}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:bg-surface-hover disabled:opacity-40"
                >
                  <Plus className="h-3.5 w-3.5" /> Add
                </button>
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                {companies.map((c) => (
                  <Badge key={c} tone="info">
                    {c}
                    <button
                      type="button"
                      aria-label={`Remove ${c}`}
                      onClick={() => setCompanies((prev) => prev.filter((item) => item !== c))}
                      className="ml-1 hover:text-rose-500"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </Badge>
                ))}
              </div>
            </div>

            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">Period</span>
              <select
                value={period}
                onChange={(e) => setPeriod(e.target.value as ResearchPeriod)}
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
              >
                <option value="last_24_hours">Last 24 hours</option>
                <option value="last_7_days">Last 7 days</option>
                <option value="last_30_days">Last 30 days</option>
                <option value="last_90_days">Last 90 days</option>
              </select>
            </label>
          </div>

          <div>
            <p className="mb-1.5 text-[11px] font-medium text-ink-muted">Comparison Dimensions</p>
            <div className="flex flex-wrap gap-1.5">
              {DIMENSION_OPTIONS.map((dim) => {
                const active = selectedDims.includes(dim);
                return (
                  <button
                    key={dim}
                    type="button"
                    onClick={() => toggleDim(dim)}
                    className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                      active
                        ? "border-accent bg-accent-muted text-accent-strong"
                        : "border-border-subtle bg-surface-elevated text-ink-muted hover:text-ink-primary"
                    }`}
                  >
                    {humanizeToken(dim)}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <label className="inline-flex items-center gap-2 text-xs text-ink-secondary">
              <input
                type="checkbox"
                checked={includeSectorCandidates}
                onChange={(e) => setIncludeSectorCandidates(e.target.checked)}
                className="rounded border-border-strong"
              />
              Include same-sector candidates (not labeled direct competitors)
            </label>
            <button
              type="submit"
              disabled={companies.length < 2 || mutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white hover:bg-accent-strong disabled:opacity-50"
            >
              {mutation.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
              Compare Companies
            </button>
          </div>
        </form>
      </Card>

      {mutation.isError ? (
        <ErrorState error={mutation.error} title="Comparison failed" />
      ) : null}

      {res?.status === "ambiguous_company" ? (
        <Card className="space-y-3 border-amber-500/40">
          <h3 className="text-sm font-semibold text-amber-700 dark:text-amber-300">
            Ambiguous company match for &ldquo;{res.unresolved_token}&rdquo;
          </h3>
          <p className="text-xs text-ink-secondary">{res.message}</p>
          <ul className="space-y-1.5 text-xs">
            {(res.candidates ?? []).map((cand) => (
              <li
                key={cand.company_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border-subtle bg-surface-elevated p-2.5"
              >
                <span>
                  <strong className="text-ink-primary">{cand.canonical_name}</strong>{" "}
                  ({cand.primary_ticker ?? "—"} · {cand.exchange ?? "—"})
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setCompanies((prev) =>
                      prev.map((p) => (p === res.unresolved_token ? String(cand.company_id) : p))
                    );
                  }}
                  className="text-xs font-medium text-accent-strong hover:underline"
                >
                  Use ID {cand.company_id}
                </button>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {res && res.status === "completed" ? (
        <div className="space-y-6">
          <Card className="space-y-2">
            <h3 className="text-sm font-semibold text-ink-primary">Executive Summary</h3>
            <p className="text-xs leading-relaxed text-ink-secondary">{res.executive_summary}</p>
            <p className="text-[11px] text-ink-muted">
              No unsupported investment winner rankings are produced.
            </p>
          </Card>

          <Card className="space-y-3">
            <h3 className="text-sm font-semibold text-ink-primary">
              Metric Compatibility Table
            </h3>
            {!res.metric_comparison_table?.length ? (
              <p className="text-xs text-ink-muted">
                No structured financial metrics were extracted for the selected companies in this
                period.
              </p>
            ) : (
              <div className="space-y-3">
                {res.metric_comparison_table.map((row) => (
                  <div
                    key={row.metric_name}
                    className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-ink-primary">
                        {humanizeToken(row.metric_name)}
                      </span>
                      <Badge tone={row.compatible ? "success" : "warning"}>
                        {row.compatible ? "Compatible" : "Incompatible — displayed separately"}
                      </Badge>
                    </div>
                    <p className="mt-1 text-[11px] text-ink-muted">{row.compatibility_reason}</p>
                    <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                      {row.entries.map((entry) => (
                        <div
                          key={entry.company_id}
                          className="rounded border border-border-subtle bg-surface p-2"
                        >
                          <p className="font-medium text-ink-primary">{entry.company_name}</p>
                          {entry.available ? (
                            <p className="mt-0.5 font-mono text-ink-secondary">
                              {entry.display_value}
                              {entry.currency ? ` ${entry.currency}` : ""} ·{" "}
                              {entry.reporting_period ?? "period?"} · {entry.value_basis}
                            </p>
                          ) : (
                            <p className="mt-0.5 italic text-ink-muted">
                              {entry.note ?? "Unavailable"}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card className="space-y-2">
              <h3 className="text-sm font-semibold text-ink-primary">Observed Sentiment</h3>
              <div className="space-y-2 text-xs">
                {Object.entries(res.sentiment_by_company ?? {}).map(([name, sent]) => (
                  <div
                    key={name}
                    className="rounded-lg border border-border-subtle bg-surface-elevated/50 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-ink-primary">{name}</span>
                      <Badge tone="neutral">{humanizeToken(sent.recent_trend)}</Badge>
                    </div>
                    <p className="mt-1 font-mono text-[11px] text-ink-secondary">
                      +{sent.positive} pos · {sent.neutral} neu · -{sent.negative} neg (n=
                      {sent.total})
                    </p>
                  </div>
                ))}
              </div>
            </Card>

            <Card className="space-y-2">
              <h3 className="text-sm font-semibold text-ink-primary">
                Contradictions &amp; Missing Information
              </h3>
              {!res.contradictions_and_missing?.length ? (
                <p className="text-xs text-ink-muted">None flagged.</p>
              ) : (
                <ul className="list-disc space-y-1 pl-4 text-xs text-ink-secondary">
                  {res.contradictions_and_missing.map((item, i) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              )}
            </Card>
          </div>

          {res.sector_candidates_note?.length ? (
            <Card className="space-y-2">
              <h3 className="text-sm font-semibold text-ink-primary">
                Same-Sector Database Candidates
              </h3>
              <ul className="space-y-1 text-xs text-ink-secondary">
                {res.sector_candidates_note.map((sc) => (
                  <li key={sc.company_id}>
                    <strong>{sc.canonical_name}</strong> ({sc.primary_ticker ?? "—"}) —{" "}
                    <span className="text-ink-muted">{sc.relationship_note}</span>
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}

          <Card>
            <CitationsList items={res.references ?? []} />
          </Card>

          {res.market_price_note ? <DisclaimerBanner text={res.market_price_note} /> : null}
        </div>
      ) : null}
    </div>
  );
}
