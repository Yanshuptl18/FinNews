# FinNews

**Real-Time Global Financial Intelligence & AI Research Platform**

[![FinNews CI](https://github.com/Yanshuptl18/FinNews/actions/workflows/ci.yml/badge.svg)](https://github.com/Yanshuptl18/FinNews/actions/workflows/ci.yml)
[![Scheduled Ingestion](https://github.com/Yanshuptl18/FinNews/actions/workflows/ingest.yml/badge.svg)](https://github.com/Yanshuptl18/FinNews/actions/workflows/ingest.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)
![PostgreSQL + pgvector](https://img.shields.io/badge/PostgreSQL-pgvector-336791?logo=postgresql&logoColor=white)

FinNews collects financial news, regulatory releases, corporate filings, and macroeconomic indicators from Indian and global public institutions, structures them into a provenance-preserving knowledge base, and supports evidence-grounded research through hybrid Retrieval-Augmented Generation (RAG) and Google Gemini cloud APIs.

Financial information is fragmented across central banks, securities regulators, corporate disclosures, and statistical agencies. FinNews unifies verified public feeds into a searchable, source-linked research platform designed to run on free-tier infrastructure (`₹0` target) with **no user accounts, no Ollama/local LLM, and no paid billing fallback**.

> FinNews is an informational research platform. It does not provide financial advice, execute trades, or guarantee market predictions.

---

## Live Links

| Surface | URL | Notes |
| --- | --- | --- |
| Live Application | https://finnews-blond.vercel.app | React + Vite SPA hosted on Vercel Hobby (no login required) |
| Backend API | https://finnews-h33t.onrender.com | FastAPI service hosted on Render Free (may sleep after 15 min idle; cold start ~50–60 s) |
| OpenAPI / Swagger | https://finnews-h33t.onrender.com/docs | Interactive documentation for all 57 endpoints |
| Source Repository | https://github.com/Yanshuptl18/FinNews | Primary branch: `main` |

---

## Table of Contents

- [Key Features](#key-features)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [AI & Hybrid RAG Pipeline](#ai--hybrid-rag-pipeline)
- [Financial Data Sources](#financial-data-sources)
- [Local Installation](#local-installation)
- [Environment Variables](#environment-variables)
- [API Overview](#api-overview)
- [Testing & Verification](#testing--verification)
- [Deployment & Automation](#deployment--automation)
- [Cost & Free-Tier Limits](#cost--free-tier-limits)
- [Security & Data Retention](#security--data-retention)
- [Known Limitations & Roadmap](#known-limitations--roadmap)
- [Documentation](#documentation)

---

## Key Features

### Financial Data Collection
- Official Indian regulatory & central bank feeds: **SEBI**, **RBI Press Releases**, **RBI Notifications**, and **RBI Speeches**.
- Official global feeds: **Federal Reserve**, **SEC Press Releases**, **European Central Bank (ECB)**, **Bank of England (BoE)**, **BIS Press Releases**, and **BIS Central Bank Speeches**.
- Structured public APIs: **SEC EDGAR** (`10-K`, `10-Q`, `8-K`), **World Bank Open Data** (multi-country macroeconomic series), and **GDELT DOC API v2** (fault-isolated discovery). Optional **FRED** connector activates when `FRED_API_KEY` is provided.
- Deduplication, `ETag` / `Last-Modified` (`HTTP 304`) conditional fetching, URL canonicalization, and response size caps.

### Financial Intelligence
- Company extraction and canonical entity resolution (`companies` + `company_identifiers`, including authoritative SEC CIK seeding).
- Lexicon-based financial sentiment analysis with explicit disclaimers (`not price prediction`).
- Deterministic event classification and cross-source event clustering (`events` + `event_documents`).
- Multi-country macroeconomic indicator storage preserving `null` observations rather than converting missing values to `0`.

### AI Research & Hybrid RAG
- Native **pgvector** `vector(768)` dense retrieval with HNSW indexing (`ix_document_chunks_embedding_hnsw`).
- Genuine SQL-backed **Okapi BM25** sparse retrieval (`bm25_terms` + `bm25_postings`, not `ts_rank`).
- **Reciprocal Rank Fusion (RRF)** combining dense and sparse rankings with transparent degraded-mode reporting.
- Query understanding, deterministic multi-factor reranking, diversity-aware evidence selection, corroboration tracking, and contradiction detection.
- Strict DB citation validation, claim-level verification, and automatic `evidence_only_insufficient` abstention when coverage is weak or Gemini quota is unavailable.

### Company & Research Platform
- Company intelligence profiles, multi-company comparison (`2–4` companies), event impact analysis, risk & opportunity findings, macroeconomic analysis, and structured JSON report generation/viewing.
- Dark/light React dashboard with source coverage panel, storage usage badge, Recharts visualizations, global news/events exploration, and browser-`localStorage` watchlists.
- Public manual refresh (`Update Latest Financial Data`) guarded by an atomic PostgreSQL-backed limit of **5 triggers per hour globally**, single active-run locking, and automatic stale-lock recovery.
- Automated daily ingestion (`02:30 UTC`), weekly macro refresh (Mondays `03:00 UTC`), and dependency-aware retention cleanup.

---

## Architecture

```mermaid
flowchart LR
  subgraph Sources["Public Financial Sources"]
    IN["India RSS: SEBI, RBI"]
    GL["Global RSS: Fed, SEC, ECB, BoE, BIS"]
    API["APIs: SEC EDGAR, World Bank, GDELT, FRED (optional)"]
  end

  subgraph Automation["GitHub Actions (ingest.yml)"]
    CRON["Daily 02:30 UTC / Weekly Mon 03:00 UTC"]
    CLEAN["Retention Cleanup CLI (90d / 730d / 180d / 30d)"]
  end

  subgraph Backend["Render Free — FastAPI Backend"]
    ING["Ingestion, Normalization & Deduplication"]
    INT["Intelligence: Entities, Sentiment, Events"]
    KB["Chunking & BM25 Inverted Index"]
    RET["Dense pgvector + Sparse BM25 + RRF"]
    RAG["Query Understanding, Rerank, Evidence, Citations"]
    REF["Manual Refresh Coordinator (5/hr Atomic DB Lock)"]
    LLM["Gemini Cloud Provider & Abstention Gate"]
  end

  subgraph Data["Neon Free — PostgreSQL 18 + pgvector"]
    DB["20 Tables · vector(768) + HNSW · BM25 · Lifecycle"]
  end

  subgraph Client["Vercel Hobby — React + Vite SPA"]
    UI["16 Lazy-Loaded Routes · LocalStorage Watchlist"]
  end

  IN & GL & API --> CRON --> ING
  ING --> DB
  CRON --> CLEAN --> DB
  DB --> INT --> DB
  DB --> KB --> DB
  KB -->|"gemini-embedding-001 (768d)"| GEM["Google Gemini Developer API (Free Tier)"]
  DB --> RET --> RAG --> LLM --> GEM
  UI <-->|"HTTPS + CORS + Rate Limits"| Backend
  UI -->|"Update Latest Financial Data"| REF --> DB
```

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React 18, Vite 6, TypeScript 5.6, Tailwind CSS 3, React Router 6, TanStack Query 5, Axios, Recharts, Lucide React |
| Backend | Python 3.11, FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2, Alembic, HTTPX, feedparser, psycopg v3 |
| Database | PostgreSQL (Neon Free in production), pgvector (`vector(768)` + HNSW index) |
| AI / RAG | Google Gemini Developer API (`gemini-3.5-flash-lite` generation, `gemini-embedding-001` 768-dim embeddings), SQL Okapi BM25, Reciprocal Rank Fusion |
| Data Sources | SEBI, RBI, Federal Reserve, SEC EDGAR & Press Releases, ECB, BoE, BIS, World Bank Open Data, GDELT DOC API v2, optional FRED |
| Testing & QA | Pytest, Ruff, MyPy, Vitest, Testing Library, ESLint |
| Hosting & Automation | Vercel Hobby (frontend), Render Free (backend), Neon Free (database), GitHub Actions (`ci.yml`, `ingest.yml`) |

---

## AI & Hybrid RAG Pipeline

1. **Ingestion & normalization:** Pulls official RSS/Atom feeds and API records, validates URLs against SSRF rules, deduplicates by canonical URL and content hash, and records source provenance (`metadata_only`, `snippet_only`, or `permitted_full_text`).
2. **Chunking (`chunk-v1`):** Splits eligible text with character offsets (`400` target tokens, `50` overlap, `500` max).
3. **Cloud embeddings & caching:** Generates `768`-dimensional vectors via `gemini-embedding-001` with content-hash caching in `embedding_cache` to minimize free-tier API calls.
4. **Dense retrieval:** Executes native pgvector cosine distance (`<=>`) against `document_chunks.embedding` backed by HNSW index `ix_document_chunks_embedding_hnsw`.
5. **Sparse retrieval:** Computes exact Okapi BM25 (`k1=1.5`, `b=0.75`) over SQL tables `bm25_terms` and `bm25_postings`.
6. **Reciprocal Rank Fusion (RRF):** Merges dense and sparse ranked lists (`RRF(d) = Σ 1 / (k + rank_i(d))`, `k=60`). If embeddings are unavailable, falls back transparently to `sparse_only_fallback`.
7. **Deterministic reranking & evidence selection:** Scores candidates on entity/event match, freshness, and source diversity while penalizing syndicated duplicates.
8. **Corroboration & contradiction checks:** Flags conflicting numeric values, periods, currencies, or units across independent publishers without arbitrarily choosing a winner.
9. **Citation validation:** Verifies every `document_id`, `chunk_id`, HTTP(S) URL, publisher, and completeness tag against PostgreSQL.
10. **Abstention & claim verification:** Calls `gemini-3.5-flash-lite` only when evidence is sufficient and free quota allows; otherwise returns `evidence_only_insufficient` (consuming `0` LLM tokens). Post-generation checks reject unknown evidence IDs and ungrounded numbers.

> FinNews does **not** use a neural/cross-encoder reranker, streaming token responses, Ollama, or local LLM inference. See [FINAL_RAG_EVALUATION_REPORT.md](docs/FINAL_RAG_EVALUATION_REPORT.md) for measured synthetic vs. live production results.

---

## Financial Data Sources

The full 23-source catalog is defined in [source_catalog.py](backend/app/ingestion/source_catalog.py) and served live at `GET /api/v1/sources/catalog`. Only verified reachable sources with `verified_permitted` licensing are enabled.

### Enabled Sources (`13`)

| Source | Region | Type | Category |
| --- | --- | --- | --- |
| SEBI | India | RSS | Indian regulation |
| RBI Press Releases | India | RSS | Central bank |
| RBI Notifications | India | RSS | Indian regulation |
| RBI Speeches | India | RSS | Indian economy |
| Federal Reserve | US | RSS | Central bank |
| SEC Press Releases | US | RSS | Global markets |
| European Central Bank | EU | RSS | Central bank |
| Bank of England | GB | RSS | Central bank |
| BIS Press Releases | Global (CH) | RSS/RDF | Financial research |
| BIS Central Bank Speeches | Global (CH) | RSS/RDF | Financial research |
| SEC EDGAR | US | REST API | Corporate filings (`10-K`/`10-Q`/`8-K`) |
| World Bank Open Data | Global | REST API (CC BY 4.0) | Macroeconomic indicators |
| GDELT DOC API v2 | Global | REST API | News discovery (GitHub Actions) |

### Optional & Disabled Sources (`10`)

- **Optional (disabled until key is set):** `FRED` (`FRED_API_KEY`).
- **Inaccessible during probe (disabled):** `PIB Ministry of Finance` (`HTTP 403`), `NSE India Announcements` (`ReadTimeout`), `Ministry of Finance (India)` (no public RSS found).
- **License-restricted (disabled):** `Business Standard`, `Mint (Livemint)`, `The Economic Times`, `CNBC`, `Bloomberg`, and `Reuters` are excluded because public redistribution requires commercial licensing.

Feed availability, update latency, and XML metadata (such as missing `pubDate` tags on some SEBI entries) vary by publisher.

---

## Local Installation

### Prerequisites
- Python `3.11+`
- Node.js `20+` (CI uses Node `22`) and `npm`
- PostgreSQL with `pgvector` (free [Neon](https://neon.tech) branch or local Docker via `infra/docker-compose.yml`)
- Optional: Google Gemini API key (free tier via Google AI Studio) for embeddings and grounded answers

### 1. Clone the repository

```powershell
git clone https://github.com/Yanshuptl18/FinNews.git
cd FinNews
```

### 2. Backend setup (Windows PowerShell)

```powershell
Copy-Item .env.example .env
# Edit .env with your DATABASE_URL, SEC_EDGAR_USER_AGENT, and optional GEMINI_API_KEY

cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs run at `http://localhost:8000/docs`.

*(Optional local PostgreSQL + pgvector via Docker: `docker compose -f infra/docker-compose.yml up -d`.)*

### 3. Frontend setup (Windows PowerShell)

In a separate terminal from the repository root:

```powershell
cd frontend
npm install
# Optional: set $env:VITE_API_BASE_URL="http://localhost:8000" (otherwise Vite proxies /api to 127.0.0.1:8000)
npm run dev
```

Open `http://localhost:5173`. The dashboard opens directly with no login screen.

### 4. Useful CLI Runners (from `backend/`)

```powershell
# Incremental ingestion dry run (no database writes)
python -m app.jobs.run_pipeline --source rss,sec_edgar --max-records 5 --dry-run --json

# Persisted incremental pipeline + embeddings
python -m app.jobs.run_pipeline --source rss,sec_edgar --max-records 10 --embed --json

# Safe retention cleanup preview (default is --dry-run)
python -m app.jobs.cleanup_expired_data --dry-run --json
```

---

## Environment Variables

Copy the root [`.env.example`](.env.example). **Never commit `.env` or API keys.** Variables prefixed with `VITE_` are compiled into the public browser bundle and must **never** contain secrets.

### Backend (Required for full production functionality)

| Variable | Scope | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Backend only | PostgreSQL connection string (`postgresql+psycopg://...`) |
| `CORS_ORIGINS` | Backend only | Comma-separated allowed browser origins |
| `SEC_EDGAR_USER_AGENT` | Backend only | Descriptive User-Agent with contact email required by SEC fair-access policy |

### Backend (Optional / Feature-Gating)

| Variable | Default / Scope | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | Empty (backend only) | Enables `gemini-embedding-001` dense embeddings and `gemini-3.5-flash-lite` generation |
| `FRED_API_KEY` | Empty (backend only) | Enables the optional FRED macroeconomic connector |
| `GITHUB_DISPATCH_TOKEN` | Empty (backend only) | Optional fine-grained GitHub token (`actions:write`) so manual refreshes dispatch `ingest.yml`; when unset, Render runs a bounded best-effort background thread |
| `MANUAL_REFRESH_GLOBAL_LIMIT_PER_HOUR` | `5` | Shared rolling-hour cap across all visitors |
| `RETENTION_NEWS_DAYS` / `RETENTION_SEC_DAYS` | `90` / `730` | Retention windows for RSS/GDELT news and SEC filings |
| `RETENTION_EVENTS_DAYS` / `RETENTION_INGESTION_RUNS_DAYS` | `180` / `30` | Retention windows for unreferenced events and non-running logs |
| `STORAGE_LIMIT_BYTES` | `1073741824` | Logical database cap used by storage threshold warnings (`60%`/`75%`/`90%`) |

### Frontend (Public browser-visible)

| Variable | Purpose |
| --- | --- |
| `VITE_API_BASE_URL` | Public FastAPI origin (e.g. `https://finnews-h33t.onrender.com`) |
| `VITE_APP_NAME` | Display title (`FinNews`) |

---

## API Overview

FinNews exposes **57 public OpenAPI paths** (no login or JWT). Full interactive schemas live at [`/docs`](https://finnews-h33t.onrender.com/docs) and [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md).

| Group | Example Endpoints | Purpose |
| --- | --- | --- |
| Health | `GET /api/v1/health/live`, `/ready`, `/health` | Liveness, DB readiness, and version status |
| Sources & Lifecycle | `GET /api/v1/sources`, `/health`, `/catalog`, `/pipeline-status`, `/storage-status` | Provider registry, 23-source catalog, backlog, and DB storage metrics |
| Manual Refresh | `GET /api/v1/sources/refresh/status`, `POST /api/v1/sources/refresh` | Public `5/hr` atomic update coordinator (`202`/`409`/`429`) |
| Ingestion | `GET /api/v1/ingestion/runs`, `POST /api/v1/ingestion/trigger` | Audit history and rate-limited manual trigger |
| News & Macro | `GET /api/v1/news`, `/news/{id}`, `/economics/series`, `/economics/series/{id}` | Provenance-preserving documents and economic time series |
| Intelligence | `GET /api/v1/companies`, `/events`, `/sentiment/overview`, `POST /api/v1/intelligence/process` | Resolved entities, clustered events, and sentiment summaries |
| Knowledge & Retrieval | `GET /api/v1/knowledge/status`, `POST /api/v1/retrieval/dense`, `/sparse`, `/hybrid` | pgvector cosine, Okapi BM25, and RRF search |
| Advanced RAG & AI | `POST /api/v1/rag/retrieve`, `/citations/validate`, `/contradictions/detect`, `/api/v1/assistant/answer` | Evidence pipeline, validation, and grounded Gemini synthesis |
| Research Engine | `GET /api/v1/research/companies/{id}/profile`, `POST /compare`, `/macro/analyze`, `/reports/generate`, `/execute` | Profiles, comparisons, event/risk/opportunity analysis, and JSON reports |

---

## Testing & Verification

Run from the repository root (backend) and `frontend/` (UI):

```powershell
# Backend (using backend\.venv)
backend\.venv\Scripts\ruff.exe check backend tests
backend\.venv\Scripts\mypy.exe backend\app
backend\.venv\Scripts\python.exe -m pytest tests -q

# Frontend
cd frontend
npm run typecheck
npm run lint
npm test
npm run build
```

Latest verified final-audit results (`2026-12-29`):
- **Backend:** Ruff lint passed (`0` errors after fixing `I001` in `0005_phase15_lifecycle_tables.py`), MyPy passed (`0` issues across `150` source files), Pytest passed (**`142/142`**), `uv pip check` compatible (`44` packages).
- **Frontend:** TypeScript (`0`), ESLint (`0`), Vitest (**`9/9`**), Vite production build (`0`, `40.97 kB` entry JS, `841.2 kB` total assets incl. lazy chunks).
- **Production checks:** All `22` live API/RAG probes returned `HTTP 200` with valid CORS, security headers, `3/3` validated citations on supported Indian RBI query, and `evidence_only_insufficient` (`0` LLM tokens) on out-of-corpus query.

---

## Deployment & Automation

Production runs across four free-tier services:

1. **Vercel Hobby** (`frontend/`, `frontend/vercel.json` SPA rewrites) — serves React app with `VITE_API_BASE_URL=https://finnews-h33t.onrender.com`.
2. **Render Free** (`backend/`, `render.yaml`) — runs `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
3. **Neon Free** (`neondb`, PostgreSQL `18.7`, `pgvector 0.8.7`) — stores 20 tables across Alembic revisions `0001`–`0005`.
4. **GitHub Actions** ([`.github/workflows/ingest.yml`](.github/workflows/ingest.yml)) — runs daily incremental ingestion + embeddings + retention cleanup at `02:30 UTC` (`08:00 IST`) and weekly World Bank refresh Mondays at `03:00 UTC` (`08:30 IST`), protected by `concurrency` (`cancel-in-progress: false`), `timeout-minutes: 15`, and `permissions: contents: read`.

Required GitHub Actions secrets (names only): `DATABASE_URL`, `SEC_EDGAR_USER_AGENT`, `GEMINI_API_KEY` (optional: `FRED_API_KEY`).

---

## Cost & Free-Tier Limits

FinNews targets **₹0/month**, but free tiers have real limits and are not guaranteed to remain free permanently:

- **Render Free:** Sleeps after ~15 min idle (cold starts ~50–60 s); `512 MB` RAM; in-memory rate-limit/cache/quota counters reset on restart.
- **Neon Free:** `1 GB` logical storage cap per branch (current usage: `11.1 MB` / `1.03%`); scales to zero when idle.
- **Gemini Developer API Free Tier:** Enforces RPM/TPM/RPD caps; FinNews never switches to paid billing automatically.
- **GitHub Actions (private repo):** `2,000` free minutes/month (daily ~44 s run + weekly macro ≈ `35–60 min/month`).
- **Vercel Hobby:** Non-commercial/personal usage limits apply.

---

## Security & Data Retention

- **Zero authentication surface:** No passwords, JWTs, or personal user accounts; watchlists reside in browser `localStorage`.
- **Server-side secrets:** API keys and database URLs stay strictly in backend/Actions environments; automated scans verified `0` hardcoded secrets or unsafe DOM sinks (`dangerouslySetInnerHTML`, `innerHTML`, `eval`).
- **SSRF & request hardening:** `validate_public_http_url` blocks private/loopback/link-local/metadata IPs, non-HTTP(S) schemes, custom ports, and unsafe redirects. Requests are capped at `1 MiB`; responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Permissions-Policy`.
- **Abuse protection:** Per-IP sliding-window middleware plus PostgreSQL-serialized global `5/hr` manual refresh throttling using truncated SHA-256 IP hashes.
- **Retention policy:** General news `90d`, SEC EDGAR `730d`, unreferenced events `180d`, non-running `ingestion_runs` `30d` (expired embeddings/BM25 postings deleted safely). Companies, macro observations, `research_reports`, and report-referenced documents/events are preserved.

---

## Known Limitations & Roadmap

### Current Limitations
- **Best-effort Render manual refresh:** `GITHUB_DISPATCH_TOKEN` is currently unset, so manual button triggers execute inside a Render daemon thread (`lock_expires_at` recovers stale locks after restarts).
- **Small live corpus (`17` documents):** Will expand naturally via daily `02:30 UTC` runs; synthetic RAG metrics (`1.00`) are **not** real-world benchmarks.
- **Deferred frontend major upgrade:** `npm audit --omit=dev` flags `react-router` (`high`) and `react-router-dom` (`moderate`) in `6.28.1`; upgrading to `react-router-dom@7.18.8` is a breaking major change deferred to a dedicated migration pass (SSR `deserializeErrors` advisory does not affect this client-only SPA).
- **Formatting drift:** `ruff format --check` flags minor formatting differences in `33` existing files (`ruff check` lint passes `0` errors).
- **Provider gaps:** `SEBI` omits `pubDate` on some RSS items (`Unavailable` shown honestly); `FRED` awaits an optional free API key; paywalled outlets remain disabled.

### Planned Next Steps
- Optional `GITHUB_DISPATCH_TOKEN` (`actions:write`) to make public manual refreshes dispatch `ingest.yml` durably.
- Dedicated `react-router-dom` v7 migration branch and verification.
- Larger labeled real-world RAG evaluation dataset once daily ingestion builds multi-week coverage.
- Add an explicit open-source `LICENSE` file if public redistribution terms are desired.

---

## Documentation

- [FINAL_PRODUCTION_AUDIT_REPORT.md](docs/FINAL_PRODUCTION_AUDIT_REPORT.md) — Complete final engineering audit & readiness verdict
- [FINAL_RAG_EVALUATION_REPORT.md](docs/FINAL_RAG_EVALUATION_REPORT.md) — Synthetic vs. live RAG, citation, abstention & resilience metrics
- [PHASE_15_GLOBAL_NEWS_AUTOMATION_AND_RETENTION_REPORT.md](docs/PHASE_15_GLOBAL_NEWS_AUTOMATION_AND_RETENTION_REPORT.md) — Source expansion, daily cron, manual refresh & retention
- [API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) — Endpoint reference
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — System design
- [DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) — Relational & pgvector schema
- [DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) — Cloud deployment setup
- [TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md) — Test methodology
