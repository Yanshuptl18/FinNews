import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { Card } from "../components/ui/Card";
import { PageHeader } from "../components/ui/PageHeader";
import { fieldLabelClass, inputClass, selectClass } from "../components/ui/FormControls";
import { DisclaimerBanner, EmptyState, ErrorState } from "../components/common/StateViews";
import { MagneticWrapper } from "../components/motion/MagneticWrapper";
import { ProgressButton } from "../components/motion/ProgressButton";
import { ToggleSquash } from "../components/motion/ToggleSquash";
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
      <PageHeader
        eyebrow="Multi-Module Workbench"
        title="Unified Research"
        description="Run company, competitor, event, macro, sector, or report workflows from a single coordinated workspace."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="h-fit lg:sticky lg:top-20 lg:col-span-4">
          <h3 className="mb-4 border-b border-border-subtle pb-3 text-sm font-semibold text-ink-primary">
            Configure Workflow
          </h3>
          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div>
              <label htmlFor="research-type" className={fieldLabelClass}>
                Research Type
              </label>
              <select
                id="research-type"
                name="researchType"
                value={researchType}
                onChange={(e) => setResearchType(e.target.value as ResearchType)}
                className={selectClass}
              >
                {RESEARCH_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {humanizeToken(t)}
                  </option>
                ))}
              </select>
            </div>

            {researchType === "research_report" ? (
              <div>
                <label htmlFor="research-report-type" className={fieldLabelClass}>
                  Report Type
                </label>
                <select
                  id="research-report-type"
                  name="reportType"
                  value={reportType}
                  onChange={(e) => setReportType(e.target.value as ReportType)}
                  className={selectClass}
                >
                  {REPORT_TYPES.map((rt) => (
                    <option key={rt} value={rt}>
                      {humanizeToken(rt)}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="research-period" className={fieldLabelClass}>
                  Period
                </label>
                <select
                  id="research-period"
                  name="period"
                  value={period}
                  onChange={(e) => setPeriod(e.target.value as ResearchPeriod)}
                  className={selectClass}
                >
                  <option value="last_24_hours">24 hours</option>
                  <option value="last_7_days">7 days</option>
                  <option value="last_30_days">30 days</option>
                  <option value="last_90_days">90 days</option>
                </select>
              </div>

              <div>
                <label htmlFor="research-answer-style" className={fieldLabelClass}>
                  Style
                </label>
                <select
                  id="research-answer-style"
                  name="answerStyle"
                  value={answerStyle}
                  onChange={(e) => setAnswerStyle(e.target.value as AnswerStyle)}
                  className={selectClass}
                >
                  <option value="detailed">Detailed</option>
                  <option value="concise">Concise</option>
                  <option value="executive_brief">Executive</option>
                  <option value="comparison">Comparison</option>
                  <option value="risk_analysis">Risk Analysis</option>
                </select>
              </div>
            </div>

            {showCompany ? (
              <div>
                <label htmlFor="research-company" className={fieldLabelClass}>
                  Company (name, ticker, CIK, or ID)
                </label>
                <input
                  id="research-company"
                  name="company"
                  type="text"
                  value={company}
                  onChange={(e) => setCompany(e.target.value)}
                  placeholder="e.g. MSFT or Microsoft"
                  className={inputClass}
                />
              </div>
            ) : null}

            {showCompanies ? (
              <div>
                <label htmlFor="research-companies" className={fieldLabelClass}>
                  Companies (comma-separated, 2–4)
                </label>
                <input
                  id="research-companies"
                  name="companies"
                  type="text"
                  value={companiesCsv}
                  onChange={(e) => setCompaniesCsv(e.target.value)}
                  placeholder="e.g. MSFT, AAPL"
                  className={inputClass}
                />
              </div>
            ) : null}

            {showEvent ? (
              <div>
                <label htmlFor="research-event-id" className={fieldLabelClass}>
                  Event ID
                </label>
                <input
                  id="research-event-id"
                  name="eventId"
                  type="number"
                  min={1}
                  value={eventId}
                  onChange={(e) => setEventId(e.target.value)}
                  placeholder="e.g. 1"
                  className={inputClass}
                />
              </div>
            ) : null}

            {showSector ? (
              <div>
                <label htmlFor="research-sector" className={fieldLabelClass}>
                  Sector
                </label>
                <input
                  id="research-sector"
                  name="sector"
                  type="text"
                  value={sector}
                  onChange={(e) => setSector(e.target.value)}
                  placeholder="e.g. Technology"
                  className={inputClass}
                />
              </div>
            ) : null}

            {showSeries ? (
              <div>
                <label htmlFor="research-series" className={fieldLabelClass}>
                  Series IDs (comma-separated)
                </label>
                <input
                  id="research-series"
                  name="series"
                  type="text"
                  value={seriesCsv}
                  onChange={(e) => setSeriesCsv(e.target.value)}
                  placeholder="e.g. CPIAUCSL, FP.CPI.TOTL.ZG"
                  className={inputClass}
                />
              </div>
            ) : null}

            <div>
              <label htmlFor="research-query" className={fieldLabelClass}>
                Optional Research Objective
              </label>
              <input
                id="research-query"
                name="query"
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Optional guiding question..."
                className={inputClass}
              />
            </div>

            <div className="pt-1">
              <ToggleSquash
                id="research-use-llm"
                name="useLlm"
                checked={useLlm}
                onChange={setUseLlm}
                label="Include grounded AI synthesis (skips safely if unavailable)"
              />
            </div>

            <MagneticWrapper className="block w-full">
              <ProgressButton
                type="submit"
                isLoading={mutation.isPending}
                isSuccess={mutation.isSuccess}
                isError={mutation.isError}
                loadingLabel="Executing..."
                successLabel="Complete"
                errorLabel="Failed"
                className="w-full"
              >
                <Play className="h-3.5 w-3.5" />
                Execute Research
              </ProgressButton>
            </MagneticWrapper>
          </form>
        </Card>

        <div className="space-y-5 lg:col-span-8">
          {mutation.isError ? <ErrorState error={mutation.error} /> : null}

          {!res && !mutation.isPending ? (
            <EmptyState
              title="Ready to run research"
              description="Choose a workflow type and parameters on the left, then click Execute Research to inspect the coordinated plan and evidence output."
            />
          ) : null}

          {res ? (
            <>
              <Card flush className="overflow-hidden">
                <div className="fn-lowkey-panel flex flex-wrap items-center justify-between gap-2 border-b border-chrome-border px-5 py-3.5 text-chrome-ink">
                  <h3 className="text-sm font-semibold">Execution Plan</h3>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-md border border-[#2e8b6c]/50 bg-[#176b50]/30 px-2 py-0.5 text-[11px] font-medium text-[#6cd0ad]">
                      {humanizeToken(res.status)}
                    </span>
                    <span className="rounded-md border border-chrome-border bg-chrome-surface px-2 py-0.5 text-[11px] text-chrome-muted">
                      Synthesis: {res.plan.llm_used ? "Used" : humanizeToken(res.plan.llm_status)}
                    </span>
                  </div>
                </div>
                <div className="space-y-3 p-5">
                  <dl className="grid grid-cols-1 gap-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
                    <div>
                      <dt className="text-[11px] text-ink-muted">Objective</dt>
                      <dd className="mt-0.5 font-medium text-ink-primary">{res.plan.objective}</dd>
                    </div>
                    <div>
                      <dt className="text-[11px] text-ink-muted">Resolved Entities</dt>
                      <dd className="mt-0.5 font-medium text-ink-primary">
                        {res.plan.resolved_entities.join(", ") || "None"}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[11px] text-ink-muted">Evidence Items</dt>
                      <dd className="mt-0.5 font-mono text-base font-semibold text-ink-primary">
                        {res.plan.evidence_retrieved}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[11px] text-ink-muted">Data Sources</dt>
                      <dd className="mt-0.5 text-ink-secondary">
                        {res.plan.data_sources_consulted.join(", ") || "—"}
                      </dd>
                    </div>
                  </dl>
                  {res.plan.missing_information.length ? (
                    <p className="rounded-lg border border-caution-border bg-caution-muted/40 px-3 py-2 text-xs text-ink-secondary">
                      Missing information: {res.plan.missing_information.join(", ")}
                    </p>
                  ) : null}
                  {res.warnings.length ? (
                    <ul className="list-disc space-y-1 pl-4 text-xs text-ink-secondary">
                      {res.warnings.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              </Card>

              {res.candidates.length ? (
                <Card className="space-y-2 border-l-2 border-l-caution bg-caution-muted/30">
                  <h3 className="text-sm font-semibold text-ink-primary">
                    Ambiguous Entity Candidates
                  </h3>
                  <ul className="space-y-1 text-xs text-ink-secondary">
                    {res.candidates.map((c) => (
                      <li key={c.company_id}>
                        <strong className="text-ink-primary">{c.canonical_name}</strong> (ID{" "}
                        {c.company_id} · {c.primary_ticker ?? "—"} · {c.exchange ?? "—"})
                      </li>
                    ))}
                  </ul>
                </Card>
              ) : null}

              <Card flush>
                <div className="border-b border-border-subtle px-5 py-3.5">
                  <h3 className="text-sm font-semibold text-ink-primary">
                    Structured Research Output
                  </h3>
                </div>
                <div className="p-5">
                  <pre className="max-h-[480px] overflow-auto rounded-lg border border-border-subtle bg-surface-tint p-4 font-mono text-[11px] leading-relaxed text-ink-secondary">
                    {JSON.stringify(res.data, null, 2)}
                  </pre>
                </div>
              </Card>

              <DisclaimerBanner text={res.disclaimer} />
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
