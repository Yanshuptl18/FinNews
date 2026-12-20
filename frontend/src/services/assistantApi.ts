import { apiClient } from "./apiClient";
import type {
  AssistantAnswerRequest,
  AssistantAnswerResponse,
  AssistantQuotaResponse,
  AssistantStatusResponse,
} from "../types/assistant";

export async function fetchAssistantStatus(
  signal?: AbortSignal
): Promise<AssistantStatusResponse> {
  const { data } = await apiClient.get<AssistantStatusResponse>("/api/v1/assistant/status", {
    signal,
  });
  return data;
}

export async function fetchAssistantQuota(signal?: AbortSignal): Promise<AssistantQuotaResponse> {
  const { data } = await apiClient.get<AssistantQuotaResponse>("/api/v1/assistant/quota", {
    signal,
  });
  return data;
}

export async function askAssistant(
  payload: AssistantAnswerRequest
): Promise<AssistantAnswerResponse> {
  const { data } = await apiClient.post<AssistantAnswerResponse>(
    "/api/v1/assistant/answer",
    payload,
    { timeout: 60_000 }
  );
  return data;
}
