import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "../types/common";
import type { DocumentDetail, DocumentSummary, NewsQueryParams } from "../types/news";

export async function fetchNews(
  params: NewsQueryParams,
  signal?: AbortSignal
): Promise<PaginatedResponse<DocumentSummary>> {
  const cleaned = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== "")
  );
  const { data } = await apiClient.get<PaginatedResponse<DocumentSummary>>("/api/v1/news", {
    params: cleaned,
    signal,
  });
  return data;
}

export async function fetchNewsDetail(
  documentId: number,
  signal?: AbortSignal
): Promise<DocumentDetail> {
  const { data } = await apiClient.get<DocumentDetail>(`/api/v1/news/${documentId}`, {
    signal,
  });
  return data;
}
