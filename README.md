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

## Current Status — Phase 2 (Global Financial Data Ingestion Engine)

| Capability | Status |
| --- | --- |
| Project structure, docs, `.env.example`, `.gitignore` | Implemented |
| FastAPI backend foundation, settings, structured logging, rate limiter | Implemented |
| Health endpoints (`/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/health`) | Implemented |
| Ingestion schema & Alembic migration (`0001_create_ingestion_schema`) | Implemented (5 tables) |
| Providers: GDELT, RSS/Atom, SEC EDGAR, World Bank, FRED | Implemented (fixture-tested; live DB pending) |
| Normalization (UTC, URL, publisher, language, SHA-256) & 3-level dedup design | Implemented |
| Idempotent ingestion service, CLI (`python -m app.jobs.ingest`), public APIs | Implemented |
| GitHub Actions ingestion workflow (`.github/workflows/ingest.yml`) | Implemented (cron commented until secrets set) |
| React + Vite + TypeScript + Tailwind responsive shell & navigation | Implemented (Phase 1 shell) |
| Sentiment, entity extraction, event detection & clustering | Planned (Phase 3) |
| Embeddings (`gemini-embedding-001`), pgvector, sparse retrieval | Planned (Phase 4) |
| Hybrid RAG, RRF, reranking, citation verification | Planned (Phase 5) |
| Cloud LLM integration (Gemini API free tier, quota handling, caching) | Planned (Phase 6) |
| Research engine, full dashboards, evaluation, cloud deployment | Planned (Phases 7–10) |

### CLI Ingestion Runner

From `backend/` (with `.venv` activated):

```powershell
# Safe dry run (no database required)
python -m app.jobs.ingest --source gdelt --query "central bank interest rates" --max-records 10 --dry-run

# Persist all enabled providers (requires DATABASE_URL pointing to PostgreSQL)
python -m app.jobs.ingest --source all --max-records 25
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
