import { apiClient } from "./client";
import type { HealthSummaryResponse } from "../types/api";

export async function fetchHealthSummary(): Promise<HealthSummaryResponse> {
  const { data } = await apiClient.get<HealthSummaryResponse>("/api/v1/health");
  return data;
}
