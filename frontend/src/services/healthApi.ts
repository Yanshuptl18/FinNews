import { apiClient } from "./apiClient";
import type { IntelligenceStatusResponse } from "../types/common";

export async function fetchIntelligenceStatus(
  signal?: AbortSignal
): Promise<IntelligenceStatusResponse> {
  const { data } = await apiClient.get<IntelligenceStatusResponse>(
    "/api/v1/intelligence/status",
    { signal }
  );
  return data;
}
