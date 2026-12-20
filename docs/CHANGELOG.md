# Changelog

All notable changes to FinNews are documented in this file.

## [1.0.0-rc1] - 2026-12-20 — Phase 10 Production Deployment Preparation

### Added
- Added secret-free `render.yaml` Blueprint targeting Render Free Web Service (`plan: free`, Python `3.11.9`, `/api/v1/health/live`, `sync: false` for private env vars).
- Re-verified current free-tier terms (2026-12-20) for Vercel Hobby, Render Free, Neon Postgres Free Tier, and Google Gemini Developer API free tier.
- Added `docs/PHASE_10_DEPLOYMENT_REPORT.md` documenting provider verification, deployment topology, operator runbook, environment variables, honest verification status, and exact external blockers awaiting user account credentials.

## [0.9.0] - 2026-12-20 — Phase 9 Security Hardening, RAG Evaluation & Bundle Optimization

### Security
- Added `backend/app/core/url_safety.py` blocking localhost, loopback, private, link-local (`169.254.169.254`), reserved, multicast, and non-80/443 targets plus DNS-resolved private IPs.
- Hardened `RssProvider` against SSRF and unsafe redirects (`follow_redirects=False`, per-hop validation, max 3 redirects).
- Added `SecurityHeadersAndSizeMiddleware` (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, 1 MiB request body limit returning HTTP `413`).
- Moved GitHub Actions `workflow_dispatch` inputs in `.github/workflows/ingest.yml` from inline bash interpolation into `env:` variables.
- Bounded `useWatchlist.ts` storage (`100` items max, `64 KB` raw cap).

### Performance & Quality
- Added route-level `React.lazy` + `<Suspense>` code splitting in `frontend/src/App.tsx` and manual Vite vendor chunks (`vendor-react`, `vendor-query`, `vendor-charts`). Entry chunk dropped from `821.30 kB` (`230.14 kB` gzip) to `41.88 kB` (`11.59 kB` gzip) with zero Vite chunk-size warnings.
- Added `tests/unit/test_security_and_ssrf.py` and `tests/integration/test_phase9_rag_eval_and_resilience.py` (reproducible RAG/citation eval harness, Gemini failure matrix, SQLi safety tests).
- Completed dependency audit (`npm audit --omit=dev` flagged `react-router-dom` v6 → v7 major upgrade as follow-up; see `docs/PHASE_9_REPORT.md`).

## [0.8.0] - 2026-12-20 — Phase 8 Complete Frontend Product Development

### Added
- Complete responsive FinNews web application using existing dependencies (React 18, Vite 6, TypeScript, Tailwind CSS v3, React Router v6, Axios, TanStack Query v5, Recharts, Lucide React) with zero new paid or external libraries.
- Dark and light theme system persisted in `localStorage` (`finnews_theme_v1`) plus semantic CSS custom properties, collapsible desktop sidebar, mobile drawer, skip-to-content accessibility link, and print stylesheet for report viewing.
- Typed API service layer (`frontend/src/services/*`) and Pydantic-aligned TypeScript models (`frontend/src/types/*`) with zero `any`, Axios error parsing (`parseApiError`), and AbortSignal cancellation.
- 16 functional routes: Overview (`/`), Financial News (`/news`, `/news/:id`), Companies (`/companies`, `/companies/:companyId`), Competitor Analysis (`/competitors`), Events (`/events`, `/events/:eventId`), Risk Intelligence (`/risks`), Opportunities (`/opportunities`), Macroeconomic Intelligence (`/macro`), AI Research Assistant (`/assistant`), Unified Research (`/research`), Research Reports (`/reports`, `/reports/:reportId`), Watchlist (`/watchlist`, versioned `finnews_watchlist_v1` `localStorage` with corruption guard), and 404.
- Keyboard-accessible `Ctrl+K` Global Search modal querying `/companies`, `/news`, `/research/events`, and `/research/reports`.
- Reusable Recharts visualizations (`SentimentBarChart`, `MacroTrendChart` with `connectNulls={false}` so missing observations render visibly as gaps), safe `http(s)` external citation checker (`safeExternalUrl`), and `frontend/vercel.json` SPA rewrite for nested routes.
- Removed superseded Phase 1 files (`PlannedModulePage.tsx`, `api/health.ts`, `api/client.ts`, `types/api.ts`).
- Expanded Vitest suite covering core user journeys, disclaimers, missing-data integrity, corrupted localStorage recovery, and URL sanitization; added jsdom `ResizeObserver` polyfill in `frontend/src/test/setup.ts`.

## [0.7.0] - 2026-12-20 — Phase 7 Advanced Financial Research Engine

### Added
- Shared research utilities (`backend/app/research/common.py`): named/custom UTC period resolution, ambiguity-aware company resolution (`CompanyEntityIndex` reuse), financial metric extraction preserving currency/unit/period/actual-vs-guidance, DB-backed citation verification, sentiment trend summarization, and disclaimers.
- Seven modular research engines under `backend/app/research/`: `company_intelligence`, `competitor_intelligence` (13 dimensions, strict compatibility checks), `event_analysis` (qualitative impact, 8-question breakdown, market-price disclaimer), `risk_opportunity` (event-cluster deduplication, confidence categories), `macro_intelligence` (World Bank/FRED null preservation & unit consistency), `reports` (7 structured JSON report types), and `orchestrator` (unified bounded workflow reusing Phase 5 RAG + Phase 6 Gemini/quota/cache).
- Reversible Alembic migration `0004_create_research_reports` adding `research_reports` with check constraints, indexes, size cap (`256 KB`), and retention limit (`500` rows) to respect Neon Free's 1 GB storage limit.
- 13 public FastAPI routes under `/api/v1/research/*`, protected by `RESEARCH_RATE_LIMIT_PER_MINUTE`, Pydantic v2 schemas, and zero paid/local LLM fallback.
- Bug fix in Phase 5 contradiction detector (`backend/app/rag/evidence/contradictions.py`): widened metric lookback window from 25 to 40 chars and preserved specific period labels (e.g., `Q32026`) when local window captured only the bare year (`2026`).
- Unit, integration, and Alembic `0004` SQLite upgrade/downgrade tests (`tests/unit/test_research_modules.py`, `tests/integration/test_research_engine_and_api.py`).

## [0.6.0] - 2026-12-20 — Phase 6 Cloud LLM Integration & Grounded Research Answers

### Added
- Verified Google Gemini Developer API free-tier model selection (2026-12-20): default `gemini-3.5-flash-lite` (avoiding `gemini-2.5-flash`, which began auto-rerouting on Dec 1, 2026); `x-goog-api-key` header auth; OpenAPI `responseSchema` structured output; free `:countTokens` support; no paid context caching.
- Cloud-only LLM layer (`backend/app/llm/`): typed error taxonomy (`paid_billing_required`, `free_tier_unavailable`, `daily_quota_exhausted`, `token_quota_exhausted`, `rate_limit_exhausted`, `model_unavailable`, `timeout`, `invalid_output`), independent from Phase 4 embedding provider.
- `QuotaManager`: thread-safe RPM/RPD/cooldown/measured-token guard that permanently disables generation on `paid_billing_required` with zero paid fallback.
- Bounded in-process LRU `LLMResponseCache` keyed on normalized query, evidence IDs + hashes, model, prompt version, config, and style, with DB citation revalidation on hit.
- Injection-hardened evidence context assembler (`<untrusted_evidence>` delimiter escaping, token budget truncation reporting, contradiction prioritization).
- Grounded structured answer generator (7 styles, versioned `finnews-rag-v1` prompt, Pydantic validation, bounded schema retry).
- Strict claim-level citation & numeric grounding verifier (`claim_verifier.py`) rejecting fabricated evidence IDs and flagging ungrounded numbers.
- `AssistantService` with Phase 5 sufficiency gating (`insufficient`/`unavailable` never invoke LLM) and public APIs (`/api/v1/assistant/answer`, `/status`, `/quota`).

## [0.5.0] - 2026-12-20 — Phase 5 Advanced RAG, Evidence Selection & Citation Verification

### Added
- Deterministic query understanding (`backend/app/rag/query_understanding/`): 15 financial intents (+ `unknown`), temporal parser (explicit dates, ranges, relative windows, `Q1–Q4 YYYY` / `FY YYYY`), Phase 3 `CompanyEntityIndex` reuse, and bounded query decomposition.
- Explainable deterministic multi-signal reranker (`backend/app/rag/reranking/`) with configurable weights, missing-signal omission (never invented), recency decay, and syndication penalty.
- Source diversity & corroboration assessor (`single_source`, `multiple_reports_same_publisher`, `multiple_publishers_possible_syndication`, `multiple_apparently_independent_sources`).
- Deterministic contradiction detector distinguishing `potential_contradiction`, `different_reporting_period`, `possible_unit_or_currency_difference`, and `insufficient_information_to_compare`.
- Diverse, coverage-aware evidence selector explicitly preserving contradictory claims.
- Strict DB-verified citation validator (`document_id`, `chunk_id`, relationship, URL, publisher, completeness) — never fabricates or replaces citations.
- Evidence sufficiency assessment (`sufficient`, `partially_sufficient`, `insufficient`, `unavailable`) with missing-info and limitation reporting.
- Full 10-stage `run_rag_pipeline` orchestrator (works without `GEMINI_API_KEY` via sparse-only fallback), stage-latency observability (no sensitive query logging), evaluation helpers (`nDCG@K`, before/after rerank ablation, company coverage), and 6 public API endpoints under `/api/v1/rag`.
- Intentionally transient (zero new DB tables) to protect Neon Free's 1 GB cap and avoid storing user queries.

## [0.4.0] - 2026-12-20 — Phase 4 Knowledge Base, Embeddings & Hybrid Retrieval

### Added
- SQLAlchemy 2.0 models and reversible Alembic migration `0003_create_knowledge_base_schema` (`document_chunks` with `VECTOR(768)` + HNSW `vector_cosine_ops` on PostgreSQL, `embedding_cache`, `bm25_terms`, `bm25_postings`).
- Provenance-preserving, copyright-aware sentence chunking engine (`chunk-v1`, ~400 target tokens, ~50 overlap, offsets, hashes, strict `metadata_only` / `snippet_only` / `permitted_full_text` gating).
- Cloud embedding provider abstraction (`BaseEmbeddingProvider`) and verified `GeminiEmbeddingProvider` (`gemini-embedding-001`, `outputDimensionality=768` via MRL, `x-goog-api-key` header, L2 normalization, dimension/finiteness validation, bounded exponential backoff, quota handling).
- Genuine SQL-backed Okapi BM25 sparse retrieval using `bm25_terms` + `bm25_postings` inverted-index tables (NOT `ts_rank`; works on Neon Free Tier where `pg_search` is unavailable).
- Dense `pgvector` cosine retrieval (with transparent SQLite test fallback) and Hybrid Reciprocal Rank Fusion (`RRF(d) = sum 1 / (k + rank_i(d))`) with degraded dense-only / sparse-only fallbacks.
- Deterministic query understanding reusing Phase 3 `CompanyEntityIndex` and event rules (no LLM rewriting).
- Idempotent `KnowledgeBasePipeline` with cache-first batching, partial-batch failure recovery, overlap guard, standalone CLI (`python -m app.jobs.build_knowledge_base`), and public REST endpoints (`/knowledge/status`, `/knowledge/index`, `/knowledge/documents/{id}/chunks`, `/retrieval/dense`, `/retrieval/sparse`, `/retrieval/hybrid`).
- Synthetic retrieval evaluation helpers (`Recall@K`, `Precision@K`, `MRR`, latency) and comprehensive unit, integration, and Alembic upgrade/downgrade tests.

## [0.3.0] - 2026-12-20 — Phase 3 Financial Intelligence Processing Engine

### Added
- SQLAlchemy 2.0 models and Alembic migration `0002_create_intelligence_schema` (`companies`, `company_identifiers`, `document_entities`, `events`, `event_documents`, `sentiment_results`, `document_processing_states`).
- Extensible `CompanyDatasetLoader` protocol and cached SEC EDGAR `company_tickers.json` loader with idempotent upsert.
- Ambiguity-aware company entity extraction and resolution (CIK, explicit/exchange-qualified tickers, legal-suffix names, normalized aliases, common-word collision guards, `resolved` / `ambiguous` / `unresolved` statuses).
- Lightweight deterministic financial sentiment analyzer (`finnews-lexicon-v1`, `<1 MB` RAM, negation/intensifier/hedge handling) plus opt-in `ProsusAI/finbert` (Apache-2.0) adapter without bundling PyTorch.
- 21-category contextual financial event detector with exclusion patterns and confidence/importance scoring.
- Time-windowed deterministic event clusterer using keyword Jaccard + Phase 2 shingle fingerprints (`primary_report`, `corroborating_report`, `syndicated_duplicate`).
- Evidence-preserving extractive summarizer respecting `content_completeness` (`headline_only`, `snippet_extractive`, `full_text_extractive`).
- Idempotent `IntelligencePipeline`, overlap lock, standalone CLI (`python -m app.jobs.process_intelligence`), and public API endpoints for `/companies`, `/events`, `/sentiment/overview`, and `/intelligence/{status,process}`.
- Deterministic unit tests and isolated SQLite integration tests for all Phase 3 modules.

## [0.2.0] - 2026-12-20 — Phase 2 Global Financial Data Ingestion Engine

### Added
- SQLAlchemy 2.0 ORM models (`data_sources`, `ingestion_runs`, `documents`, `economic_series`, `economic_observations`) and reversible Alembic migration `0001_create_ingestion_schema`.
- Common ingestion core (`backend/app/ingestion/`): typed errors, normalized schemas, reusable HTTPX client with monotonic per-provider rate limiting and exponential backoff, UTC/URL/text/language normalization, SHA-256 hashing, and three-level deduplication architecture.
- Five independent provider connectors: GDELT DOC API v2, RSS/Atom (`feedparser`), compliant SEC EDGAR (`<= 5 req/s` cap, descriptive `User-Agent`, 10-K/10-Q/8-K), World Bank Open Data v2 (pagination, preserves `None`), and optional FRED (requires `FRED_API_KEY`, handles `"."` as `None`).
- Idempotent `IngestionService` with fault isolation, run audit logging, and `dry_run` mode.
- Standalone CLI runner (`python -m app.jobs.ingest`).
- Public API routes: `/api/v1/sources`, `/api/v1/sources/health`, `/api/v1/ingestion/runs`, `/api/v1/ingestion/runs/{run_id}`, `POST /api/v1/ingestion/trigger` (rate-limited + overlap-locked), `/api/v1/news`, `/api/v1/news/{document_id}`, `/api/v1/economics/series`, `/api/v1/economics/series/{series_id}`.
- GitHub Actions workflow `.github/workflows/ingest.yml` (`workflow_dispatch` active, cron safely commented out until secrets are configured).
- Deterministic unit and isolated SQLite integration tests for parsers, normalization, deduplication, persistence, idempotency, fault isolation, APIs, and CLI validation.

## [0.1.0] - 2026-12-20 — Phase 1 Foundation

### Added
- Created independent FinNews project structure (`backend/`, `frontend/`, `docs/`, `infra/`, `tests/`, `.github/workflows/`).
- Verified zero-cost cloud deployment options (Neon Postgres + `pgvector`, Render Free Web Service, Vercel Hobby, GitHub Actions public cron, Google Gemini API free tier, Groq free tier).
- Added engineering documentation: `ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `API_DOCUMENTATION.md`, `DEVELOPMENT_PLAN.md`, `TESTING_STRATEGY.md`, `DEPLOYMENT_GUIDE.md`, and `CHANGELOG.md`.
- Implemented FastAPI backend foundation with typed settings, structured logging, global exception handling, CORS configuration, and in-memory IP rate limiting.
- Implemented health endpoints (`/`, `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/health`).
- Configured SQLAlchemy 2.0 engine/session factory and Alembic migration environment (no business tables yet).
- Implemented React + Vite + TypeScript + Tailwind CSS responsive application shell with full navigation and clearly marked planned module views (no login screen, no fake data).
- Added local Docker Compose configuration for PostgreSQL 16 + `pgvector` and backend Dockerfile.
- Added GitHub Actions CI workflow, Pytest unit/integration tests, and Vitest smoke test.
