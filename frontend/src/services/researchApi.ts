import { apiClient } from "./apiClient";
import type {
  CompanyCompareResponse,
  EvidenceReference,
  FindingRecord,
  ResearchExecuteRequest,
  ResearchExecuteResponse,
  ResearchPeriod,
} from "../types/research";

export interface CompanyFindingsResponse {
  company_id: number;
  company_name: string;
  period_label: string;
  items: FindingRecord[];
  total: number;
  page: number;
  page_size: number;
  has_next: boolean;
  references: EvidenceReference[];
  disclaimer: string;
}

export async function compareCompaniesApi(payload: {
  companies: string[];
  dimensions?: string[];
  period?: ResearchPeriod;
  include_sector_candidates?: boolean;
  use_llm?: boolean;
}): Promise<CompanyCompareResponse> {
  const { data } = await apiClient.post<CompanyCompareResponse>(
    "/api/v1/research/companies/compare",
    payload
  );
  return data;
}

export async function fetchCompanyFindings(
  companyId: number,
  params: {
    finding_type: "risk" | "opportunity";
    period?: ResearchPeriod;
    page?: number;
    page_size?: number;
  },
  signal?: AbortSignal
): Promise<CompanyFindingsResponse> {
  const { data } = await apiClient.get<CompanyFindingsResponse>(
    `/api/v1/research/companies/${companyId}/findings`,
    { params, signal }
  );
  return data;
}

export async function executeResearch(
  payload: ResearchExecuteRequest
): Promise<ResearchExecuteResponse> {
  const { data } = await apiClient.post<ResearchExecuteResponse>(
    "/api/v1/research/execute",
    payload,
    { timeout: 60_000 }
  );
  return data;
}
