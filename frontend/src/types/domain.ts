export interface CompanyIdentifierRead {
  id: number;
  identifier_type: string;
  identifier_value: string;
  source: string;
  confidence: number;
}

export interface CompanyRead {
  id: number;
  canonical_name: string;
  legal_name: string | null;
  primary_ticker: string | null;
  exchange: string | null;
  country_code: string | null;
  industry: string | null;
  sector: string | null;
  cik: string | null;
  isin: string | null;
  website: string | null;
  description: string | null;
  updated_at: string;
}

export interface CompanyDetail extends CompanyRead {
  identifiers: CompanyIdentifierRead[];
}

export interface CompanyNewsItem {
  document_id: number;
  title: string;
  publisher: string;
  original_url: string;
  published_at: string | null;
  content_completeness: string;
  relevance_score: number;
  confidence: number;
  is_primary_company: boolean;
  summary_text: string | null;
  summary_type: string | null;
}

export interface SentimentBucket {
  date: string;
  positive: number;
  negative: number;
  neutral: number;
}

export interface SentimentDistribution {
  total: number;
  positive: number;
  negative: number;
  neutral: number;
  average_positive_score: number;
  average_negative_score: number;
  average_neutral_score: number;
  analysis_method: string;
  model_version: string;
  disclaimer: string;
  timeline: SentimentBucket[];
}

export interface EventDocumentRead {
  document_id: number;
  title: string;
  publisher: string;
  original_url: string;
  published_at: string | null;
  content_completeness: string;
  relationship_type: string;
  relevance_score: number;
}

export interface EventRead {
  id: number;
  event_type: string;
  title: string;
  description: string | null;
  primary_company_id: number | null;
  event_date: string | null;
  first_reported_at: string;
  last_updated_at: string;
  confidence: number;
  importance_score: number;
  status: string;
  document_count: number;
}

export interface EventDetail extends EventRead {
  metadata: Record<string, unknown>;
  documents: EventDocumentRead[];
}

export interface EconomicObservationRead {
  id: number;
  observation_date: string;
  value: string | number | null;
  unit: string | null;
  retrieved_at: string;
  metadata: Record<string, unknown>;
}

export interface EconomicSeriesRead {
  id: number;
  source_id: number;
  source_name: string;
  series_code: string;
  name: string;
  description: string | null;
  country_code: string;
  unit: string | null;
  frequency: string | null;
  metadata: Record<string, unknown>;
  updated_at: string;
}

export interface EconomicSeriesDetail extends EconomicSeriesRead {
  observations: EconomicObservationRead[];
  observations_total: number;
  observations_page: number;
  observations_page_size: number;
}
