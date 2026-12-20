import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import {
  ConfidenceBadge,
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

  const title = mode === "risk" ? "Risk Intelligence" : "Opportunity Intelligence";

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-ink-primary">{title}</h2>
        <p className="mt-0.5 text-xs text-ink-muted">
          Evidence-backed, event-deduplicated {mode} findings retrieved from{" "}
          <code className="font-mono text-[11px]">
            GET /api/v1/research/companies/{"{id}"}/findings
          </code>
          .
        </p>
      </div>

      <DisclaimerBanner text="Confidence categories reflect strength and independence of stored evidence — NOT probability of a financial or stock-price outcome. No cross-company findings feed exists in the backend; select a company ID to inspect findings." />

      <Card className="p-4">
        <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Company ID</span>
            <input
              type="number"
              min={1}
              required
              value={companyIdInput}
              onChange={(e) => setCompanyIdInput(e.target.value)}
              placeholder="e.g. 1"
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            />
          </label>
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
          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Category</span>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            >
              <option value="">All categories</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {humanizeToken(cat)}
                </option>
              ))}
            </select>
          </label>
          <div className="flex items-end">
            <button
              type="submit"
              className="w-full rounded-lg bg-accent px-4 py-1.5 text-xs font-semibold text-white hover:bg-accent-strong"
            >
              Load Findings
            </button>
          </div>
        </form>
      </Card>

      {activeCompanyId === null ? (
        <EmptyState
          title="Select a company ID"
          description="Enter a numeric company ID from the Companies directory to load evidence-grounded findings."
        />
      ) : query.isLoading ? (
        <LoadingSkeleton rows={4} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : !items.length ? (
        <EmptyState
          title={`No ${mode} findings in this window`}
          description="No stored evidence matched the selected company and time window."
        />
      ) : (
        <div className="space-y-4">
          {items.map((item) => (
            <Card key={item.finding_id} className="space-y-3 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={mode === "risk" ? "danger" : "success"}>
                    {humanizeToken(item.category)}
                  </Badge>
                  <span className="text-[11px] text-ink-muted">{item.subject_label}</span>
                </div>
                <ConfidenceBadge value={item.confidence} />
              </div>
              <h3 className="text-sm font-semibold text-ink-primary">{item.title}</h3>
              <p className="text-xs text-ink-secondary">{item.description}</p>
              <div className="flex flex-wrap gap-x-5 gap-y-1 text-[11px] text-ink-muted">
                <span>First observed: {formatDateOnly(item.first_observed_at)}</span>
                <span>Latest observed: {formatDateOnly(item.latest_observed_at)}</span>
                <span>
                  Sources: {item.independent_source_count} independent / {item.document_count} doc(s)
                </span>
              </div>
              {item.contradictory_evidence.length ? (
                <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-[11px] text-amber-800 dark:text-amber-200">
                  <strong>Contradictory evidence:</strong> {item.contradictory_evidence.join(" ")}
                </div>
              ) : null}
              {item.monitoring_indicators.length ? (
                <div className="text-[11px] text-ink-muted">
                  <strong className="text-ink-secondary">Monitor:</strong>{" "}
                  {item.monitoring_indicators.join(" · ")}
                </div>
              ) : null}
            </Card>
          ))}

          {query.data?.references.length ? (
            <Card>
              <CitationsList items={query.data.references} />
            </Card>
          ) : null}
        </div>
      )}
    </div>
  );
}
