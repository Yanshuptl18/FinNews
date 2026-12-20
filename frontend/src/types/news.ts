export type ContentCompleteness =
  | "metadata_only"
  | "snippet_only"
  | "permitted_full_text";

export interface DocumentSummary {
  id: number;
  source_id: number;
  source_name: string;
  external_id: string | null;
  document_type: string;
  title: string;
  description: string | null;
  snippet: string | null;
  original_url: string;
  canonical_url: string;
  publisher: string;
  language: string | null;
  published_at: string | null;
  ingested_at: string;
  content_completeness: ContentCompleteness | string;
  content_hash: string;
}

export interface DocumentDetail extends DocumentSummary {
  permitted_content: string | null;
  license_metadata: Record<string, unknown>;
  metadata: Record<string, unknown>;
  updated_at: string;
  created_at: string;
}

export interface NewsQueryParams {
  source?: string;
  document_type?: string;
  publisher?: string;
  completeness?: string;
  q?: string;
  since?: string;
  until?: string;
  page?: number;
  page_size?: number;
}
