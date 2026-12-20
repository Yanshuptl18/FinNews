import { apiClient } from "./apiClient";
import type {
  HealthSummaryResponse,
  IntelligenceStatusResponse,
  SourcesHealthResponse,
} from "../types/common";

export async function fetchHealthSummary(signal?: AbortSignal): Promise<HealthSummaryResponse> {
  const { data } = await apiClient.get<HealthSummaryResponse>("/api/v1/health", { signal });
  return data;
}

export async function fetchSourcesHealth(signal?: AbortSignal): Promise<SourcesHealthResponse> {
  const { data } = await apiClient.get<SourcesHealthResponse>("/api/v1/sources/health", {
    signal,
  });
  return data;
}

export async function fetchIntelligenceStatus(
  signal?: AbortSignal
): Promise<IntelligenceStatusResponse> {
  const { data } = await apiClient.get<IntelligenceStatusResponse>(
    "/api/v1/intelligence/status",
    { signal }
  );
  return data;
}
