# FinNews Development Plan

> **Budget:** ₹0 | **Auth:** None (public) | **LLM:** Cloud APIs only (no Ollama)

## Phase Overview

| Phase | Name | Status |
| --- | --- | --- |
| 1 | Foundation | **In Progress (Current Session)** |
| 2 | Financial Data Ingestion | Planned |
| 3 | Financial Intelligence Processing | Planned |
| 4 | Knowledge Base | Planned |
| 5 | Advanced RAG | Planned |
| 6 | Cloud LLM Integration | Planned |
| 7 | Financial Research Engine | Planned |
| 8 | Frontend Product Development | Planned |
| 9 | Testing and Optimization | Planned |
| 10 | Deployment | Planned |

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
- Design and migrate `data_sources`, `ingestion_runs`, `documents`, `economic_series`, `economic_observations` tables.
- Implement connectors respecting rate limits and terms of use:
  1. GDELT (global news discovery)
  2. Official RSS feeds (financial publications & press releases)
  3. SEC EDGAR (company filings with compliant `User-Agent`)
  4. World Bank Open Data
  5. FRED (optional free API key)
- Normalization, URL/content deduplication, access-level tagging (`metadata_only`, `snippet_only`, `permitted_full_text`).
- Idempotent CLI runner + GitHub Actions scheduled cron workflow.
- Source health and ingestion monitoring endpoints.

## Phase 3 — Financial Intelligence Processing
- Company entity dictionary (seeded from SEC EDGAR company tickers JSON) and entity extraction/resolution.
- Financial sentiment analysis (free/open-source approach evaluated against Render/GHA memory constraints).
- Financial event detection, clustering, and extractive/concise summarization.
- Store sentiment/event tables and expose read APIs.

## Phase 4 — Knowledge Base
- Text chunking with strict source provenance.
- Embedding generation via Google AI Studio free tier (`gemini-embedding-001`, 768 dims via MRL).
- `pgvector` storage + HNSW indexing inside Neon's 1 GB budget.
- True BM25 sparse retrieval index (not `ts_rank` mislabeled as BM25).
- Metadata indexing (source, company, date, access level).

## Phase 5 — Advanced RAG
- Query understanding (company/ticker extraction, time-range parsing).
- Hybrid dense + sparse retrieval with Reciprocal Rank Fusion (RRF).
- Metadata filtering, time-aware scoring, company relevance boosting, reranking.
- Evidence selection, citation verification, contradiction detection, insufficient-evidence detection.

## Phase 6 — Cloud LLM Integration
- Abstract `LLMProvider` interface.
- Primary provider: Google Gemini API free tier (`gemini-2.5-flash` / Flash-Lite).
- Optional secondary free provider: Groq free tier.
- Request/token tracking, rate-limit handling, timeouts, exponential backoff retries, DB response caching.
- Graceful quota-exhaustion responses (never auto-switch to paid tiers).

## Phase 7 — Financial Research Engine
- Company Intelligence Profiles.
- Competitor / Peer Comparison.
- Event Impact & Timeline Intelligence.
- Risk and Opportunity Analysis (strictly fact vs claim vs interpretation vs hypothetical).
- Automated Research Reports with traceable citations.

## Phase 8 — Frontend Product Development
- Complete dashboard powered by real ingested data (no mock/fake data).
- Live Financial News Explorer with filters and source provenance badges.
- AI Research Assistant UI with inline verified citations and quota notices.
- Company Intelligence, Comparison, Event Intelligence, Economic Intelligence, Analytics.
- Browser `localStorage` Watchlists, Saved Research, Preferences, and Alerts.
- System Status, Ingestion Monitoring, AI Transparency, and RAG Evaluation views.

## Phase 9 — Testing and Optimization
- Automated RAG evaluation suite (recall@k, faithfulness, citation validity, insufficient-evidence rate).
- Query latency and Neon storage optimization.
- Security hardening, rate-limit tuning, abuse testing.
- End-to-end data quality audits.

## Phase 10 — Deployment
- Deploy PostgreSQL + `pgvector` on Neon Free Tier.
- Deploy FastAPI backend on Render Free Web Service.
- Deploy React SPA on Vercel Hobby (non-commercial).
- Configure GitHub Actions cron ingestion workflows and secrets.
- Full end-to-end verification and production runbook.
