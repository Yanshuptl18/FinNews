# FinNews API Documentation

FinNews exposes **70 public REST endpoints** under `/api/v1` (plus `GET /`). No login, JWT, or browser API key is required. Rate limiting returns `HTTP 429` with a `Retry-After` header.

Interactive schemas are served directly at:
- Swagger UI: https://finnews-h33t.onrender.com/docs
- ReDoc: https://finnews-h33t.onrender.com/redoc
- OpenAPI JSON: https://finnews-h33t.onrender.com/openapi.json

## Health & Metadata
| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Root API metadata |
| `GET` | `/api/v1/health` | Overall health and DB check |
| `GET` | `/api/v1/health/live` | Liveness probe (no DB dependency) |
| `GET` | `/api/v1/health/ready` | Database readiness probe |

## Sources, Ingestion & Lifecycle
| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/sources` | Registered data sources |
| `GET` | `/api/v1/sources/catalog` | Full source catalog (enabled/optional/disabled) |
| `GET` | `/api/v1/sources/health` | Provider health & configuration status |
| `GET` | `/api/v1/sources/pipeline-status` | Ingestion/processing/indexing backlog |
| `GET` | `/api/v1/sources/storage-status` | Database usage & retention thresholds |
| `GET` | `/api/v1/sources/refresh/status` | Global `5/hr` manual refresh quota status |
| `POST` | `/api/v1/sources/refresh` | Trigger bounded public refresh (`202`/`409`/`429`) |
| `GET` | `/api/v1/ingestion/runs` | List ingestion audit runs |
| `GET` | `/api/v1/ingestion/runs/{run_id}` | Ingestion run detail |
| `POST` | `/api/v1/ingestion/trigger` | Rate-limited ingestion trigger |

## News, Companies, Events & Macroeconomics
| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/news` | Filterable financial news & filings |
| `GET` | `/api/v1/news/{document_id}` | Document detail with provenance |
| `GET` | `/api/v1/economics/series` | Macroeconomic indicator series |
| `GET` | `/api/v1/economics/series/{series_id}` | Time-series observations (`null` preserved) |
| `GET` | `/api/v1/companies` | Canonical company directory |
| `GET` | `/api/v1/companies/{company_id}` | Company detail & identifiers |
| `GET` | `/api/v1/companies/{company_id}/news` | Company-linked documents |
| `GET` | `/api/v1/companies/{company_id}/events` | Company-linked events |
| `GET` | `/api/v1/companies/{company_id}/sentiment` | Company sentiment summary |
| `GET` | `/api/v1/events` | Clustered financial events |
| `GET` | `/api/v1/events/{event_id}` | Event detail & linked reports |
| `GET` | `/api/v1/sentiment/overview` | Aggregate corpus sentiment |
| `GET` | `/api/v1/intelligence/status` | Processing pipeline status |
| `POST` | `/api/v1/intelligence/process` | Trigger bounded intelligence processing |
| `POST` | `/api/v1/intelligence/companies/seed` | Idempotently seed SEC company CIKs |

## Knowledge Base, Retrieval & Advanced RAG
| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/knowledge/status` | Chunking, embedding & BM25 counts |
| `GET` | `/api/v1/knowledge/documents/{document_id}/chunks` | Document chunks & offsets |
| `POST` | `/api/v1/knowledge/index` | Trigger chunking, BM25 & embedding indexing |
| `POST` | `/api/v1/retrieval/dense` | pgvector cosine similarity search |
| `POST` | `/api/v1/retrieval/sparse` | SQL Okapi BM25 search |
| `POST` | `/api/v1/retrieval/hybrid` | Hybrid RRF search with fallback metadata |
| `GET` | `/api/v1/rag/status` | RAG pipeline observability metrics |
| `POST` | `/api/v1/rag/query/prepare` | Intent, entity, temporal & subquery parsing |
| `POST` | `/api/v1/rag/retrieve` | Full multi-stage retrieval, rerank & sufficiency |
| `POST` | `/api/v1/rag/evidence/select` | Diversity- & dissent-aware evidence selection |
| `POST` | `/api/v1/rag/citations/validate` | Verify citations against PostgreSQL |
| `POST` | `/api/v1/rag/contradictions/detect` | Detect numeric/directional claim conflicts |

## Grounded AI Assistant
| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/assistant/status` | LLM provider, model, paid-fallback & cache status |
| `GET` | `/api/v1/assistant/quota` | Free-tier request/quota tracker |
| `POST` | `/api/v1/assistant/answer` | Grounded Gemini answer with citations & abstention |

## Financial Research Engine
| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/research/companies/{company_id}/profile` | Company intelligence profile |
| `GET` | `/api/v1/research/companies/{company_id}/findings` | Company findings |
| `POST` | `/api/v1/research/companies/{company_id}/risks` | Risk analysis |
| `POST` | `/api/v1/research/companies/{company_id}/opportunities` | Opportunity analysis |
| `POST` | `/api/v1/research/companies/compare` | Multi-company comparison (`2–4` companies) |
| `GET` | `/api/v1/research/events` | Researchable events |
| `GET` | `/api/v1/research/events/{event_id}` | Event research summary |
| `POST` | `/api/v1/research/events/{event_id}/analyze` | Event impact analysis |
| `POST` | `/api/v1/research/macro/analyze` | Macroeconomic research analysis |
| `POST` | `/api/v1/research/execute` | Unified research query orchestrator |
| `GET` | `/api/v1/research/reports` | List persisted JSON research reports |
| `GET` | `/api/v1/research/reports/{report_id}` | Fetch saved report payload |
| `POST` | `/api/v1/research/reports/generate` | Generate and persist a structured report |

## Evaluation & Benchmarks
| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/rag-eval/overview` | Latest RAG evaluation summary |
| `GET` | `/api/v1/rag-eval/runs` | List RAG evaluation runs |
| `GET` | `/api/v1/rag-eval/runs/{run_id}` | Detailed run metrics & sweep |
| `GET` | `/api/v1/rag-eval/runs/{run_id}/queries` | Per-query retrieval & answer rows |
| `GET` | `/api/v1/rag-eval/runs/{run_id}/export` | Export RAG results (JSON/CSV) |
| `POST` | `/api/v1/rag-eval/runs/trigger` | Coordinator trigger for cloud RAG worker |
| `GET` | `/api/v1/benchmark/overview` | Latest sentiment benchmark summary |
| `GET` | `/api/v1/benchmark/runs` | List sentiment benchmark runs |
| `GET` | `/api/v1/benchmark/runs/{run_id}` | Sentiment run metrics |
| `GET` | `/api/v1/benchmark/runs/{run_id}/predictions` | Per-sample model predictions |
| `GET` | `/api/v1/benchmark/runs/{run_id}/errors` | Error analysis breakdown |
| `GET` | `/api/v1/benchmark/runs/{run_id}/export` | Export benchmark results (JSON/CSV) |
| `POST` | `/api/v1/benchmark/runs/trigger` | Coordinator trigger for cloud sentiment worker |
