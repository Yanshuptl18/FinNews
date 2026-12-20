import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "../types/common";
import type { EconomicSeriesDetail, EconomicSeriesRead } from "../types/domain";
import type { MacroAnalysisResult, ResearchPeriod } from "../types/research";

export async function fetchEconomicSeries(
  params: { source?: string; country_code?: string; q?: string; page?: number; page_size?: number },
  signal?: AbortSignal
): Promise<PaginatedResponse<EconomicSeriesRead>> {
  const cleaned = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== "")
  );
  const { data } = await apiClient.get<PaginatedResponse<EconomicSeriesRead>>(
    "/api/v1/economics/series",
    { params: cleaned, signal }
  );
  return data;
}

export async function fetchEconomicSeriesDetail(
  seriesId: number,
  page = 1,
  pageSize = 60,
  signal?: AbortSignal
): Promise<EconomicSeriesDetail> {
  const { data } = await apiClient.get<EconomicSeriesDetail>(
    `/api/v1/economics/series/${seriesId}`,
    { params: { page, page_size: pageSize }, signal }
  );
  return data;
}

export async function analyzeMacro(payload: {
  series_ids?: string[];
  period?: ResearchPeriod;
  since?: string;
  until?: string;
  research_question?: string;
  sector_context?: string;
  use_llm?: boolean;
}): Promise<MacroAnalysisResult> {
  const { data } = await apiClient.post<MacroAnalysisResult>(
    "/api/v1/research/macro/analyze",
    payload
  );
  return data;
}
