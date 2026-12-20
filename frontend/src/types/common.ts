export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  has_next: boolean;
}

export interface DependencyCheck {
  status: "ok" | "unavailable";
  latency_ms: number | null;
  detail: string;
}

export interface HealthSummaryResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  environment: string;
  phase: string;
  timestamp: string;
  checks: {
    database?: DependencyCheck;
    [key: string]: DependencyCheck | undefined;
  };
}

export interface SourcesHealthResponse {
  total_sources: number;
  configured_sources: number;
  database_available: boolean;
  schedule: Record<string, unknown>;
  sources: Array<{
    name: string;
    provider_type: string;
    is_enabled: boolean;
    configured: boolean;
    configuration_note: string | null;
    last_status: string | null;
    last_attempt_at: string | null;
    last_success_at: string | null;
    last_error: string | null;
  }>;
}

export interface IntelligenceStatusResponse {
  processing_version: string;
  sentiment_backend: string;
  is_processing: boolean;
  documents_total: number;
  documents_completed: number;
  documents_failed: number;
  documents_pending: number;
  companies_total: number;
  events_total: number;
  sentiment_results_total: number;
  disclaimer: string;
}

export interface ApiErrorInfo {
  statusCode: number | null;
  code: string;
  message: string;
  isRateLimited: boolean;
  isNetworkError: boolean;
}
