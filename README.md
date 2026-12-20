# FinNews

**Real-Time Global Financial Intelligence & AI Research Platform**

FinNews is a public, zero-budget (`₹0`), open-source-first financial research platform built from scratch. It is designed to continuously ingest publicly accessible financial news, regulatory filings, and macroeconomic indicators, organize them into a provenance-preserving knowledge base, and power evidence-grounded research using cloud-based LLM free tiers and hybrid Retrieval-Augmented Generation (RAG).

> **Research platform notice:** FinNews is an informational and research tool, not an automated trading system or financial advisory service.

## Core Principles

- **Completely independent codebase** built from scratch.
- **Zero budget (`₹0`)**: open-source tooling, public data sources, and genuinely free cloud tiers with no mandatory credit card.
- **Cloud-based LLM APIs only**: Google Gemini API free tier (primary, planned Phase 6) and optional Groq free tier. No Ollama and no local LLM inference.
- **Public access — no login**: no user accounts, JWT, signup, or passwords. User preferences and watchlists will use browser `localStorage`; backend endpoints apply IP-based rate limiting.
- **Honest provenance and coverage**: stores metadata-only, snippet-only, or permitted full-text records without bypassing paywalls or inventing citations.

## Current Status — Phase 8 (Complete Frontend Product Development)

> **Zero-cost cloud-only guarantee:** FinNews uses Google Gemini Developer API (`gemini-3.5-flash-lite`, verified 2026-12-20) on an eligible **free tier only**. There is **no Ollama**, **no local LLM**, **no paid fallback**, and **no provider-side paid context caching**. When free quota is exhausted or billing is required, FinNews gracefully returns evidence-only mode.

| Capability | Status |
| --- | --- |
| Project structure, docs, `.env.example`, `.gitignore` | Implemented |
| FastAPI backend foundation, settings, structured logging, rate limiter | Implemented |
| Health endpoints (`/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/health`) | Implemented |
| Phase 2 ingestion schema, 5 providers, dedup, CLI, public APIs, workflow | Implemented (fixture-tested; live DB pending) |
| Phase 3 intelligence schema, SEC tickers, entity resolution, sentiment, 21 events, clustering | Implemented (fixture-tested; live DB pending) |
| Phase 4 knowledge base (`pgvector` `VECTOR(768)` + HNSW + BM25 + `embedding_cache` + RRF) | Implemented (mock-tested; live DB & key pending) |
| Phase 5 query understanding, reranking, evidence, corroboration, contradictions, citations | Implemented |
| Phase 6 Gemini async REST provider, quota guard, LRU cache, claim verification & APIs | Implemented (mock-tested; live key pending) |
| Phase 7 research engine (7 modules, 13 `/api/v1/research/*` APIs, `research_reports` table) | Implemented (mock/SQLite-tested; live DB & key pending) |
| Phase 8 React + TypeScript + Tailwind frontend (16 routes, dark/light theme, Recharts, Watchlist, Global Search) | Implemented (mock-tested; live browser/DB E2E pending) |
| Testing optimization & cloud deployment | Planned (Phases 9–10) |

### CLI Runners

From `backend/` (with `.venv` activated):

```powershell
# Phase 2 ingestion dry run (no database required)
python -m app.jobs.ingest --source gdelt --query "central bank interest rates" --max-records 10 --dry-run

# Phase 2 persist all enabled providers (requires PostgreSQL DATABASE_URL)
python -m app.jobs.ingest --source all --max-records 25

# Phase 3 seed SEC companies & process unprocessed documents
python -m app.jobs.process_intelligence --load-sec-tickers --max-tickers 500 --batch-size 25

# Phase 4 chunk, BM25-index, and cache-embed documents
python -m app.jobs.build_knowledge_base --batch-size 25 --dry-run
python -m app.jobs.build_knowledge_base --batch-size 25 --retry-failed --json
```

## Repository Structure

```text
FinNews/
├── .github/workflows/   # CI workflow (and future scheduled ingestion workflows)
├── backend/             # FastAPI modular monolith, SQLAlchemy, Alembic
├── frontend/            # React + Vite + TypeScript + Tailwind CSS app
├── docs/                # Architecture, DB design, API, plan, testing, deployment
├── infra/               # Local PostgreSQL (pgvector) Docker Compose & Dockerfile
└── tests/               # Backend unit and integration tests (Pytest)
```

## Quick Start (Phase 1)

### Prerequisites
- Python 3.11+ (with `uv` recommended)
- Node.js 20+ and npm 10+
- Optional for local DB readiness check: Docker Desktop (for `infra/docker-compose.yml`) or a free Neon Postgres connection string

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
```

### 2. Backend Setup
```powershell
cd backend
uv venv --python 3.11 .venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs (interactive OpenAPI) are available at `http://localhost:8000/docs`.

### 3. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. The dashboard opens directly with no login screen.

### 4. Local PostgreSQL with pgvector (Optional)
```powershell
docker compose -f infra/docker-compose.yml up -d
```

## Verification Commands

Backend (from repository root, using `backend\.venv`):
```powershell
backend\.venv\Scripts\ruff.exe check backend tests
backend\.venv\Scripts\pytest.exe
```

Frontend (from `frontend/`):
```powershell
npm run typecheck
npm run lint
npm test
npm run build
```

## Documentation

- [DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md)
- [ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md)
- [API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md)
- [TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md)
- [DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md)
- [CHANGELOG.md](docs/CHANGELOG.md)
- [PHASE_7_REPORT.md](docs/PHASE_7_REPORT.md)
- [PHASE_8_REPORT.md](docs/PHASE_8_REPORT.md)
