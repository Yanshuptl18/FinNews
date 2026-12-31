import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppProviders } from "./app/providers";
import { createAppQueryClient } from "./app/appContexts";
import { App } from "./App";
import { safeExternalUrl } from "./utils/format";

vi.mock("./services/healthApi", () => ({
  fetchHealthSummary: vi.fn().mockResolvedValue({
    status: "ok",
    service: "FinNews",
    version: "0.7.0",
    environment: "test",
    phase: "phase-7-research-engine",
    timestamp: "2026-12-20T00:00:00Z",
    checks: { database: { status: "ok", latency_ms: 2.1, detail: "Connected." } },
  }),
  fetchSourcesHealth: vi.fn().mockResolvedValue({
    total_sources: 5,
    configured_sources: 4,
    database_available: true,
    schedule: {},
    sources: [],
  }),
  fetchIntelligenceStatus: vi.fn().mockResolvedValue({
    processing_version: "phase3-v1",
    sentiment_backend: "lexicon",
    is_processing: false,
    documents_total: 12,
    documents_completed: 10,
    documents_failed: 0,
    documents_pending: 2,
    companies_total: 4,
    events_total: 3,
    sentiment_results_total: 10,
    disclaimer: "Sentiment is not a stock prediction.",
  }),
}));

vi.mock("./services/newsApi", () => ({
  fetchNews: vi.fn().mockResolvedValue({
    items: [
      {
        id: 1,
        source_id: 1,
        source_name: "gdelt",
        external_id: null,
        document_type: "news_article",
        title: "Central Bank Holds Benchmark Rates Steady",
        description: null,
        snippet: null,
        original_url: "https://example.com/rates",
        canonical_url: "https://example.com/rates",
        publisher: "Global Wire",
        language: "en",
        published_at: "2026-12-19T10:00:00Z",
        ingested_at: "2026-12-19T10:05:00Z",
        content_completeness: "metadata_only",
        content_hash: "abc123",
      },
    ],
    total: 1,
    page: 1,
    page_size: 15,
    has_next: false,
  }),
  fetchNewsDetail: vi.fn().mockResolvedValue({
    id: 1,
    source_id: 1,
    source_name: "gdelt",
    external_id: null,
    document_type: "news_article",
    title: "Central Bank Holds Benchmark Rates Steady",
    description: null,
    snippet: null,
    original_url: "https://example.com/rates",
    canonical_url: "https://example.com/rates",
    publisher: "Global Wire",
    language: "en",
    published_at: "2026-12-19T10:00:00Z",
    ingested_at: "2026-12-19T10:05:00Z",
    content_completeness: "metadata_only",
    content_hash: "abc1234567890123456789",
    permitted_content: null,
    license_metadata: {},
    metadata: {},
    updated_at: "2026-12-19T10:05:00Z",
    created_at: "2026-12-19T10:05:00Z",
  }),
}));

vi.mock("./services/companyApi", () => ({
  fetchCompanies: vi.fn().mockResolvedValue({
    items: [
      {
        id: 1,
        canonical_name: "Alpha Tech Inc.",
        legal_name: "Alpha Tech Incorporated",
        primary_ticker: "ALPH",
        exchange: "NASDAQ",
        country_code: "USA",
        industry: "Software",
        sector: "Technology",
        cik: "0001111111",
        isin: null,
        website: null,
        description: null,
        updated_at: "2026-12-19T00:00:00Z",
      },
    ],
    total: 1,
    page: 1,
    page_size: 20,
    has_next: false,
  }),
  fetchSentimentOverview: vi.fn().mockResolvedValue({
    total: 2,
    positive: 1,
    negative: 0,
    neutral: 1,
    average_positive_score: 0.5,
    average_negative_score: 0.1,
    average_neutral_score: 0.4,
    analysis_method: "financial_lexicon",
    model_version: "finnews-lexicon-v1",
    disclaimer: "News sentiment does not predict stock performance.",
    timeline: [{ date: "2026-12-19", positive: 1, negative: 0, neutral: 1 }],
  }),
  fetchCompanyProfile: vi.fn().mockResolvedValue({
    company_id: 1,
    canonical_name: "Alpha Tech Inc.",
    legal_name: "Alpha Tech Incorporated",
    primary_ticker: "ALPH",
    exchange: "NASDAQ",
    country_code: "USA",
    sector: "Technology",
    industry: "Software",
    cik: "0001111111",
    isin: null,
    website: null,
    description: null,
    identifiers: [],
    period_label: "last_30_days",
    period_since: null,
    period_until: null,
    data_coverage: {
      document_count: 1,
      event_count: 1,
      distinct_publishers: 1,
      publishers: ["Global Wire"],
      chunk_validated_citations: 1,
      content_completeness: { snippet_only: 1 },
      earliest_published_at: null,
      latest_published_at: null,
      period_label: "last_30_days",
    },
    recent_developments: [],
    financial_metrics: [
      {
        metric_name: "revenue",
        value: 10,
        display_value: "$10 billion",
        currency: "USD",
        unit: "billion",
        normalized_value: 1e10,
        reporting_period: "Q32026",
        value_basis: "actual",
        evidence_id: "ev-1",
        document_id: 1,
        publisher: "SEC EDGAR",
        source_url: "https://www.sec.gov/example",
        published_at: "2026-12-19T00:00:00Z",
        excerpt: "revenue of $10 billion",
      },
    ],
    sentiment: {
      total: 0,
      positive: 0,
      negative: 0,
      neutral: 0,
      positive_ratio: 0,
      negative_ratio: 0,
      neutral_ratio: 0,
      recent_trend: "insufficient_data",
      earliest_at: null,
      latest_at: null,
      analysis_method: "none",
      model_version: "none",
      disclaimer: "Sentiment is not stock performance.",
      timeline: [],
    },
    events: [],
    risks: [],
    opportunities: [],
    contradictions: [],
    references: [
      {
        evidence_id: "ev-1",
        document_id: 1,
        chunk_id: 1,
        title: "Alpha Tech 10-Q",
        publisher: "SEC EDGAR",
        source_url: "https://www.sec.gov/example",
        published_at: "2026-12-19T00:00:00Z",
        retrieved_at: "2026-12-19T01:00:00Z",
        content_completeness: "snippet_only",
        citation_validated: true,
      },
    ],
    limitations: [],
    market_price_note:
      "Market-price impact was not evaluated because verified market-price data was unavailable.",
    disclaimer: "Not investment advice.",
  }),
}));

vi.mock("./services/eventApi", () => ({
  fetchResearchEvents: vi.fn().mockResolvedValue({
    items: [
      {
        id: 7,
        event_type: "regulatory_investigation",
        title: "Regulatory inquiry opened",
        description: "Official inquiry notice.",
        primary_company_id: 1,
        event_date: "2026-12-18",
        first_reported_at: "2026-12-18T10:00:00Z",
        last_updated_at: "2026-12-18T12:00:00Z",
        confidence: 0.85,
        importance_score: 0.9,
        status: "active",
        document_count: 1,
      },
    ],
    total: 1,
    page: 1,
    page_size: 15,
    has_next: false,
  }),
  fetchEventDetail: vi.fn().mockResolvedValue({
    id: 7,
    event_type: "regulatory_investigation",
    title: "Regulatory inquiry opened",
    description: "Official inquiry notice.",
    primary_company_id: 1,
    event_date: "2026-12-18",
    first_reported_at: "2026-12-18T10:00:00Z",
    last_updated_at: "2026-12-18T12:00:00Z",
    confidence: 0.85,
    importance_score: 0.9,
    status: "active",
    document_count: 1,
    metadata: {},
    documents: [],
  }),
  analyzeEvent: vi.fn().mockResolvedValue({
    event_id: 7,
    event_title: "Regulatory inquiry opened",
    event_category: "regulatory_investigation",
    event_date: "2026-12-18",
    first_detected_at: "2026-12-18T10:00:00Z",
    last_updated_at: "2026-12-18T12:00:00Z",
    status: "active",
    companies_involved: [],
    qualitative_impact: "potentially_negative",
    impact_rationale: "Regulatory scrutiny presents uncertainty.",
    corroboration_label: "single_source",
    distinct_publishers: 1,
    independent_source_estimate: 1,
    syndicated_count: 0,
    document_count: 1,
    observed_sentiment: {
      total: 0,
      positive: 0,
      negative: 0,
      neutral: 0,
      positive_ratio: 0,
      negative_ratio: 0,
      neutral_ratio: 0,
      recent_trend: "insufficient_data",
      earliest_at: null,
      latest_at: null,
      analysis_method: "none",
      model_version: "none",
      disclaimer: "Sentiment disclaimer.",
      timeline: [],
    },
    contradictions: [],
    analytical_breakdown: { what_happened: "Inquiry opened." },
    related_documents: [],
    references: [],
    limitations: [],
    market_price_impact:
      "Market-price impact was not evaluated because verified market-price data was unavailable.",
    disclaimer: "Not advice.",
  }),
}));

vi.mock("./services/macroApi", () => ({
  fetchEconomicSeries: vi.fn().mockResolvedValue({
    items: [
      {
        id: 1,
        source_id: 2,
        source_name: "world_bank",
        series_code: "FP.CPI.TOTL.ZG",
        name: "Inflation, consumer prices (annual %)",
        description: null,
        country_code: "USA",
        unit: "percent",
        frequency: "annual",
        metadata: {},
        updated_at: "2026-12-19T00:00:00Z",
      },
    ],
    total: 1,
    page: 1,
    page_size: 50,
    has_next: false,
  }),
  fetchEconomicSeriesDetail: vi.fn().mockResolvedValue({
    id: 1,
    source_id: 2,
    source_name: "world_bank",
    series_code: "FP.CPI.TOTL.ZG",
    name: "Inflation, consumer prices (annual %)",
    description: null,
    country_code: "USA",
    unit: "percent",
    frequency: "annual",
    metadata: {},
    updated_at: "2026-12-19T00:00:00Z",
    observations: [
      {
        id: 2,
        observation_date: "2026-01-01",
        value: null,
        unit: "percent",
        retrieved_at: "2026-12-19T00:00:00Z",
        metadata: {},
      },
      {
        id: 1,
        observation_date: "2025-01-01",
        value: "2.9",
        unit: "percent",
        retrieved_at: "2026-12-19T00:00:00Z",
        metadata: {},
      },
    ],
    observations_total: 2,
    observations_page: 1,
    observations_page_size: 60,
  }),
  analyzeMacro: vi.fn(),
}));

vi.mock("./services/reportsApi", () => ({
  fetchReports: vi.fn().mockResolvedValue({
    items: [],
    total: 0,
    page: 1,
    page_size: 15,
    has_next: false,
  }),
  fetchReportDetail: vi.fn(),
  generateReport: vi.fn(),
}));

vi.mock("./services/assistantApi", () => ({
  fetchAssistantStatus: vi.fn().mockResolvedValue({
    llm: {
      provider_name: "gemini",
      model_name: "gemini-3.5-flash-lite",
      configured: false,
    },
    metrics: {},
    cache_entries: 0,
    cache_max_entries: 256,
    cache_ttl_seconds: 1800,
  }),
  fetchAssistantQuota: vi.fn().mockResolvedValue({
    provider: "gemini",
    model: "gemini-3.5-flash-lite",
    quota: {
      max_requests_per_minute: 10,
      used_requests_last_minute: 0,
      max_requests_per_day: 200,
      used_requests_last_day: 0,
      disabled_category: "paid_billing_required",
      disabled_reason: "Free tier unavailable; no paid fallback enabled.",
    },
  }),
  askAssistant: vi.fn(),
}));

function renderAt(route: string) {
  const client = createAppQueryClient();
  return render(
    <AppProviders queryClient={client}>
      <MemoryRouter initialEntries={[route]}>
        <App />
      </MemoryRouter>
    </AppProviders>
  );
}

describe("FinNews Phase 8 Frontend", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("opens directly to the Overview dashboard without any login screen", async () => {
    renderAt("/overview");
    expect(
      await screen.findByText("Global Financial Intelligence Overview", {}, { timeout: 4000 })
    ).toBeInTheDocument();
    expect(screen.queryByText(/sign in|log in/i)).not.toBeInTheDocument();
    expect(await screen.findByText("Central Bank Holds Benchmark Rates Steady")).toBeInTheDocument();
    expect(screen.queryByText("Model Benchmark")).not.toBeInTheDocument();
    expect(screen.queryByText("RAG Evaluation")).not.toBeInTheDocument();
  });

  it("toggles dark/light theme and persists preference in localStorage", async () => {
    renderAt("/overview");
    const toggle = screen.getByRole("button", { name: /switch to light mode/i });
    fireEvent.click(toggle);
    await waitFor(() => {
      expect(window.localStorage.getItem("finnews_theme_v1")).toBe("light");
      expect(document.documentElement.classList.contains("dark")).toBe(false);
    });
  });

  it("handles corrupted watchlist localStorage gracefully and saves/removes companies", async () => {
    window.localStorage.setItem("finnews_watchlist_v1", "{bad-json");
    renderAt("/companies");
    expect(await screen.findByText("Alpha Tech Inc.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /add alpha tech inc\. to watchlist/i }));
    expect(screen.getByRole("button", { name: /remove alpha tech inc\. from watchlist/i })).toBeInTheDocument();
    const raw = window.localStorage.getItem("finnews_watchlist_v1");
    expect(raw).toContain("Alpha Tech Inc.");
  });

  it("enforces metadata-only notice on News Explorer", async () => {
    renderAt("/news");
    expect(await screen.findByText("Central Bank Holds Benchmark Rates Steady")).toBeInTheDocument();
    expect(
      screen.getByText(/metadata-only record — publisher text is not stored or reproduced/i)
    ).toBeInTheDocument();
  });

  it("renders Company Profile metrics and market-price disclaimer", async () => {
    renderAt("/companies/1");
    expect(await screen.findByText("Alpha Tech Inc.")).toBeInTheDocument();
    expect(screen.getByText(/\$10 billion \(USD\)/i)).toBeInTheDocument();
    expect(
      screen.getByText(
        "Market-price impact was not evaluated because verified market-price data was unavailable."
      )
    ).toBeInTheDocument();
  });

  it("shows missing macro observations explicitly as Missing (null) rather than zero", async () => {
    renderAt("/macro");
    expect(await screen.findByText("Missing (null)")).toBeInTheDocument();
    expect(screen.getAllByText("2.9").length).toBeGreaterThanOrEqual(1);
  });

  it("displays temporary unavailability notice transparently on Assistant page", async () => {
    renderAt("/assistant");
    expect(await screen.findByText(/evidence-only mode/i)).toBeInTheDocument();
    expect(await screen.findByText(/ai answers temporarily unavailable/i)).toBeInTheDocument();
  });

  it("runs Event qualitative impact analysis and renders market-price disclaimer", async () => {
    renderAt("/events/7");
    const btn = await screen.findByRole("button", { name: /run qualitative impact analysis/i });
    fireEvent.click(btn);
    expect(
      await screen.findByText(
        "Market-price impact was not evaluated because verified market-price data was unavailable."
      )
    ).toBeInTheDocument();
  });

  it("renders NotFoundPage on unknown routes and blocks unsafe external URLs", async () => {
    renderAt("/this-route-does-not-exist");
    expect(await screen.findByText("Page not found")).toBeInTheDocument();

    expect(safeExternalUrl("https://www.sec.gov/filing")).toBe("https://www.sec.gov/filing");
    expect(safeExternalUrl("javascript:alert(1)")).toBeNull();
    expect(safeExternalUrl("data:text/html,hi")).toBeNull();
  });

  it("renders the About FinNews page as the first landing experience and enters the app", async () => {
    renderAt("/");
    expect(await screen.findByText(/evidence before/i)).toBeInTheDocument();
    expect(await screen.findByText(/six layers\. one grounded answer\./i)).toBeInTheDocument();
    expect(screen.getByText(/layer 04 \/ 06/i)).toBeInTheDocument();
    expect(screen.queryByText(/technology stack/i)).not.toBeInTheDocument();

    const exploreLinks = screen.getAllByRole("link", { name: /explore finnews/i });
    expect(exploreLinks.length).toBeGreaterThanOrEqual(1);
    fireEvent.click(exploreLinks[0]);
    expect(
      await screen.findByText("Global Financial Intelligence Overview", {}, { timeout: 4000 })
    ).toBeInTheDocument();
  });
});
