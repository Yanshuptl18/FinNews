import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Loader2, Play } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { DisclaimerBanner, ErrorState } from "../components/common/StateViews";
import { executeResearch } from "../services/researchApi";
import type { AnswerStyle } from "../types/assistant";
import type { ReportType, ResearchPeriod, ResearchType } from "../types/research";
import { humanizeToken } from "../utils/format";

const RESEARCH_TYPES: ResearchType[] = [
  "company_intelligence",
  "competitor_comparison",
  "event_analysis",
  "risk_analysis",
  "opportunity_analysis",
  "macro_research",
  "sector_research",
  "research_report",
];

const REPORT_TYPES: ReportType[] = [
  "company_intelligence",
  "company_financial_news",
  "competitor_comparison",
  "financial_event_analysis",
  "risk_and_opportunity",
  "macroeconomic_intelligence",
  "sector_intelligence",
];

export function ResearchPage() {
  const [researchType, setResearchType] = useState<ResearchType>("company_intelligence");
  const [company, setCompany] = useState("");
  const [companiesCsv, setCompaniesCsv] = useState("");
  const [eventId, setEventId] = useState("");
  const [sector, setSector] = useState("");
  const [seriesCsv, setSeriesCsv] = useState("");
  const [query, setQuery] = useState("");
  const [period, setPeriod] = useState<ResearchPeriod>("last_30_days");
  const [reportType, setReportType] = useState<ReportType>("company_intelligence");
  const [answerStyle, setAnswerStyle] = useState<AnswerStyle>("detailed");
  const [useLlm, setUseLlm] = useState(false);

  const mutation = useMutation({
    mutationFn: () =>
      executeResearch({
        research_type: researchType,
        query: query.trim() || undefined,
        company: company.trim() || undefined,
        companies: companiesCsv
          ? companiesCsv
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean)
          : undefined,
        event_id: eventId ? Number(eventId) : undefined,
        sector: sector.trim() || undefined,
        series_ids: seriesCsv
          ? seriesCsv
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean)
          : undefined,
        period,
        report_type: researchType === "research_report" ? reportType : undefined,
        answer_style: answerStyle,
        use_llm: useLlm,
      }),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    mutation.mutate();
  };

  const showCompany =
    researchType === "company_intelligence" ||
    researchType === "risk_analysis" ||
    researchType === "opportunity_analysis" ||
    (researchType === "research_report" &&
      ["company_intelligence", "company_financial_news", "risk_and_opportunity"].includes(
        reportType
      ));
  const showCompanies = researchType === "competitor_comparison";
  const showEvent =
    researchType === "event_analysis" ||
    (researchType === "research_report" && reportType === "financial_event_analysis");
  const showSector =
    researchType === "sector_research" ||
    researchType === "macro_research" ||
    (researchType === "research_report" && reportType === "sector_intelligence");
  const showSeries =
    researchType === "macro_research" ||
    (researchType === "research_report" && reportType === "macroeconomic_intelligence");

  const res = mutation.data;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-ink-primary">Unified Research Workspace</h2>
        <p className="mt-0.5 text-xs text-ink-muted">
          Execute multi-module FinNews workflows via{" "}
          <code className="font-mono text-[11px]">POST /api/v1/research/execute</code>.
        </p>
      </div>

      <Card>
        <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Research Type</span>
            <select
              id="research-type"
              name="researchType"
              value={researchType}
              onChange={(e) => setResearchType(e.target.value as ResearchType)}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            >
              {RESEARCH_TYPES.map((t) => (
                <option key={t} value={t}>
                  {humanizeToken(t)}
                </option>
              ))}
            </select>
          </label>

          {researchType === "research_report" ? (
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">Report Type</span>
              <select
                id="research-report-type"
                name="reportType"
                value={reportType}
                onChange={(e) => setReportType(e.target.value as ReportType)}
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
              >
                {REPORT_TYPES.map((rt) => (
                  <option key={rt} value={rt}>
                    {humanizeToken(rt)}
                  </option>
                ))}
              </select>
            </label>
          ) : null}

          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Period</span>
            <select
              id="research-period"
              name="period"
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
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">Answer Style</span>
            <select
              id="research-answer-style"
              name="answerStyle"
              value={answerStyle}
              onChange={(e) => setAnswerStyle(e.target.value as AnswerStyle)}
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            >
              <option value="detailed">Detailed</option>
              <option value="concise">Concise</option>
              <option value="executive_brief">Executive Brief</option>
              <option value="comparison">Comparison</option>
              <option value="risk_analysis">Risk Analysis</option>
            </select>
          </label>

          {showCompany ? (
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">
                Company (name, ticker, CIK, or ID)
              </span>
              <input
                id="research-company"
                name="company"
                type="text"
                value={company}
                onChange={(e) => setCompany(e.target.value)}
                placeholder="e.g. MSFT or Microsoft"
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
              />
            </label>
          ) : null}

          {showCompanies ? (
            <label className="block sm:col-span-2">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">
                Companies (comma-separated, 2–4)
              </span>
              <input
                id="research-companies"
                name="companies"
                type="text"
                value={companiesCsv}
                onChange={(e) => setCompaniesCsv(e.target.value)}
                placeholder="e.g. MSFT, AAPL"
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
              />
            </label>
          ) : null}

          {showEvent ? (
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">Event ID</span>
              <input
                id="research-event-id"
                name="eventId"
                type="number"
                min={1}
                value={eventId}
                onChange={(e) => setEventId(e.target.value)}
                placeholder="e.g. 1"
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
              />
            </label>
          ) : null}

          {showSector ? (
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">Sector</span>
              <input
                id="research-sector"
                name="sector"
                type="text"
                value={sector}
                onChange={(e) => setSector(e.target.value)}
                placeholder="e.g. Technology"
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
              />
            </label>
          ) : null}

          {showSeries ? (
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ink-muted">
                Series IDs (comma-separated)
              </span>
              <input
                id="research-series"
                name="series"
                type="text"
                value={seriesCsv}
                onChange={(e) => setSeriesCsv(e.target.value)}
                placeholder="e.g. CPIAUCSL, FP.CPI.TOTL.ZG"
                className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
              />
            </label>
          ) : null}

          <label className="block sm:col-span-2 lg:col-span-3">
            <span className="mb-1 block text-[11px] font-medium text-ink-muted">
              Optional Research Objective / Prompt
            </span>
            <input
              id="research-query"
              name="query"
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Optional question to guide Phase 6 grounded synthesis..."
              className="w-full rounded-lg border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs text-ink-primary"
            />
          </label>

          <div className="flex flex-wrap items-center justify-between gap-3 sm:col-span-2 lg:col-span-3">
            <label className="inline-flex items-center gap-2 text-xs text-ink-secondary">
              <input
                id="research-use-llm"
                name="useLlm"
                type="checkbox"
                checked={useLlm}
                onChange={(e) => setUseLlm(e.target.checked)}
                className="rounded border-border-strong"
              />
              Request grounded Gemini free-tier synthesis (skips safely if unavailable)
            </label>
            <button
              type="submit"
              disabled={mutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white hover:bg-accent-strong disabled:opacity-50"
            >
              {mutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Play className="h-3.5 w-3.5" />
              )}
              Execute Research
            </button>
          </div>
        </form>
      </Card>

      {mutation.isError ? <ErrorState error={mutation.error} /> : null}

      {res ? (
        <div className="space-y-5">
          <Card className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-ink-primary">Execution Plan</h3>
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={res.status === "completed" ? "success" : "warning"}>
                  {humanizeToken(res.status)}
                </Badge>
                <Badge tone={res.plan.llm_used ? "success" : "neutral"}>
                  LLM: {res.plan.llm_used ? "Used" : humanizeToken(res.plan.llm_status)}
                </Badge>
              </div>
            </div>
            <dl className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="text-ink-muted">Objective</dt>
                <dd className="mt-0.5 font-medium text-ink-primary">{res.plan.objective}</dd>
              </div>
              <div>
                <dt className="text-ink-muted">Resolved Entities</dt>
                <dd className="mt-0.5 font-medium text-ink-primary">
                  {res.plan.resolved_entities.join(", ") || "None"}
                </dd>
              </div>
              <div>
                <dt className="text-ink-muted">Evidence Retrieved</dt>
                <dd className="mt-0.5 font-mono font-semibold text-ink-primary">
                  {res.plan.evidence_retrieved}
                </dd>
              </div>
              <div>
                <dt className="text-ink-muted">Data Sources Consulted</dt>
                <dd className="mt-0.5 text-ink-secondary">
                  {res.plan.data_sources_consulted.join(", ") || "—"}
                </dd>
              </div>
            </dl>
            {res.plan.missing_information.length ? (
              <p className="text-xs text-amber-700 dark:text-amber-300">
                Missing information: {res.plan.missing_information.join(", ")}
              </p>
            ) : null}
            {res.warnings.length ? (
              <ul className="list-disc space-y-1 pl-4 text-xs text-amber-700 dark:text-amber-300">
                {res.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            ) : null}
          </Card>

          {res.candidates.length ? (
            <Card className="space-y-2 border-amber-500/40">
              <h3 className="text-sm font-semibold text-amber-700 dark:text-amber-300">
                Ambiguous Entity Candidates
              </h3>
              <ul className="space-y-1 text-xs text-ink-secondary">
                {res.candidates.map((c) => (
                  <li key={c.company_id}>
                    <strong>{c.canonical_name}</strong> (ID {c.company_id} ·{" "}
                    {c.primary_ticker ?? "—"} · {c.exchange ?? "—"})
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}

          <Card className="space-y-2">
            <h3 className="text-sm font-semibold text-ink-primary">Structured Research Output</h3>
            <pre className="max-h-96 overflow-auto rounded-lg border border-border-subtle bg-surface-elevated p-3 font-mono text-[11px] text-ink-secondary">
              {JSON.stringify(res.data, null, 2)}
            </pre>
          </Card>

          <DisclaimerBanner text={res.disclaimer} />
        </div>
      ) : null}
    </div>
  );
}
