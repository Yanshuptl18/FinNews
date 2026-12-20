import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "../types/common";
import type {
  CompanyDetail,
  CompanyNewsItem,
  CompanyRead,
  EventRead,
  SentimentDistribution,
} from "../types/domain";
import type { CompanyIntelligenceProfile, ResearchPeriod } from "../types/research";

export interface CompanyListParams {
  q?: string;
  sector?: string;
  country_code?: string;
  exchange?: string;
  sort?: string;
  page?: number;
  page_size?: number;
}

export async function fetchCompanies(
  params: CompanyListParams,
  signal?: AbortSignal
): Promise<PaginatedResponse<CompanyRead>> {
  const cleaned = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== "")
  );
  const { data } = await apiClient.get<PaginatedResponse<CompanyRead>>("/api/v1/companies", {
    params: cleaned,
    signal,
  });
  return data;
}

export async function fetchCompanyDetail(
  companyId: number,
  signal?: AbortSignal
): Promise<CompanyDetail> {
  const { data } = await apiClient.get<CompanyDetail>(`/api/v1/companies/${companyId}`, {
    signal,
  });
  return data;
}

export async function fetchCompanyProfile(
  companyId: number,
  period: ResearchPeriod,
  signal?: AbortSignal
): Promise<CompanyIntelligenceProfile> {
  const { data } = await apiClient.get<CompanyIntelligenceProfile>(
    `/api/v1/research/companies/${companyId}/profile`,
    { params: { period }, signal }
  );
  return data;
}

export async function fetchCompanyNews(
  companyId: number,
  page = 1,
  pageSize = 10,
  signal?: AbortSignal
): Promise<PaginatedResponse<CompanyNewsItem>> {
  const { data } = await apiClient.get<PaginatedResponse<CompanyNewsItem>>(
    `/api/v1/companies/${companyId}/news`,
    { params: { page, page_size: pageSize }, signal }
  );
  return data;
}

export async function fetchCompanyEvents(
  companyId: number,
  page = 1,
  pageSize = 10,
  signal?: AbortSignal
): Promise<PaginatedResponse<EventRead>> {
  const { data } = await apiClient.get<PaginatedResponse<EventRead>>(
    `/api/v1/companies/${companyId}/events`,
    { params: { page, page_size: pageSize }, signal }
  );
  return data;
}

export async function fetchCompanySentiment(
  companyId: number,
  signal?: AbortSignal
): Promise<SentimentDistribution> {
  const { data } = await apiClient.get<SentimentDistribution>(
    `/api/v1/companies/${companyId}/sentiment`,
    { signal }
  );
  return data;
}

export async function fetchSentimentOverview(signal?: AbortSignal): Promise<SentimentDistribution> {
  const { data } = await apiClient.get<SentimentDistribution>("/api/v1/sentiment/overview", {
    signal,
  });
  return data;
}
