import { apiClient } from "./apiClient";

export interface ManualRefreshLatestRequest {
  id: number;
  status: string;
  execution_mode: string;
  requested_at: string;
  started_at: string | null;
  completed_at: string | null;
  error_message: string | null;
}

export interface ManualRefreshStatusResponse {
  state: "ready" | "running" | "rate_limited" | "failed";
  execution_backend: "github_actions_dispatch" | "backend_bounded_best_effort";
  global_limit_per_hour: number;
  used_last_hour: number;
  remaining_last_hour: number;
  quota_reset_at: string | null;
  is_running: boolean;
  last_successful_update_at: string | null;
  latest_request: ManualRefreshLatestRequest | null;
}

export interface ManualRefreshTriggerResponse {
  accepted: boolean;
  request_id?: number;
  execution_mode?: string;
  reason?: string;
  message: string;
  retry_after_seconds?: number;
  status: ManualRefreshStatusResponse;
}

export interface SourceCatalogEntry {
  source_id: string;
  name: string;
  provider_type: string;
  country: string;
  region: string;
  category: string;
  url: string;
  enabled: boolean;
  configured: boolean;
  licensing_status:
    | "verified_permitted"
    | "restricted"
    | "permission_required"
    | "unknown"
    | "disabled";
  priority: number;
  official_institution: boolean;
  feed_verified: boolean;
  health_status:
    | "healthy"
    | "degraded"
    | "temporarily_unavailable"
    | "disabled"
    | "license_verification_required";
  last_status: string | null;
  last_success_at: string | null;
  last_attempt_at: string | null;
  license_notes: string;
}

export interface SourceCatalogResponse {
  summary: {
    total_catalog_sources: number;
    enabled_sources: number;
    indian_enabled_sources: number;
    global_enabled_sources: number;
    disabled_sources: number;
    restricted_or_license_required: number;
  };
  sources: SourceCatalogEntry[];
}

export interface StorageStatusResponse {
  database_size_bytes: number | null;
  storage_limit_bytes: number;
  usage_percent: number | null;
  warning_level: "ok" | "info" | "warning" | "critical" | "unknown";
  thresholds_percent: {
    info: number;
    warning: number;
    critical: number;
  };
  largest_tables: Array<{ table: string; total_bytes: number }>;
  documents_by_provider: Record<string, number>;
  documents_by_age: {
    last_30_days: number;
    days_30_to_90: number;
    older_than_90_days: number;
  };
  retention_policy_days: Record<string, number | string>;
  expired_candidates_preview: {
    expired_news_docs: number;
    expired_sec_docs: number;
    protected_docs_skipped: number;
    chunks_deleted: number;
    events_deleted: number;
    ingestion_runs_deleted: number;
  };
  recent_cleanup_runs: Array<{
    id: number;
    mode: string;
    status: string;
    started_at: string;
    completed_at: string | null;
    expired_news_docs: number;
    expired_sec_docs: number;
    protected_docs_skipped: number;
    chunks_deleted: number;
    bm25_terms_deleted: number;
    events_deleted: number;
    ingestion_runs_deleted: number;
    error_message: string | null;
  }>;
}

export async function fetchRefreshStatus(
  signal?: AbortSignal
): Promise<ManualRefreshStatusResponse> {
  const { data } = await apiClient.get<ManualRefreshStatusResponse>(
    "/api/v1/sources/refresh/status",
    { signal }
  );
  return data;
}

export async function triggerManualRefresh(): Promise<ManualRefreshTriggerResponse> {
  const { data } = await apiClient.post<ManualRefreshTriggerResponse>(
    "/api/v1/sources/refresh",
    {}
  );
  return data;
}

export async function fetchSourceCatalog(signal?: AbortSignal): Promise<SourceCatalogResponse> {
  const { data } = await apiClient.get<SourceCatalogResponse>("/api/v1/sources/catalog", {
    signal,
  });
  return data;
}

export async function fetchStorageStatus(signal?: AbortSignal): Promise<StorageStatusResponse> {
  const { data } = await apiClient.get<StorageStatusResponse>("/api/v1/sources/storage-status", {
    signal,
  });
  return data;
}
