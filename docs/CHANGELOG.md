# Changelog

All notable changes to FinNews are documented in this file.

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
