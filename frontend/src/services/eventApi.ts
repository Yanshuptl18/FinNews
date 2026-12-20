import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "../types/common";
import type { EventDetail, EventRead } from "../types/domain";
import type { EventImpactAnalysis } from "../types/research";

export interface EventListParams {
  event_type?: string;
  company_id?: number;
  since?: string;
  until?: string;
  page?: number;
  page_size?: number;
}

export async function fetchResearchEvents(
  params: EventListParams,
  signal?: AbortSignal
): Promise<PaginatedResponse<EventRead>> {
  const cleaned = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== "")
  );
  const { data } = await apiClient.get<PaginatedResponse<EventRead>>("/api/v1/research/events", {
    params: cleaned,
    signal,
  });
  return data;
}

export async function fetchEventDetail(
  eventId: number,
  signal?: AbortSignal
): Promise<EventDetail> {
  const { data } = await apiClient.get<EventDetail>(`/api/v1/research/events/${eventId}`, {
    signal,
  });
  return data;
}

export async function analyzeEvent(
  eventId: number,
  options?: { use_llm?: boolean }
): Promise<EventImpactAnalysis> {
  const { data } = await apiClient.post<EventImpactAnalysis>(
    `/api/v1/research/events/${eventId}/analyze`,
    options ?? { use_llm: false }
  );
  return data;
}
