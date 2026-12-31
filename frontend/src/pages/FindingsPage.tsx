import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { PageHeader } from "../components/ui/PageHeader";
import { fieldLabelClass, inputClass, selectClass } from "../components/ui/FormControls";
import {
  ConfidenceBadge,
  ContentReveal,
  DisclaimerBanner,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/StateViews";
import { CitationsList } from "../components/research/CitationsList";
import { fetchCompanyFindings } from "../services/researchApi";
import type { ResearchPeriod } from "../types/research";
import { formatDateOnly, humanizeToken } from "../utils/format";

export function FindingsPage({ mode }: { mode: "risk" | "opportunity" }) {
  const [companyIdInput, setCompanyIdInput] = useState("");
  const [activeCompanyId, setActiveCompanyId] = useState<number | null>(null);
  const [period, setPeriod] = useState<ResearchPeriod>("last_90_days");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [page, setPage] = useState(1);

  const query = useQuery({
    queryKey: ["research", "findings", mode, activeCompanyId, period, page],
    queryFn: ({ signal }) =>
      fetchCompanyFindings(
        activeCompanyId ?? 0,
        { finding_type: mode, period, page, page_size: 20 },
        signal
      ),
    enabled: activeCompanyId !== null && activeCompanyId > 0,
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const num = Number(companyIdInput.trim());
    if (Number.isInteger(num) && num > 0) {
      setActiveCompanyId(num);
      setPage(1);
    }
  };

  const items = (query.data?.items ?? []).filter((item) =>
    categoryFilter ? item.category === categoryFilter : true
  );
  const categories = Array.from(new Set((query.data?.items ?? []).map((i) => i.category)));

  const isRisk = mode === "risk";
  const title = isRisk ? "Risk Intelligence" : "Opportunity Intelligence";

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={isRisk ? "Risk Screener" : "Signal Screener"}
        title={title}
        description={`Evidence-backed, event-deduplicated ${mode} findings extracted for a selected company.`}
      />

      <Card className="p-4">
        <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 sm:grid-cols-12">
          <div className="sm:col-span-3">
            <label htmlFor="findings-company-id" className={fieldLabelClass}>
              Company ID
            </label>
            <input
              id="findings-company-id"
              type="number"
              min={1}
              required
              value={companyIdInput}
              onChange={(e) => setCompanyIdInput(e.target.value)}
              placeholder="e.g. 1"
              className={inputClass}
            />
          </div>
          <div className="sm:col-span-3">
            <label htmlFor="findings-period" className={fieldLabelClass}>
              Analysis Period
            </label>
            <select
              id="findings-period"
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
          <div className="sm:col-span-4">
            <label htmlFor="findings-category" className={fieldLabelClass}>
              Category Filter
            </label>
            <select
              id="findings-category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className={selectClass}
            >
              <option value="">All categories</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {humanizeToken(cat)}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end sm:col-span-2">
            <Button type="submit" className="w-full">
              Load Findings
            </Button>
          </div>
        </form>
      </Card>

      {activeCompanyId === null ? (
        <EmptyState
          title="Select a company ID"
          description="Enter a numeric company ID from the Companies directory to inspect evidence-backed findings."
          action={
            <Link
              to="/companies"
              className="inline-flex h-8 items-center rounded-lg border border-border-strong bg-surface px-3 text-xs font-medium text-ink-primary hover:bg-surface-tint"
            >
              Browse Companies
            </Link>
          }
        />
      ) : query.isLoading ? (
        <LoadingSkeleton variant="wire" rows={4} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : !items.length ? (
        <EmptyState
          title={`No ${mode} findings in this window`}
          description="No stored evidence matched the selected company and time window."
        />
      ) : (
        <ContentReveal className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
            <span>
              Showing <strong className="font-mono text-ink-primary">{items.length}</strong>{" "}
              {mode} finding(s) for company ID{" "}
              <strong className="font-mono text-ink-primary">{activeCompanyId}</strong>
            </span>
            <span>{humanizeToken(period)}</span>
          </div>

          <div className="space-y-3">
            {items.map((item) => (
              <Card
                key={item.finding_id}
                className={`space-y-3 border-l-2 p-5 ${
                  isRisk ? "border-l-negative" : "border-l-accent"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={isRisk ? "danger" : "success"}>
                      {humanizeToken(item.category)}
                    </Badge>
                    <span className="text-xs font-medium text-ink-muted">{item.subject_label}</span>
                  </div>
                  <ConfidenceBadge value={item.confidence} />
                </div>

                <div>
                  <h3 className="text-[15px] font-semibold text-ink-primary">{item.title}</h3>
                  <p className="mt-1 text-[13px] leading-relaxed text-ink-secondary">
                    {item.description}
                  </p>
                </div>

                <div className="flex flex-wrap gap-x-6 gap-y-1 border-t border-border-subtle pt-3 text-[11px] text-ink-muted">
                  <span>
                    First observed:{" "}
                    <span className="font-mono text-ink-secondary">
                      {formatDateOnly(item.first_observed_at)}
                    </span>
                  </span>
                  <span>
                    Latest observed:{" "}
                    <span className="font-mono text-ink-secondary">
                      {formatDateOnly(item.latest_observed_at)}
                    </span>
                  </span>
                  <span>
                    Corroboration:{" "}
                    <span className="font-mono text-ink-secondary">
                      {item.independent_source_count} independent / {item.document_count} doc(s)
                    </span>
                  </span>
                </div>

                {item.contradictory_evidence.length ? (
                  <div className="rounded-lg border border-caution-border bg-caution-muted p-3 text-xs text-ink-secondary">
                    <strong className="text-ink-primary">Contradictory evidence:</strong>{" "}
                    {item.contradictory_evidence.join(" ")}
                  </div>
                ) : null}

                {item.monitoring_indicators.length ? (
                  <div className="text-xs text-ink-muted">
                    <strong className="text-ink-secondary">Monitor:</strong>{" "}
                    {item.monitoring_indicators.join(" · ")}
                  </div>
                ) : null}
              </Card>
            ))}
          </div>

          {query.data?.references.length ? (
            <Card>
              <CitationsList items={query.data.references} />
            </Card>
          ) : null}
        </ContentReveal>
      )}

      <DisclaimerBanner text="Confidence labels reflect the strength and independence of stored evidence, not the probability of a financial or stock-price outcome." />
    </div>
  );
}
