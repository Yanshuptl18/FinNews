# FinNews Architecture

> **Status:** Living architecture document. Phases 1–8 are **implemented** (cloud-only Gemini free tier, zero paid fallback, zero Ollama, public no-login React SPA); Phases 9–10 remain **planned**.

## 1. Architectural Style

FinNews uses a **modular monolith** architecture to maximize development speed, testability, and zero-cost deployability while keeping strict module boundaries:

- **API layer** (`backend/app/api/`) — HTTP routing, request/response validation (Pydantic), status codes, OpenAPI docs.
- **Service layer** (`backend/app/services/`) — Business logic, orchestration, health checks, future ingestion/RAG/research workflows.
- **Data access layer** (`backend/app/db/`, `backend/app/models/`) — SQLAlchemy 2.0 ORM, session management, Alembic migrations.
- **External providers** (`backend/app/providers/`) — Isolated connectors for financial data sources (Phase 2) and cloud LLM/embedding APIs (Phase 6).
- **Cross-cutting core** (`backend/app/core/`) — Typed settings, structured logging, exception handlers, rate limiting.

No Redis, Celery, RabbitMQ, or Ollama services are required. This keeps the architecture genuinely operable on `₹0` free cloud tiers.

## 2. High-Level System Diagram

```mermaid
flowchart LR
    User["Public Browser (No Login)"] -->|"HTTPS"| FE["React + Vite SPA (Vercel Hobby)"]
    FE -->|"REST /api/v1"| BE["FastAPI Modular Monolith (Render Free)"]
    BE -->|"SQL + pgvector"| DB[("PostgreSQL + pgvector (Neon Free)")]
    GHA["GitHub Actions Cron (Free on Public Repo)"] -->|"Ingestion & Enrichment CLI"| DB
    GHA -->|"Fetch"| Sources["GDELT / RSS / SEC EDGAR / World Bank / FRED"]
    BE -.->|"Phase 6: Cloud LLM + Embeddings"| Gemini["Google Gemini API Free Tier"]
    BE -.->|"Phase 6: Optional Fallback"| Groq["Groq API Free Tier"]
    User ---|"Watchlists & Prefs"| LS["Browser localStorage"]
```

Solid lines represent the Phase 1 core path or planned primary runtime flow; dotted lines represent planned Phase 6 cloud AI integrations.

## 3. Non-Negotiable Constraints

1. **Independent project** — Completely new codebase, database, and Git history.
2. **Zero budget (`₹0`)** — No paid APIs, paid DBs, paid hosting, or mandatory credit cards.
3. **Cloud-based LLM APIs only** — No Ollama, no local LLM inference, no hybrid local/cloud LLM mode.
4. **Public access (no login)** — No authentication, signup, JWT, or user tables. Browser-specific features (watchlists, saved research, UI preferences) will reside in `localStorage`. Abuse protection uses backend IP-based rate limiting.
5. **Graceful degradation** — If the database is unreachable, `/api/v1/health/live` stays `200` and `/api/v1/health/ready` reports `503`. When LLM free quota is exhausted (Phase 6), the API reports unavailability clearly and never switches to a paid provider.

## 4. Planned Backend Module Boundaries

| Module | Phase | Responsibility | Status |
| --- | --- | --- | --- |
| `core` | 1 | Env settings, structured JSON/text logging, error handlers, rate limit middleware | Implemented |
| `db` | 1 | SQLAlchemy 2.0 engine, session factory, declarative `Base`, Alembic setup | Implemented |
| `api/routes/health.py` | 1 | Liveness, readiness, and metadata health checks | Implemented |
| `ingestion/providers/*` | 2 | GDELT, RSS/Atom, SEC EDGAR, World Bank, FRED | Implemented |
| `ingestion/service.py` | 2 | Normalization, 3-level dedup design, run audit, idempotent upserts | Implemented |
| `jobs/ingest.py` | 2 | Standalone CLI runner (`python -m app.jobs.ingest`) | Implemented |
| `api/routes/{sources,ingestion,news,economics}.py` | 2 | Public ingestion monitoring, trigger, news & macro endpoints | Implemented |
| `intelligence/{companies,entities}.py` | 3 | SEC company loader, normalization, ambiguity-aware entity resolution | Implemented |
| `intelligence/{sentiment,events,clustering,summarizer}.py` | 3 | Financial lexicon (+ opt-in FinBERT), 21-type events, clustering, extractive summary | Implemented |
| `intelligence/pipeline.py`, `jobs/process_intelligence.py` | 3 | Idempotent Phase 3 pipeline, overlap guard, standalone CLI | Implemented |
| `api/routes/{companies,events,intelligence}.py` | 3 | Public company, event, sentiment, and bounded processing APIs | Implemented |
| `knowledge/chunking.py`, `knowledge/embeddings/*` | 4 | Provenance chunker (`chunk-v1`), cloud `gemini-embedding-001` (768d) abstraction & cache | Implemented |
| `knowledge/bm25_index.py`, `knowledge/retrieval/*` | 4 | `pgvector` dense search, genuine SQL Okapi BM25, Hybrid RRF with fallbacks | Implemented |
| `knowledge/{query,pipeline,evaluation}.py`, `jobs/build_knowledge_base.py` | 4 | Deterministic query prep, idempotent indexing pipeline, CLI, eval metrics | Implemented |
| `api/routes/knowledge.py` | 4 | Public knowledge-base & dense/sparse/hybrid retrieval endpoints | Implemented |
| `rag/query_understanding/*` | 5 | 15 intents (+ `unknown`), temporal parser, Phase 3 entity reuse, bounded decomposition | Implemented |
| `rag/reranking/*`, `rag/retrieval_pipeline.py` | 5 | Explainable deterministic reranker & 10-stage evidence pipeline (no LLM answers) | Implemented |
| `rag/evidence/*`, `rag/citations/*`, `rag/evaluation.py` | 5 | Corroboration, contradictions, selection, strict citation checks, sufficiency, `nDCG@K` | Implemented |
| `api/routes/rag.py` | 5 | Public `/api/v1/rag/*` evidence, citation, contradiction & status endpoints | Implemented |
| `llm/{base,gemini,factory,quota,cache}.py` | 6 | Cloud Gemini (`gemini-3.5-flash-lite`) REST client, billing block, RPM/RPD guard, LRU cache | Implemented |
| `llm/{context,generation,verification,service}.py` | 6 | Injection-hardened context, structured output, claim-level DB citation verifier | Implemented |
| `api/routes/assistant.py` | 6 | Public `/api/v1/assistant/{answer,status,quota}` endpoints (evidence-only fallback) | Implemented |
| `research/{common,company_intelligence,competitor_intelligence}/` | 7 | Shared period/resolver/metric helpers, company profiles, 13-dimension compatibility-checked comparison | Implemented |
| `research/{event_analysis,risk_opportunity,macro_intelligence}/` | 7 | Qualitative event impact, deduplicated risks/opportunities, World Bank/FRED macro analysis | Implemented |
| `research/{reports,orchestrator}/`, `api/routes/research.py` | 7 | 7 structured JSON report types (`research_reports` persistence), unified `/api/v1/research/*` orchestrator (13 endpoints) | Implemented |

## 5. Planned Hybrid Retrieval & RAG Architecture (Phases 4–5)

- **Dense retrieval:** `pgvector` cosine similarity using `gemini-embedding-001` (Matryoshka dimension reduced to `768` to conserve Neon's 1 GB free storage).
- **Sparse retrieval:** True **BM25** component (either a dedicated Python/Postgres BM25 implementation or `bm25s` over indexed corpus metadata/chunks; PostgreSQL `ts_rank` will **not** be mislabeled as BM25). Exact choice will be benchmarked during Phase 4 against Neon's 1 GB cap and Render's free memory limit.
- **Fusion & ranking:** Reciprocal Rank Fusion (RRF), metadata filters (company, source, content type), time-decay weighting, company relevance scoring, and reranking.
- **Grounding & safety:** Every generated claim must map to stored source records with title, publisher, publication date, and original URL. Outputs explicitly separate verified facts, publisher-reported claims, AI interpretations, and hypothetical scenarios, and report insufficient evidence when coverage is lacking.

## 6. Background Processing Strategy (Zero Cost)

- Phase 2+ ingestion runs as **idempotent CLI jobs** (e.g., `python -m app.jobs.ingest --source gdelt`) invoked on a schedule by **GitHub Actions** cron workflows (unmetered free minutes on public repositories).
- Trade-offs documented: GitHub Actions cron can experience scheduling delays and auto-disables after 60 days of repository inactivity. Jobs therefore use watermarks, idempotent upserts, and retry/backoff so missed runs catch up cleanly.
- This eliminates running always-on background workers, Redis, or Celery on free hosting.

## 7. Security & Public Abuse Protection (No Login)

- Secrets loaded exclusively from environment variables; `.env` is gitignored.
- Strict CORS origin allowlist configured via `CORS_ORIGINS`.
- Phase 1 includes a lightweight in-memory IP sliding-window rate limiter (`RATE_LIMIT_ENABLED`, `RATE_LIMIT_REQUESTS_PER_MINUTE`) that returns HTTP `429` with `Retry-After`.
  - *Known Phase 1 limitation:* In-memory counters reset on process restart/spin-down and are per-worker. That is acceptable for a single free Render instance; if multi-worker scaling is ever introduced, persistent DB-backed counters will be evaluated.
- `TRUSTED_PROXY_COUNT` controls safe `X-Forwarded-For` parsing so clients cannot trivially spoof IP headers.
- All future LLM prompt inputs will be sanitized and bounded to prevent prompt injection and free-quota draining.

## 8. Key Frontend Architecture Decisions

- **React 18 + Vite + TypeScript** — fast builds, strict typing, clean SPA deployment on Vercel Hobby.
- **Tailwind CSS v3** — utility-first dark research-terminal aesthetic with custom semantic tokens.
- **React Router v6** — client-side routing matching the full FinNews information architecture (Overview, Discover, Research, Analytics, Workspace, System).
- **TanStack Query v5** — server-state caching, retry control, live backend health status indicator.
- **Axios** — centralized API client with base URL, timeouts, and typed errors.
- **No login walls** — root route `/` opens straight into the Global Dashboard.
