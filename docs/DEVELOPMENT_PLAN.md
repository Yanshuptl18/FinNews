# FinNews Development Plan

> **Budget:** ₹0 | **Auth:** None (public) | **LLM:** Cloud APIs only (no Ollama)

## Phase Overview

| Phase | Name | Status |
| --- | --- | --- |
| 1 | Foundation | **Complete (live DB pending)** |
| 2 | Financial Data Ingestion | **Implemented (live DB migration pending)** |
| 3 | Financial Intelligence Processing | **Implemented (live DB migration pending)** |
| 4 | Knowledge Base | **Implemented (live DB & Gemini key pending)** |
| 5 | Advanced RAG | **Implemented (live DB & Gemini key pending)** |
| 6 | Cloud LLM Integration | **Implemented (mock-tested; live key pending)** |
| 7 | Financial Research Engine | **Implemented (mock/SQLite-tested; live DB & key pending)** |
| 8 | Frontend Product Development | **Implemented (mock-tested; live E2E pending)** |
| 9 | Testing and Optimization | **Implemented (CONDITIONALLY READY — live DB/LLM pending)** |
| 10 | Deployment | **Blocked (awaiting user cloud accounts/secrets; IaC ready)** |

## Phase 1 — Foundation (Current)
- [x] Workspace inspection and free-tier verification
- [x] Independent Git repository initialization
- [x] Directory structure (`backend/`, `frontend/`, `docs/`, `infra/`, `tests/`, `.github/workflows/`)
- [x] `.gitignore`, `.env.example`, `README.md`
- [x] Engineering docs (`ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `API_DOCUMENTATION.md`, `DEVELOPMENT_PLAN.md`, `TESTING_STRATEGY.md`, `DEPLOYMENT_GUIDE.md`, `CHANGELOG.md`)
- [x] FastAPI backend with config, logging, rate limiter, health endpoints
- [x] SQLAlchemy 2.0 + Alembic initialization
- [x] React + Vite + TypeScript + Tailwind shell with full navigation and honest placeholder states
- [x] GitHub Actions CI workflow
- [x] Automated checks executed and verified
- [x] Initial Git commit (simple English message)

*Note: Local PostgreSQL rejected password auth for the default `finnews` user (no `.env` or `finnews` database/role exists yet, and Docker Desktop daemon is not running). Live database connectivity and first Alembic migration remain to be verified using Neon Free or local PostgreSQL.*

## Phase 2 — Financial Data Ingestion
- [x] SQLAlchemy 2.0 models and Alembic migration (`0001_create_ingestion_schema`) for `data_sources`, `ingestion_runs`, `documents`, `economic_series`, `economic_observations`.
- [x] Connectors respecting rate limits and terms of use:
  1. GDELT DOC API v2 (global news discovery)
  2. Official RSS/Atom feeds (`feedparser`)
  3. SEC EDGAR (10-K/10-Q/8-K metadata with compliant `User-Agent` and `<=5 req/s` cap)
  4. World Bank Open Data v2 (pagination, preserves `None`)
  5. FRED (optional free `FRED_API_KEY`, handles `"."` as `None`)
- [x] Normalization (URL, publisher, language, UTC timestamps, SHA-256 hash), 3-level deduplication architecture, and access-level tagging (`metadata_only`, `snippet_only`, `permitted_full_text`).
- [x] Idempotent `IngestionService`, standalone CLI runner (`python -m app.jobs.ingest`), and `.github/workflows/ingest.yml` (`workflow_dispatch` active; cron commented out until secrets are configured).
- [x] Public source health, ingestion run monitoring, manual trigger (rate-limited + overlap-locked), news, and economics endpoints.
- [x] Deterministic unit tests and isolated SQLite integration tests.
- [ ] Apply Alembic migration and run first persisted ingestion against live PostgreSQL (Neon Free or local DB).

## Phase 3 — Financial Intelligence Processing
- [x] SQLAlchemy 2.0 models and Alembic migration (`0002_create_intelligence_schema`): `companies`, `company_identifiers`, `document_entities`, `events`, `event_documents`, `sentiment_results`, `document_processing_states`.
- [x] SEC EDGAR public `company_tickers.json` cached loader and extensible `CompanyDatasetLoader` interface.
- [x] Deterministic entity extraction and ambiguity-aware resolution (CIK, ticker, legal name, alias, collision guards).
- [x] Financial sentiment analyzer (`finnews-lexicon-v1` lightweight default + opt-in `ProsusAI/finbert` Apache-2.0 adapter) with disclaimers.
- [x] 21-category contextual financial event detector and time-windowed event clustering (`primary_report`, `corroborating_report`, `syndicated_duplicate`).
- [x] Evidence-preserving extractive summarization (`headline_only`, `snippet_extractive`, `full_text_extractive`).
- [x] Idempotent processing pipeline, standalone CLI (`process_intelligence`), bounded/rate-limited public APIs, and deterministic tests.
- [ ] Apply Alembic migrations `0001` & `0002` and run live SEC ticker + document processing against PostgreSQL (Neon Free or local DB).

## Phase 4 — Knowledge Base
- [x] SQLAlchemy 2.0 models and reversible Alembic migration `0003_create_knowledge_base_schema` (`document_chunks` with `VECTOR(768)` + HNSW on PostgreSQL, `embedding_cache`, `bm25_terms`, `bm25_postings`).
- [x] Provenance-preserving, copyright-aware sentence chunking (`chunk-v1`, ~400 target tokens, ~50 overlap, offsets, hashes, strict `metadata_only` / `snippet_only` / `permitted_full_text`).
- [x] Verified cloud embedding provider `gemini-embedding-001` (`outputDimensionality=768`, `x-goog-api-key` header, L2 normalization, validation, retries, cache-first batching).
- [x] Genuine SQL-backed Okapi BM25 sparse retrieval (NOT `ts_rank`), `pgvector` cosine dense retrieval, and Hybrid RRF with degraded-mode fallbacks.
- [x] Deterministic query preparation (reusing Phase 3 `CompanyEntityIndex`), CLI (`build_knowledge_base`), 6 public APIs, synthetic eval metrics (`Recall@K`, `Precision@K`, `MRR`), and Alembic round-trip tests.
- [ ] Apply migrations `0001`–`0003` against live Neon Postgres and verify live `gemini-embedding-001` API key end to end.

## Phase 5 — Advanced RAG
- [x] Deterministic query understanding (`15` intents + `unknown`, temporal parsing, Phase 3 `CompanyEntityIndex` reuse, bounded decomposition).
- [x] Multi-stage retrieval pipeline combining Phase 4 hybrid RRF with graceful sparse-only fallback (works without `GEMINI_API_KEY`).
- [x] Explainable deterministic reranker (configurable weights, missing signals never invented, recency decay, syndication penalty).
- [x] Source diversity & corroboration labels, pairwise contradiction detector (6 labels), and evidence selector preserving dissenting evidence.
- [x] Strict DB-verified citation validator and evidence sufficiency assessment (`sufficient`, `partially_sufficient`, `insufficient`, `unavailable`).
- [x] Stage-latency observability (no sensitive query logging), `nDCG@K` / rerank ablation evaluation helpers, and 6 public `/api/v1/rag/*` APIs.
- [x] No LLM answer generation (reserved for Phase 6) and no unnecessary query-log tables.

## Phase 6 — Cloud LLM Integration
- [x] Verified Gemini Developer API free-tier model (`gemini-3.5-flash-lite`, verified 2026-12-20; `gemini-2.5-flash` auto-rerouted Dec 1, 2026; provider Context Caching is Paid-Tier only and not used).
- [x] Async REST provider abstraction (`backend/app/llm/`) independent from Phase 4 embedding provider, with strict error classification (`paid_billing_required`, `free_tier_unavailable`, `daily_quota_exhausted`, `token_quota_exhausted`, `rate_limit_exhausted`, `model_unavailable`, `timeout`, `invalid_output`).
- [x] `QuotaManager` (RPM, RPD, cooldown, measured tokens, permanent disable on billing required) and bounded in-process LRU `LLMResponseCache` with citation revalidation.
- [x] Injection-hardened evidence context assembler (`<untrusted_evidence>` delimiter escaping), 7 answer styles, OpenAPI `responseSchema` + Pydantic validation, and bounded repair retry.
- [x] Strict claim-level citation & numeric grounding verifier rejecting fabricated IDs/ungrounded numbers, Phase 5 sufficiency gating, and `/api/v1/assistant/{answer,status,quota}` endpoints.
- [ ] Run live free-tier Gemini smoke test once an eligible `GEMINI_API_KEY` is configured in `.env`.

## Phase 7 — Financial Research Engine
- [x] Module A: Company Intelligence Profiles (`company_intelligence/`) with strict ambiguity-aware resolution, configurable windows, developments, extracted metrics, sentiment, events, and risk/opportunity overview.
- [x] Module B: Competitor Intelligence & Comparison (`competitor_intelligence/`) across 13 dimensions with strict metric compatibility checks and optional same-sector candidate listing.
- [x] Module C: Qualitative Event Impact Analysis (`event_analysis/`) reusing Phase 3 taxonomy, corroboration, contradictions, 8-question breakdown, and market-price unavailability disclaimer.
- [x] Module D: Risk & Opportunity Intelligence (`risk_opportunity/`) with event-cluster deduplication, confidence categories, contradictions, and monitoring indicators.
- [x] Module E: Macroeconomic Intelligence (`macro_intelligence/`) preserving `null` observations, unit checks, period-over-period change validity, and freshness.
- [x] Module F: Automated Research Report Engine (`reports/`) generating structured JSON reports across 7 report types with reversible `research_reports` persistence (`0004_create_research_reports`).
- [x] Module G: Unified Research Orchestrator (`orchestrator/`) coordinating all intents and reusing Phase 5 RAG + Phase 6 Gemini/quota/cache safeguards.
- [x] 13 public `/api/v1/research/*` endpoints, rate limiting, and deterministic unit/integration/migration tests.
- [ ] Run live end-to-end verification against provisioned Neon PostgreSQL and free-tier `GEMINI_API_KEY`.

## Phase 8 — Frontend Product Development
- [x] Dark/light theme persisted in `localStorage` (`finnews_theme_v1`) with semantic CSS variables and zero new dependencies.
- [x] Collapsible desktop sidebar, mobile drawer, skip-to-content link, `Ctrl+K` Global Search modal, live `/api/v1/health` indicator, and Watchlist header badge.
- [x] Strict TypeScript service layer (`frontend/src/services/*`) and Pydantic-aligned types (`frontend/src/types/*`) with zero `any`.
- [x] Complete pages: Overview (`/`), News (`/news`, `/news/:id`), Companies (`/companies`, `/companies/:companyId`), Competitors (`/competitors`), Events (`/events`, `/events/:eventId`), Risks (`/risks`), Opportunities (`/opportunities`), Macro (`/macro`), AI Assistant (`/assistant`), Unified Research (`/research`), Reports (`/reports`, `/reports/:reportId`), Watchlist (`/watchlist`), and 404.
- [x] Recharts wrappers (`SentimentBarChart`, `MacroTrendChart`) with `connectNulls={false}` so missing observations render visibly as gaps.
- [x] `frontend/vercel.json` SPA fallback rewrite for nested routes.
- [x] Automated Vitest suite covering dashboard, theme, watchlist corruption recovery, metadata-only enforcement, company metrics/disclaimer, macro nulls, billing-disabled assistant, event analysis, and safe URL checks.
- [ ] Run live browser E2E verification against deployed/running Neon PostgreSQL + free-tier Gemini API.

## Phase 9 — Testing and Optimization
- [x] SSRF protection (`backend/app/core/url_safety.py`) applied to RSS fetches + redirect-hop validation (`follow_redirects=False`, max 3 hops).
- [x] HTTP security headers (`nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`) and 1 MiB request body limit middleware.
- [x] GitHub Actions `ingest.yml` script-injection hardening via `env:` bindings.
- [x] Bounded `localStorage` watchlist (`MAX_WATCHLIST_ITEMS=100`, `MAX_RAW_STORAGE_BYTES=65536`).
- [x] Reproducible RAG/citation evaluation harness (`tests/integration/test_phase9_rag_eval_and_resilience.py`) + Gemini resilience matrix + SQLi-safety tests.
- [x] Frontend route-level `React.lazy` code splitting + Vite vendor chunks (`index-*.js`: `821.30 kB` → `41.88 kB`; zero Vite chunk-size warnings).
- [x] Dependency audit recorded (`npm audit --omit=dev` flagged `react-router-dom` v6 → v7 breaking upgrade follow-up).
- [ ] Live Neon PostgreSQL, free-tier `GEMINI_API_KEY`, and Chromium E2E verification prior to public Phase 10 launch.

## Phase 10 — Deployment
- [x] Verified current free-tier terms (2026-12-20) for Vercel Hobby, Render Free, Neon Free, and Google Gemini Developer API free tier.
- [x] Added safe, secret-free `render.yaml` Blueprint (`plan: free`, `healthCheckPath: /api/v1/health/live`) alongside existing `frontend/vercel.json` and `infra/Dockerfile.backend`.
- [x] Documented exact operator launch checklist and honest status in `docs/PHASE_10_DEPLOYMENT_REPORT.md`.
- [ ] User provisions Neon Postgres Free Tier and runs `alembic upgrade head` (`0001`–`0004`).
- [ ] User deploys Render Free backend and sets private env vars (`DATABASE_URL`, `CORS_ORIGINS`, `GEMINI_API_KEY`, `SEC_EDGAR_USER_AGENT`, optional `FRED_API_KEY`).
- [ ] User deploys Vercel Hobby frontend (`VITE_API_BASE_URL` pointing to Render HTTPS URL).
- [ ] Execute live end-to-end smoke test, controlled initial ingestion, and Gemini free-tier check.
