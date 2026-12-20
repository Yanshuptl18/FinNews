import type { AnswerStyle } from "./assistant";

export type ResearchPeriod =
  | "last_24_hours"
  | "last_7_days"
  | "last_30_days"
  | "last_90_days"
  | "custom";

export type ResearchType =
  | "company_intelligence"
  | "competitor_comparison"
  | "event_analysis"
  | "risk_analysis"
  | "opportunity_analysis"
  | "macro_research"
  | "sector_research"
  | "research_report";

export type ReportType =
  | "company_intelligence"
  | "company_financial_news"
  | "competitor_comparison"
  | "financial_event_analysis"
  | "risk_and_opportunity"
  | "macroeconomic_intelligence"
  | "sector_intelligence";

export type ConfidenceCategory =
  | "strong_evidence"
  | "moderate_evidence"
  | "limited_evidence"
  | "unverified";

export interface EvidenceReference {
  evidence_id: string;
  document_id: number;
  chunk_id: number | null;
  title: string;
  publisher: string;
  source_url: string;
  published_at: string | null;
  retrieved_at: string;
  content_completeness: string;
  citation_validated: boolean;
}

export interface ExtractedFinancialMetric {
  metric_name: string;
  value: number;
  display_value: string;
  currency: string | null;
  unit: string | null;
  normalized_value: number;
  reporting_period: string | null;
  value_basis: "actual" | "estimated" | "guidance" | "unspecified";
  evidence_id: string;
  document_id: number;
  publisher: string;
  source_url: string;
  published_at: string | null;
  excerpt: string;
}

export interface SentimentSnapshot {
  total: number;
  positive: number;
  negative: number;
  neutral: number;
  positive_ratio: number;
  negative_ratio: number;
  neutral_ratio: number;
  recent_trend: string;
  earliest_at: string | null;
  latest_at: string | null;
  analysis_method: string;
  model_version: string;
  disclaimer: string;
  timeline: Array<{
    date: string;
    positive: number;
    negative: number;
    neutral: number;
  }>;
}

export interface FindingRecord {
  finding_id: string;
  subject_label: string;
  company_id: number | null;
  finding_type: "risk" | "opportunity";
  category: string;
  title: string;
  description: string;
  event_id: number | null;
  evidence_ids: string[];
  supporting_sources: string[];
  document_count: number;
  independent_source_count: number;
  first_observed_at: string | null;
  latest_observed_at: string | null;
  confidence: ConfidenceCategory;
  evidence_strength: string;
  limitations: string[];
  contradictory_evidence: string[];
  monitoring_indicators: string[];
}

export interface CompanyIntelligenceProfile {
  company_id: number;
  canonical_name: string;
  legal_name: string | null;
  primary_ticker: string | null;
  exchange: string | null;
  country_code: string | null;
  sector: string | null;
  industry: string | null;
  cik: string | null;
  isin: string | null;
  website: string | null;
  description: string | null;
  identifiers: Array<{
    identifier_type: string;
    identifier_value: string;
    source: string;
    confidence: number;
  }>;
  period_label: string;
  period_since: string | null;
  period_until: string | null;
  data_coverage: {
    document_count: number;
    event_count: number;
    distinct_publishers: number;
    publishers: string[];
    chunk_validated_citations: number;
    content_completeness: Record<string, number>;
    earliest_published_at: string | null;
    latest_published_at: string | null;
    period_label: string;
  };
  recent_developments: Array<{
    document_id: number;
    evidence_id: string;
    title: string;
    publisher: string;
    source_url: string;
    published_at: string | null;
    document_type: string;
    content_completeness: string;
    summary_text: string | null;
    summary_type: string | null;
    is_primary_company: boolean;
    relevance_score: number;
  }>;
  financial_metrics: ExtractedFinancialMetric[];
  sentiment: SentimentSnapshot;
  events: Array<{
    event_id: number;
    event_type: string;
    title: string;
    description: string | null;
    event_date: string | null;
    first_reported_at: string;
    last_updated_at: string;
    confidence: number;
    importance_score: number;
    status: string;
    document_count: number;
    distinct_publishers: number;
    evidence_ids: string[];
    has_possible_syndication: boolean;
    contradictory_notes: string[];
  }>;
  risks: FindingRecord[];
  opportunities: FindingRecord[];
  contradictions: string[];
  references: EvidenceReference[];
  limitations: string[];
  market_price_note: string;
  disclaimer: string;
}

export interface CompanyCandidate {
  company_id: number;
  canonical_name: string;
  primary_ticker: string | null;
  exchange: string | null;
  cik: string | null;
  country_code: string | null;
  sector: string | null;
  match_reason: string;
}

export interface MetricComparisonRow {
  metric_name: string;
  compatible: boolean;
  compatibility_reason: string;
  entries: Array<{
    company_id: number;
    company_name: string;
    available: boolean;
    display_value?: string;
    value?: number;
    currency?: string | null;
    unit?: string | null;
    reporting_period?: string | null;
    value_basis?: string;
    evidence_id?: string;
    source_url?: string;
    publisher?: string;
    note?: string;
  }>;
}

export interface CompanyCompareResponse {
  status: string;
  unresolved_token?: string;
  message?: string;
  candidates?: CompanyCandidate[];
  companies?: Array<{
    company_id: number;
    canonical_name: string;
    primary_ticker: string | null;
    exchange: string | null;
    sector: string | null;
    document_count: number;
    event_count: number;
  }>;
  dimensions_requested?: string[];
  period_label?: string;
  executive_summary?: string;
  metric_comparison_table?: MetricComparisonRow[];
  similarities?: string[];
  differences?: string[];
  significant_developments?: Record<
    string,
    Array<{
      document_id: number;
      evidence_id: string;
      title: string;
      publisher: string;
      published_at: string | null;
      source_url: string;
    }>
  >;
  risks_by_company?: Record<
    string,
    Array<{
      finding_id: string;
      category: string;
      title: string;
      confidence: string;
      evidence_ids: string[];
    }>
  >;
  opportunities_by_company?: Record<
    string,
    Array<{
      finding_id: string;
      category: string;
      title: string;
      confidence: string;
      evidence_ids: string[];
    }>
  >;
  sentiment_by_company?: Record<
    string,
    {
      total: number;
      positive: number;
      negative: number;
      neutral: number;
      recent_trend: string;
      disclaimer: string;
    }
  >;
  sector_candidates_note?: Array<{
    company_id: number;
    canonical_name: string;
    primary_ticker: string | null;
    sector: string | null;
    relationship_note: string;
  }>;
  contradictions_and_missing?: string[];
  references?: EvidenceReference[];
  limitations?: string[];
  market_price_note?: string;
  disclaimer?: string;
}

export interface EventImpactAnalysis {
  event_id: number;
  event_title: string;
  event_category: string;
  event_date: string | null;
  first_detected_at: string;
  last_updated_at: string;
  status: string;
  companies_involved: Array<{
    company_id: number;
    canonical_name: string;
    primary_ticker: string | null;
    sector: string | null;
    is_primary: boolean;
  }>;
  qualitative_impact: string;
  impact_rationale: string;
  corroboration_label: string;
  distinct_publishers: number;
  independent_source_estimate: number;
  syndicated_count: number;
  document_count: number;
  observed_sentiment: SentimentSnapshot;
  contradictions: Array<{
    label: string;
    metric_or_topic: string;
    claim_a_publisher: string;
    claim_a_excerpt: string;
    claim_b_publisher: string;
    claim_b_excerpt: string;
    explanation: string;
  }>;
  analytical_breakdown: Record<string, string>;
  related_documents: Array<{
    document_id: number;
    evidence_id: string;
    title: string;
    publisher: string;
    source_url: string;
    published_at: string | null;
    content_completeness: string;
    relationship_type: string;
  }>;
  references: EvidenceReference[];
  limitations: string[];
  market_price_impact: string;
  disclaimer: string;
}

export interface IndicatorAnalysis {
  series_id: number;
  series_code: string;
  series_title: string;
  country_code: string;
  source_name: string;
  unit: string | null;
  frequency: string | null;
  observation_count: number;
  missing_observation_count: number;
  earliest_date: string | null;
  latest_date: string | null;
  latest_value: number | null;
  previous_date: string | null;
  previous_value: number | null;
  period_change_abs: number | null;
  period_change_pct: number | null;
  change_validity_note: string;
  trend: string;
  last_retrieved_at: string | null;
  freshness_days: number | null;
  observations: Array<{
    observation_date: string;
    value: number | null;
    unit: string | null;
    retrieved_at: string | null;
  }>;
}

export interface MacroAnalysisResult {
  research_question: string | null;
  sector_context: string | null;
  indicators: IndicatorAnalysis[];
  not_found_series_ids: string[];
  observed_developments: string[];
  potential_business_implications: string[];
  contradictory_signals: string[];
  limitations: string[];
  disclaimer: string;
  llm_synthesis?: Record<string, unknown> | null;
  llm_used?: boolean;
  llm_status?: string;
}

export interface ReportSummaryRead {
  id: number;
  report_uid: string;
  report_type: string;
  title: string;
  subject_label: string;
  primary_company_id: number | null;
  event_id: number | null;
  sector: string | null;
  period_label: string | null;
  status: string;
  evidence_count: number;
  citation_count: number;
  source_count: number;
  llm_used: boolean;
  model_name: string | null;
  executive_summary: string;
  size_bytes: number;
  generated_at: string;
}

export interface ReportPayload {
  cover: {
    brand: string;
    report_uid: string;
    title: string;
    report_type: string;
    generated_at: string;
    subject_label: string;
    analysis_period: string;
    period_start: string | null;
    period_end: string | null;
    status: string;
  };
  executive_summary: string;
  key_findings: Array<{
    text: string;
    type: string;
    evidence_ids: string[];
  }>;
  detailed_analysis: Record<string, unknown>;
  historical_context: string[];
  contradictions_and_uncertainty: string[];
  data_coverage: Record<string, unknown>;
  limitations: string[];
  llm_synthesis: Record<string, unknown> | null;
  conclusion: string;
  references: EvidenceReference[];
  disclaimer: string;
}

export interface ReportDetailRead extends ReportSummaryRead {
  payload: ReportPayload;
}

export interface ResearchPlan {
  research_type: ResearchType;
  objective: string;
  resolved_entities: string[];
  period_label: string;
  dimensions: string[];
  data_sources_consulted: string[];
  evidence_retrieved: number;
  missing_information: string[];
  llm_requested: boolean;
  llm_used: boolean;
  llm_status: string;
}

export interface ResearchExecuteRequest {
  research_type: ResearchType;
  query?: string;
  company?: string;
  company_id?: number;
  companies?: string[];
  event_id?: number;
  sector?: string;
  series_ids?: string[];
  period?: ResearchPeriod;
  since?: string;
  until?: string;
  dimensions?: string[];
  report_type?: ReportType;
  answer_style?: AnswerStyle;
  use_llm?: boolean;
}

export interface ResearchExecuteResponse {
  status: string;
  research_type: ResearchType;
  plan: ResearchPlan;
  data: Record<string, unknown>;
  candidates: CompanyCandidate[];
  llm_synthesis: Record<string, unknown> | null;
  warnings: string[];
  disclaimer: string;
}
