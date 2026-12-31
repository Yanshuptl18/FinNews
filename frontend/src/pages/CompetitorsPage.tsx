import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { PageHeader } from "../components/ui/PageHeader";
import { fieldLabelClass, inputClass, selectClass } from "../components/ui/FormControls";
import { DisclaimerBanner, ErrorState } from "../components/common/StateViews";
import { MagneticWrapper } from "../components/motion/MagneticWrapper";
import { ProgressButton } from "../components/motion/ProgressButton";
import { ToggleSquash } from "../components/motion/ToggleSquash";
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
      <PageHeader
        eyebrow="Peer Benchmarking"
        title="Competitor Analysis"
        description="Side-by-side company comparison verified for matching reporting periods, currencies, and units."
      />

      <Card>
        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-12">
            <div className="sm:col-span-8">
              <label htmlFor="competitor-token" className={fieldLabelClass}>
                Add company name, ticker, or CIK (2 to 4 companies)
              </label>
              <div className="flex gap-2">
                <input
                  id="competitor-token"
                  type="text"
                  value={inputToken}
                  onChange={(e) => setInputToken(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addCompany();
                    }
                  }}
                  placeholder="e.g. Microsoft, MSFT, or AAPL"
                  className={inputClass}
                />
                <Button
                  variant="secondary"
                  onClick={addCompany}
                  disabled={companies.length >= 4}
                  className="shrink-0"
                >
                  <Plus className="h-3.5 w-3.5" /> Add
                </Button>
              </div>
              {companies.length ? (
                <div className="mt-2.5 flex flex-wrap gap-2">
                  {companies.map((c) => (
                    <Badge key={c} tone="success" className="py-1 pl-2.5 pr-1.5">
                      <span>{c}</span>
                      <button
                        type="button"
                        aria-label={`Remove ${c}`}
                        onClick={() => setCompanies((prev) => prev.filter((item) => item !== c))}
                        className="rounded p-0.5 hover:bg-surface/60"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </Badge>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-[11px] text-ink-muted">
                  Add at least 2 companies to run a peer comparison.
                </p>
              )}
            </div>

            <div className="sm:col-span-4">
              <label htmlFor="competitor-period" className={fieldLabelClass}>
                Comparison Period
              </label>
              <select
                id="competitor-period"
                value={period}
                onChange={(e) => setPeriod(e.target.value as ResearchPeriod)}
                className={selectClass}
              >
                <option value="last_24_hours">Last 24 hours</option>
                <option value="last_7_days">Last 7 days</option>
                <option value="last_30_days">Last 30 days</option>
                <option value="last_90_days">Last 90 days</option>
              </select>
            </div>
          </div>

          <div className="border-t border-border-subtle pt-4">
            <p className="mb-2 text-[11px] font-medium text-ink-secondary">
              Comparison Dimensions ({selectedDims.length} selected)
            </p>
            <div className="flex flex-wrap gap-1.5">
              {DIMENSION_OPTIONS.map((dim) => {
                const active = selectedDims.includes(dim);
                return (
                  <button
                    key={dim}
                    type="button"
                    onClick={() => toggleDim(dim)}
                    className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                      active
                        ? "border-accent-border bg-accent-muted text-accent-soft"
                        : "border-border-subtle bg-surface-tint text-ink-muted hover:border-border-strong hover:text-ink-primary"
                    }`}
                  >
                    {humanizeToken(dim)}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border-subtle pt-4">
            <ToggleSquash
              id="competitors-sector-candidates"
              checked={includeSectorCandidates}
              onChange={setIncludeSectorCandidates}
              label="Include same-sector candidates (not labeled direct competitors)"
            />
            <MagneticWrapper>
              <ProgressButton
                type="submit"
                disabled={companies.length < 2}
                isLoading={mutation.isPending}
                isSuccess={mutation.isSuccess}
                isError={mutation.isError}
                loadingLabel="Comparing..."
                successLabel="Compared"
                errorLabel="Failed"
              >
                Compare Companies
              </ProgressButton>
            </MagneticWrapper>
          </div>
        </form>
      </Card>

      {mutation.isError ? (
        <ErrorState error={mutation.error} title="Comparison failed" />
      ) : null}

      {res?.status === "ambiguous_company" ? (
        <Card className="space-y-3 border-l-2 border-l-caution bg-caution-muted/30">
          <h3 className="text-sm font-semibold text-ink-primary">
            Ambiguous company match for &ldquo;{res.unresolved_token}&rdquo;
          </h3>
          <p className="text-xs text-ink-secondary">{res.message}</p>
          <ul className="space-y-2 text-xs">
            {(res.candidates ?? []).map((cand) => (
              <li
                key={cand.company_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border-subtle bg-surface px-3 py-2.5"
              >
                <span>
                  <strong className="text-ink-primary">{cand.canonical_name}</strong>{" "}
                  <span className="text-ink-muted">
                    ({cand.primary_ticker ?? "—"} · {cand.exchange ?? "—"})
                  </span>
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setCompanies((prev) =>
                      prev.map((p) => (p === res.unresolved_token ? String(cand.company_id) : p))
                    );
                  }}
                >
                  Use ID {cand.company_id}
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {res && res.status === "completed" ? (
        <div className="space-y-6">
          <Card variant="dark" className="fn-lowkey-panel space-y-2 border-chrome-border">
            <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[#3FF3F5]">
              Executive Summary
            </p>
            <p className="text-[13px] leading-relaxed text-chrome-ink">{res.executive_summary}</p>
            <p className="text-[11px] text-chrome-muted">
              No unsupported investment winner rankings are produced.
            </p>
          </Card>

          <Card flush className="overflow-hidden">
            <div className="border-b border-border-subtle px-5 py-3.5">
              <h3 className="text-sm font-semibold text-ink-primary">
                Metric Compatibility Matrix
              </h3>
            </div>
            <div className="p-5">
              {!res.metric_comparison_table?.length ? (
                <p className="text-xs text-ink-muted">
                  No structured financial metrics were extracted for the selected companies in this
                  period.
                </p>
              ) : (
                <div className="space-y-4">
                  {res.metric_comparison_table.map((row) => (
                    <div
                      key={row.metric_name}
                      className="overflow-hidden rounded-lg border border-border-subtle"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle bg-surface-tint px-4 py-2.5 text-xs">
                        <div>
                          <span className="font-semibold text-ink-primary">
                            {humanizeToken(row.metric_name)}
                          </span>
                          <span className="ml-2 text-[11px] text-ink-muted">
                            {row.compatibility_reason}
                          </span>
                        </div>
                        <Badge tone={row.compatible ? "success" : "warning"}>
                          {row.compatible ? "Compatible" : "Separate basis"}
                        </Badge>
                      </div>
                      <div className="grid grid-cols-1 divide-y divide-border-subtle sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-3">
                        {row.entries.map((entry) => (
                          <div key={entry.company_id} className="bg-surface px-4 py-3 text-xs">
                            <p className="font-medium text-ink-secondary">{entry.company_name}</p>
                            {entry.available ? (
                              <>
                                <p className="mt-1 font-mono text-sm font-semibold text-ink-primary">
                                  {entry.display_value}
                                  {entry.currency ? ` ${entry.currency}` : ""}
                                </p>
                                <p className="mt-0.5 text-[11px] text-ink-muted">
                                  {entry.reporting_period ?? "period N/A"} ·{" "}
                                  {humanizeToken(entry.value_basis)}
                                </p>
                              </>
                            ) : (
                              <p className="mt-1 italic text-ink-muted">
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
            </div>
          </Card>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card flush>
              <div className="border-b border-border-subtle px-5 py-3.5">
                <h3 className="text-sm font-semibold text-ink-primary">Observed Sentiment</h3>
              </div>
              <div className="space-y-3 p-5 text-xs">
                {Object.entries(res.sentiment_by_company ?? {}).map(([name, sent]) => {
                  const total = Math.max(sent.total, 1);
                  return (
                    <div
                      key={name}
                      className="space-y-2 rounded-lg border border-border-subtle bg-surface-tint/60 p-3.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-ink-primary">{name}</span>
                        <Badge tone="neutral">{humanizeToken(sent.recent_trend)}</Badge>
                      </div>
                      <div className="flex h-2 overflow-hidden rounded-full bg-surface-hover">
                        <div
                          className="bg-[var(--fn-chart-positive)]"
                          style={{ width: `${(sent.positive / total) * 100}%` }}
                        />
                        <div
                          className="bg-[var(--fn-chart-neutral)]"
                          style={{ width: `${(sent.neutral / total) * 100}%` }}
                        />
                        <div
                          className="bg-[var(--fn-chart-negative)]"
                          style={{ width: `${(sent.negative / total) * 100}%` }}
                        />
                      </div>
                      <p className="font-mono text-[11px] text-ink-muted">
                        +{sent.positive} pos · {sent.neutral} neu · -{sent.negative} neg (n=
                        {sent.total})
                      </p>
                    </div>
                  );
                })}
              </div>
            </Card>

            <Card flush>
              <div className="border-b border-border-subtle px-5 py-3.5">
                <h3 className="text-sm font-semibold text-ink-primary">
                  Contradictions &amp; Missing Information
                </h3>
              </div>
              <div className="p-5">
                {!res.contradictions_and_missing?.length ? (
                  <p className="text-xs text-ink-muted">No contradictions or data gaps flagged.</p>
                ) : (
                  <ul className="list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-ink-secondary">
                    {res.contradictions_and_missing.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
          </div>

          {res.sector_candidates_note?.length ? (
            <Card className="space-y-2">
              <h3 className="text-sm font-semibold text-ink-primary">
                Same-Sector Database Candidates
              </h3>
              <ul className="divide-y divide-border-subtle text-xs text-ink-secondary">
                {res.sector_candidates_note.map((sc) => (
                  <li key={sc.company_id} className="py-2 first:pt-0 last:pb-0">
                    <strong className="text-ink-primary">{sc.canonical_name}</strong>{" "}
                    <span className="font-mono text-ink-muted">
                      ({sc.primary_ticker ?? "—"})
                    </span>{" "}
                    — <span className="text-ink-muted">{sc.relationship_note}</span>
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
