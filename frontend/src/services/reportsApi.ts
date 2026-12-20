import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "../types/common";
import type {
  ReportDetailRead,
  ReportPayload,
  ReportSummaryRead,
  ReportType,
  ResearchPeriod,
} from "../types/research";

export interface GenerateReportRequest {
  report_type: ReportType;
  company?: string;
  company_id?: number;
  companies?: string[];
  event_id?: number;
  sector?: string;
  series_ids?: string[];
  research_question?: string;
  period?: ResearchPeriod;
  use_llm?: boolean;
  persist?: boolean;
}

export interface GenerateReportResponse {
  id: number | null;
  report_uid: string;
  persisted: boolean;
  size_bytes: number | null;
  report: ReportPayload;
}

export async function fetchReports(
  params: { report_type?: string; company_id?: number; page?: number; page_size?: number },
  signal?: AbortSignal
): Promise<PaginatedResponse<ReportSummaryRead>> {
  const cleaned = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== "")
  );
  const { data } = await apiClient.get<PaginatedResponse<ReportSummaryRead>>(
    "/api/v1/research/reports",
    { params: cleaned, signal }
  );
  return data;
}

export async function fetchReportDetail(
  reportId: string,
  signal?: AbortSignal
): Promise<ReportDetailRead> {
  const { data } = await apiClient.get<ReportDetailRead>(
    `/api/v1/research/reports/${encodeURIComponent(reportId)}`,
    { signal }
  );
  return data;
}

export async function generateReport(
  payload: GenerateReportRequest
): Promise<GenerateReportResponse> {
  const { data } = await apiClient.post<GenerateReportResponse>(
    "/api/v1/research/reports/generate",
    payload,
    { timeout: 60_000 }
  );
  return data;
}
