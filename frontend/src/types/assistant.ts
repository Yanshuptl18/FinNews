export type AnswerStyle =
  | "concise"
  | "detailed"
  | "technical"
  | "executive_brief"
  | "comparison"
  | "timeline"
  | "risk_analysis";

export interface VerifiedClaimRecord {
  claim_id: string;
  claim_text: string;
  claim_type: string;
  evidence_ids: string[];
  verification_status: "verified" | "unsupported" | "invalid_reference";
  validation_explanation: string;
}

export interface FinancialMetricItem {
  metric_name: string;
  value: string;
  currency: string | null;
  unit: string | null;
  reporting_period: string | null;
  evidence_ids: string[];
}

export interface ServerCitationRecord {
  citation_id: string;
  evidence_id: string;
  document_id: number;
  chunk_id: number;
  title: string;
  publisher: string;
  source_url: string;
  published_at: string | null;
  retrieved_at: string;
  content_type: string;
  source_completeness: string;
  chunk_index: number;
}

export interface AssistantAnswerRequest {
  query: string;
  answer_style?: AnswerStyle;
  candidate_k?: number;
  evidence_limit?: number;
  company_ids?: number[];
  event_types?: string[];
  since?: string;
  until?: string;
}

export interface AssistantAnswerResponse {
  answer_status: string;
  answer_style: AnswerStyle;
  provider_name: string;
  model_name: string;
  prompt_version: string;
  cache_hit: boolean;
  answer: string | null;
  executive_summary: string | null;
  key_findings: VerifiedClaimRecord[];
  company_analysis: string[];
  event_analysis: string[];
  financial_metrics: FinancialMetricItem[];
  risks: string[];
  opportunities: string[];
  contradictions_summary: string[];
  limitations: string[];
  citations: ServerCitationRecord[];
  evidence_sufficiency: string;
  evidence_count: number;
  corroboration_label: string;
  retrieval_mode: string;
  retrieval_degraded: boolean;
  usage: {
    prompt_tokens: number | null;
    output_tokens: number | null;
    total_tokens: number | null;
  };
  warnings: string[];
  generation_latency_ms: number;
  end_to_end_latency_ms: number;
  disclaimer: string;
}

export interface AssistantStatusResponse {
  llm: {
    provider_name?: string;
    model_name?: string;
    configured?: boolean;
    healthy?: boolean;
    status?: string;
    detail?: string;
    paid_fallback_enabled?: boolean;
    local_llm_enabled?: boolean;
    provider_context_caching_enabled?: boolean;
    [key: string]: unknown;
  };
  metrics: Record<string, unknown>;
  cache_entries: number;
  cache_max_entries: number;
  cache_ttl_seconds: number;
}

export interface AssistantQuotaResponse {
  provider: string;
  model: string;
  quota: {
    max_requests_per_minute?: number;
    used_requests_last_minute?: number;
    max_requests_per_day?: number;
    used_requests_last_day?: number;
    measured_prompt_tokens?: number;
    measured_output_tokens?: number;
    measured_total_tokens?: number;
    cooldown_remaining_seconds?: number;
    disabled_category?: string | null;
    disabled_reason?: string | null;
    paid_fallback_enabled?: boolean;
    estimated_cost_inr?: number;
    [key: string]: unknown;
  };
}
