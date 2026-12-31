# FinNews

**Real-Time Global Financial Intelligence & AI Research Platform**

> **Project Status: Development Complete & Feature-Frozen (Release Ready with Documented Limitations)**  
> Final verified benchmark: **Phase 25 Neon Run `8`** (`200` live official documents, `133` real-world queries, `1,034/1,034` valid citations, `₹0.00` operating cost).

[![FinNews CI](https://github.com/Yanshuptl18/FinNews/actions/workflows/ci.yml/badge.svg)](https://github.com/Yanshuptl18/FinNews/actions/workflows/ci.yml)
[![Scheduled Ingestion](https://github.com/Yanshuptl18/FinNews/actions/workflows/ingest.yml/badge.svg)](https://github.com/Yanshuptl18/FinNews/actions/workflows/ingest.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)
![PostgreSQL + pgvector](https://img.shields.io/badge/PostgreSQL-pgvector-336791?logo=postgresql&logoColor=white)

FinNews collects financial news, central bank communications, regulatory releases, corporate SEC filings, and macroeconomic indicators from Indian and global public institutions. It structures them into a provenance-preserving knowledge base and delivers evidence-grounded research via hybrid Retrieval-Augmented Generation (RAG) and the Google Gemini Developer API free tier.

Built completely independently from scratch to run on free-tier infrastructure (**₹0 target**): **no login/accounts, no Ollama or local LLM inference, and no automatic paid fallback**.

> FinNews is an informational research platform, not financial advice. It does not execute trades or guarantee market predictions.

---

## Live Links

| Surface | URL | Notes |
| --- | --- | --- |
| Live Application | https://finnews-blond.vercel.app | React + Vite SPA on Vercel Hobby (no login required) |
| RAG Evaluation Dashboard | https://finnews-blond.vercel.app/rag-benchmark | Live Phase 20–25 retrieval, citation, abstention & sweep analytics |
| Sentiment Benchmark | https://finnews-blond.vercel.app/benchmark | Cloud sentiment benchmark results (Phase 18–19) |
| Backend API | https://finnews-h33t.onrender.com | FastAPI on Render Free (sleeps after ~15 min idle; cold start ~50–60 s) |
| OpenAPI / Swagger | https://finnews-h33t.onrender.com/docs | Interactive docs for all **70** public endpoints |
| Source Repository | https://github.com/Yanshuptl18/FinNews | Primary branch: `main` |

---

## Table of Contents

- [Key Capabilities](#key-capabilities)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [RAG Pipeline & Reliability Engineering](#rag-pipeline--reliability-engineering)
- [Phase 20–25 Benchmark Progression](#phase-2025-benchmark-progression)
- [Financial Data Sources](#financial-data-sources)
- [Local Installation](#local-installation)
- [Environment Variables](#environment-variables)
- [API Overview](#api-overview)
- [Testing & Verification](#testing--verification)
- [Deployment & Automation](#deployment--automation)
- [Cost & Free-Tier Limits](#cost--free-tier-limits)
- [Known Limitations](#known-limitations)
- [Documentation](#documentation)

---

## Key Capabilities

- **Official Global & Indian Ingestion:** SEBI, RBI (Press Releases, Notifications, Speeches), Federal Reserve, SEC Press Releases, ECB, Bank of England, BIS (Press Releases & Speeches), **SEC EDGAR** (`10-K`, `10-Q`, `8-K`, `20-F`, `6-K`), **World Bank Open Data**, **GDELT DOC API v2**, and optional **FRED**.
- **Financial Intelligence Processing:** Canonical entity resolution (`companies` + `company_identifiers`), lexicon sentiment analysis (with cloud benchmark comparison in `/benchmark`), deterministic event classification and clustering, and macroeconomic time-series storage preserving `null` observations.
- **Hybrid RAG with Adaptive Dynamic RRF:** Native pgvector `vector(768)` HNSW cosine search + exact SQL Okapi BM25 (`bm25_terms` / `bm25_postings`) + intent-aware weighted Reciprocal Rank Fusion (`2.0:0.5` for pure semantic paraphrases, `1.0:1.0` otherwise).
- **Multi-Company Retrieval Preservation:** Query decomposition preserves explicit filing forms (`20-F`, `6-K`, `10-K`, `10-Q`, `8-K`, `S-1`, `DEF 14A`, `/A`), report qualifiers, and date/fiscal-period constraints across multi-company comparisons.
- **Abstention & Hallucination Prevention:** Pre-LLM sufficiency gate checks missing named entities, missing calendar windows, prompt-injection patterns, and metadata-only metric traps before calling Gemini; post-generation verification validates every citation against PostgreSQL.
- **Research & Dashboard Experience:** Company profiles, multi-company comparison (`2–4` companies), macro analysis, risk/opportunity findings, structured JSON research reports, browser-`localStorage` watchlists, public `5/hr` manual refresh coordinator, and live benchmark dashboards (`/rag-benchmark`, `/benchmark`).
- **Cloud-Only Benchmark Workers:** Both sentiment benchmarking (`sentiment-benchmark.yml`) and RAG evaluation (`rag-evaluation.yml`) execute on GitHub Actions runners so heavy jobs never impact Render Free (`512 MB` RAM).

---

## System Architecture

```mermaid
flowchart LR
  subgraph Sources["Public Financial Sources"]
    IN["India RSS: SEBI, RBI"]
    GL["Global RSS: Fed, SEC, ECB, BoE, BIS"]
    API["APIs: SEC EDGAR (10-K/Q/8-K/20-F/6-K), World Bank, GDELT, FRED (opt.)"]
  end

  subgraph Automation["GitHub Actions Workers"]
    CRON["ingest.yml — Daily 02:30 UTC / Weekly Mon 03:00 UTC"]
    CLEAN["Retention Cleanup CLI (defers during active eval)"]
    EVAL["rag-evaluation.yml & sentiment-benchmark.yml"]
  end

  subgraph Backend["Render Free — FastAPI Backend (70 Paths)"]
    ING["Ingestion, Normalization & Deduplication"]
    INT["Intelligence: Entities, Sentiment, Events"]
    KB["Chunking (chunk-v1) & SQL Okapi BM25"]
    RET["Dense pgvector + Sparse BM25 + Adaptive RRF"]
    RAG["Decomposer, Reranker, Evidence, Citations, Sufficiency"]
    LLM["Gemini Cloud Provider (Free Tier, No Paid Fallback)"]
  end

  subgraph Data["Neon Free — PostgreSQL 18.7 + pgvector 0.8.7"]
    DB["30 Tables · 21 MB · Alembic 0008 · HNSW vector(768)"]
  end

  subgraph Client["Vercel Hobby — React + Vite SPA"]
    UI["Dashboard, Assistant, Research, /rag-benchmark, /benchmark"]
  end

  IN & GL & API --> CRON --> ING --> DB
  CRON --> CLEAN --> DB
  EVAL --> DB
  DB --> INT --> DB
  DB --> KB --> DB
  KB -->|"gemini-embedding-001 (768d)"| GEM["Google Gemini Developer API (Free Tier)"]
  DB --> RET --> RAG --> LLM --> GEM
  UI <-->|"HTTPS + CORS + Rate Limits"| Backend
```

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React 18, Vite 6, TypeScript 5.6, Tailwind CSS 3, React Router 6, TanStack Query 5, Axios, Recharts, Lucide React |
| Backend | Python 3.11, FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2, Alembic (`0001`–`0008`), HTTPX, feedparser, psycopg v3 |
| Database | PostgreSQL `18.7` (Neon Free), pgvector `0.8.7` (`vector(768)` + HNSW index `ix_document_chunks_embedding_hnsw`) |
| AI / RAG | Google Gemini Developer API (`gemini-3.5-flash-lite` generation, `gemini-embedding-001` 768-dim embeddings), SQL Okapi BM25, Adaptive Weighted RRF |
| Data Sources | SEBI, RBI, Federal Reserve, SEC EDGAR & Press Releases, ECB, BoE, BIS, World Bank Open Data, GDELT DOC API v2, optional FRED |
| Testing & QA | Pytest (`202` tests), Ruff, MyPy (`156` files), Vitest (`9` tests), Testing Library, ESLint |
| Hosting & CI | Vercel Hobby (frontend), Render Free (backend), Neon Free (DB), GitHub Actions (`ci.yml`, `ingest.yml`, `rag-evaluation.yml`, `sentiment-benchmark.yml`) |

---

## RAG Pipeline & Reliability Engineering

1. **Ingestion & Provenance:** Validates URLs against SSRF rules, deduplicates by canonical URL and content hash, and records `metadata_only`, `snippet_only`, or `permitted_full_text` completeness.
2. **Chunking & Cloud Embeddings:** Splits text with character offsets (`chunk-v1`, `400` target tokens, `50` overlap, `500` max) and embeds via `gemini-embedding-001` (`768`-dim) with content-hash caching in `embedding_cache`.
3. **Dense & Sparse Retrieval:** Native pgvector cosine distance (`<=>`) with HNSW index paired with exact SQL Okapi BM25 (`k1=1.5`, `b=0.75`) over `bm25_terms` and `bm25_postings`.
4. **Adaptive Dynamic RRF (`rrf_dynamic_enabled=True`):** Uses deterministic intent classification (`rrf_weights.py`) to route pure semantic paraphrases to `2.0:0.5` (dense:sparse) while keeping entity, temporal, form-specific, and mixed queries at `1.0:1.0`.
5. **Multi-Company Decomposition & Reranking:** `decomposer.py` preserves explicit filing forms (`20-F`, `6-K`, `10-K`, `10-Q`, `8-K`, `S-1`, `DEF 14A`, `/A`), report qualifiers, and date/fiscal periods inside multi-company and multi-aspect subqueries. Soft recency words (`recent`, `latest`) boost ranking rather than imposing hard SQL cutoffs; explicit calendar ranges remain enforced.
6. **Evidence Selection, Corroboration & Contradictions:** Balances publisher diversity, preserves company coverage and conflicting numeric claims, and tracks independent vs. syndicated sources.
7. **Abstention & Hallucination Prevention:** Pre-LLM sufficiency gating (`sufficiency.py`) rejects prompt injections, missing temporal windows, missing named entities (accent-folded; strict `0.92` override for all-caps acronyms and CamelCase brands), and metadata-only metric traps (financial & workforce metrics such as `loan loss provision`, `attrition rate`, `net profit`, `headcount`, `CET1 ratio`). When triggered, generation is skipped (`0` LLM tokens).
8. **Citation & Claim Verification:** Validates every `document_id`, `chunk_id`, HTTP(S) URL, publisher, and completeness tag against PostgreSQL; flags unknown references and ungrounded numbers.
9. **Safe Evaluation Lifecycle:** Retention cleanup (`cleanup_expired_data.py`) defers deletions while an active `rag_eval_runs` lock is held, and `rag_eval_worker.py` logs `corpus_drift_detected` on resume.

> FinNews does **not** use a neural/cross-encoder reranker, streaming token responses, Ollama, or local LLM inference.

---

## Phase 20–25 Benchmark Progression

All metrics below are **real-world, non-synthetic** measurements persisted in Neon PostgreSQL (`rag_eval_runs` / `rag_eval_metrics`) over live official SEC, RBI, SEBI, Fed, ECB, BoE, and BIS documents.

| Phase | Neon Run | Corpus Docs | Queries (Ans / Traps) | `hybrid_rrf` `nDCG@10` | `reranked` `nDCG@10` | `adaptive_dynamic` `nDCG@10` | Gate TP/TN/FP/FN | Citation Valid | Faithfulness | Cost |
| --- | ---: | ---: | --- | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Phase 20 | `2` | 25 | 36 (23 / 13) | 0.9369 | 0.8675 | — | 3 / 22 / 1 / 10 | 254 / 254 | 0.9586 | ₹0 |
| Phase 21 | `4` | 25 | 36 (23 / 13) | 0.9369 | 0.9161 | — | 13 / 23 / 0 / 0 | 254 / 254 | 1.0000 | ₹0 |
| Phase 22 | `5` | 182 | 84 (60 / 24) | 0.8923 | 0.8887 | — | 19 / 56 / 0 / 5 | 657 / 657 | 0.9531 | ₹0 |
| Phase 23 | `6` | 194 | 112 (76 / 36) | 0.9162 | 0.9054 | — | 35 / 75 / 1 / 1 | 856 / 856 | 0.9878 | ₹0 |
| Phase 24 | `7` | 200 | 122 (82 / 40) | 0.9188 | 0.9103 | **0.9322** | 37 / 81 / 1 / 3 | 948 / 948 | 0.9952 | ₹0 |
| **Phase 25** | **`8`** | **200** | **133 (87 / 46)** | **0.9213** | **0.9245** | **0.9309** | **44 / 87 / 0 / 2** | **1,034 / 1,034** | **0.9910** | **₹0** |

*Note: Phase 20–21 (`n=36`, `25` docs) and Phases 22–25 (`n=84→133`, `182→200` docs) are benchmarked across expanding real corpora; direct deltas are strictly paired within runs.*

### Final Phase 25 Highlights (Run `8`, `finnews-live-200-v5`)
- **Retrieval (`n=87`):** `adaptive_dynamic` led overall (`nDCG@10=0.9309`, `MRR@10=0.9706`, `R@10=0.9439`, `+0.0582` on `semantic_paraphrase` with zero drop on any category); `hybrid_rrf_reranked` (`0.9245`) beat `hybrid_rrf` (`0.9213`) for the first time across Phases 20–25; `hybrid_rrf` vs `sparse_bm25` was statistically significant (`ΔnDCG@10=+0.0514`, `p_holm=0.0176`).
- **Multi-Company Fix (`cmp-adr-20f`):** `hybrid_rrf_reranked` rose from **`0.1310` → `0.9419`** (`+0.8109`, `R@10=1.0`, `MRR=1.0`).
- **Abstention & Grounding:** Pre-LLM gate achieved **`95.65%` recall (`44/46`)**, **`100.0%` precision (`44/44`)**, and **`0/87` false positives** (`seen=12/12`, `unseen=12/12`, `v3_unseen=11/12`, `v4_unseen=4/4`, frozen `v5_unseen=5/6`). Both remaining gate FNs (`v3-abs-01`, `v5-abs-01`) were honestly refused by the LLM (`faithfulness=1.0`).
- **Judge Methodology:** `89/89` scored answers using a single-family Gemini free-tier judge (`faithfulness=0.9910`, `relevance=0.9966`, `completeness=0.9764`, zero scores `< 0.8`); treat judge scores as single-family automated checks rather than independent human evaluation.
- **Corpus Drift Integrity:** `corpus_drift_detected = false` (`31e58f2d399449e3`).

---

## Financial Data Sources

The 23-source catalog is defined in [source_catalog.py](backend/app/ingestion/source_catalog.py) and exposed at `GET /api/v1/sources/catalog`.

- **Enabled (`13`):** SEBI RSS, RBI Press Releases/Notifications/Speeches RSS, Federal Reserve RSS, SEC Press Releases RSS, ECB RSS, Bank of England RSS, BIS Press Releases/Speeches RDF, **SEC EDGAR** (`10-K`, `10-Q`, `8-K`, `20-F`, `6-K`), **World Bank Open Data** (`CC BY 4.0`), and **GDELT DOC API v2**.
- **Optional (`1`):** `FRED` (activates when `FRED_API_KEY` is configured).
- **Disabled (`9`):** `PIB Ministry of Finance` (`HTTP 403`), `NSE India` (`ReadTimeout`), `Ministry of Finance India` (no public RSS), plus license-restricted commercial outlets (`Business Standard`, `Mint`, `Economic Times`, `CNBC`, `Bloomberg`, `Reuters`).

---

## Local Installation

### Prerequisites
- Python `3.11+`
- Node.js `20+` and `npm`
- PostgreSQL with `pgvector` (free [Neon](https://neon.tech) branch or Docker via `infra/docker-compose.yml`)
- Optional: Google Gemini API key (free tier via Google AI Studio)

### Backend (Windows PowerShell)

```powershell
git clone https://github.com/Yanshuptl18/FinNews.git
cd FinNews
Copy-Item .env.example .env
# Edit .env with DATABASE_URL, SEC_EDGAR_USER_AGENT, and optional GEMINI_API_KEY

cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/docs`.

### Frontend (Windows PowerShell)

```powershell
cd frontend
npm install
# Optional: $env:VITE_API_BASE_URL="http://localhost:8000"
npm run dev
```

Open `http://localhost:5173`. No login screen is required.

### Common CLI Commands (from `backend/`)

```powershell
python -m app.jobs.run_pipeline --source rss,sec_edgar --max-records 5 --dry-run --json
python -m app.jobs.cleanup_expired_data --dry-run --json
```

---

## Environment Variables

Copy [`.env.example`](.env.example). **Never commit `.env` or API keys.** Only variables prefixed with `VITE_` are exposed to the browser and must never contain secrets.

| Variable | Scope | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Backend / Actions | PostgreSQL connection string (`postgresql+psycopg://...`) |
| `CORS_ORIGINS` | Backend | Comma-separated allowed browser origins |
| `SEC_EDGAR_USER_AGENT` | Backend / Actions | Descriptive User-Agent with contact email (SEC fair-access policy) |
| `GEMINI_API_KEY` | Backend / Actions | Optional; enables `gemini-embedding-001` and `gemini-3.5-flash-lite` free tier |
| `FRED_API_KEY` | Backend / Actions | Optional; enables the FRED macroeconomic connector |
| `RRF_DYNAMIC_ENABLED` | Backend | Defaults to `true` (code default); enables intent-aware adaptive RRF (`2.0:0.5` / `1.0:1.0`) |
| `SEC_EDGAR_FORM_TYPES` | Backend / Actions | Defaults to `10-K,10-Q,8-K,20-F,6-K` in code (see `.env.example` note in Limitations) |
| `GITHUB_DISPATCH_TOKEN` | Backend | Optional fine-grained token (`actions:write`) for remote manual-refresh dispatch |
| `MANUAL_REFRESH_GLOBAL_LIMIT_PER_HOUR` | Backend | Shared rolling-hour cap across visitors (default `5`) |
| `RETENTION_NEWS_DAYS` / `RETENTION_SEC_DAYS` | Backend / Actions | Retention windows (`90` / `730` days) |
| `VITE_API_BASE_URL` | Frontend (public) | FastAPI origin (e.g. `https://finnews-h33t.onrender.com`) |

---

## API Overview

**70 live public OpenAPI paths** (no login/JWT). See [`/docs`](https://finnews-h33t.onrender.com/docs) and [API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md).

| Group | Example Endpoints | Purpose |
| --- | --- | --- |
| Health | `GET /api/v1/health/live`, `/ready`, `/health` | Liveness, DB readiness, and version status |
| Sources & Lifecycle | `GET /api/v1/sources`, `/catalog`, `/pipeline-status`, `/storage-status`, `POST /refresh` | Provider health, catalog, DB usage, and `5/hr` manual refresh |
| News & Macro | `GET /api/v1/news`, `/news/{id}`, `/economics/series` | Documents with provenance and economic series |
| Intelligence | `GET /api/v1/companies`, `/events`, `/sentiment/overview` | Entities, clustered events, and sentiment summaries |
| Retrieval & RAG | `POST /api/v1/retrieval/dense`, `/sparse`, `/hybrid`, `/api/v1/rag/retrieve` | pgvector, Okapi BM25, adaptive RRF, and evidence pipeline |
| Assistant & Research | `GET /api/v1/assistant/status`, `POST /api/v1/assistant/answer`, `/api/v1/research/*` | Grounded Gemini answers, profiles, comparisons, and reports |
| Benchmarks | `GET /api/v1/rag-eval/*`, `/api/v1/sentiment-benchmark/*` | Read/export endpoints powering `/rag-benchmark` and `/benchmark` |

---

## Testing & Verification

```powershell
# Backend (from repository root)
backend\.venv\Scripts\python.exe -m ruff check backend tests
backend\.venv\Scripts\python.exe -m mypy --config-file pyproject.toml backend\app
backend\.venv\Scripts\python.exe -m pytest -q

# Frontend
cd frontend
npm run typecheck
npm run lint
npm test -- --run
npm run build
```

Final release audit results (`2026-12-31`, commit `9d88b23`):
- **Backend:** Ruff `0` errors, MyPy `0` issues (`156` source files), Pytest **`202/202` passed** (`46.10s`).
- **Frontend:** TypeScript `0` errors, ESLint `0` errors, Vitest **`9/9` passed**, Vite build succeeded (`5.97s`, entry JS `43.63 kB`).
- **Live Services:** Render (`dep-dcr3io8m7kps73aq42tg`, `9d88b23`, `live`) and Vercel (`dpl_FRGf3GVw4SFiM45Y8rqfii2MVTNL`, `9d88b23`, `READY`) verified `HTTP 200`; Neon `neondb` verified (`30` tables, `21 MB`, Alembic `0008_phase21_abstention_source`).

---

## Deployment & Automation

- **Vercel Hobby** (`frontend/`, `frontend/vercel.json`) — serves the React SPA (`VITE_API_BASE_URL=https://finnews-h33t.onrender.com`).
- **Render Free** (`backend/`, `render.yaml`) — runs `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- **Neon Free** (`neondb`, PostgreSQL `18.7`, `pgvector 0.8.7`) — `30` tables, `21 MB` used.
- **GitHub Actions:** `ci.yml` (CI checks), `ingest.yml` (daily `02:30 UTC` ingestion + retention cleanup, weekly Mon `03:00 UTC` World Bank macro refresh), `rag-evaluation.yml` (manual cloud RAG benchmark worker), `sentiment-benchmark.yml` (manual cloud sentiment benchmark worker).

GitHub Actions secrets (names only): `DATABASE_URL`, `SEC_EDGAR_USER_AGENT`, `GEMINI_API_KEY` (optional: `FRED_API_KEY`).

---

## Cost & Free-Tier Limits

FinNews runs at **₹0.00/month** across free tiers (which carry real limits and may change over time):
- **Render Free:** Sleeps after ~15 min idle (~50–60 s cold start); `512 MB` RAM; in-memory counters reset on restart.
- **Neon Free:** Storage cap applies per branch (`21 MB` currently used); scales to zero when idle.
- **Gemini Free Tier:** Subject to RPM/TPM/RPD caps; `paid_fallback_enabled` is verified `false`.
- **GitHub Actions (private repo) & Vercel Hobby:** Free monthly runner minutes and personal/non-commercial hosting limits apply.

---

## Known Limitations

- **Metadata-only SEC filings:** Full filing text (financial tables, footnotes) is not ingested under the ₹0 storage budget; numeric filing questions are abstained rather than fabricated.
- **3-letter ticker gap (`v3-abs-01`):** `_PROPER_NOUN_TOKEN_RE` requires `4+` characters, so 3-letter tickers like `TCS` rely on LLM refusal rather than pre-LLM gating (`faithfulness=1.0` in Run `8`).
- **Metadata-only phrase edge case (`v5-abs-01`):** Queries for financial terms absent from metadata titles (e.g., `"gross margin"`) can slip pre-LLM if a snippet doc enters top-`k`; Run `8` still refused cleanly (`llm_abstained`, `faithfulness=1.0`).
- **Multi-company 10-Q ranking (`cmp-bigtech-10q`):** Scored `0.7502` on `hybrid_rrf_reranked` vs `1.0000` on `hybrid_rrf` (`R@10=0.60`, `sufficient`).
- **Single-family LLM judge:** Automated RAG judge scores come from Gemini free tier (`single-family`); manual spot-auditing is recommended for external citations.
- **Best-effort manual refresh:** Without `GITHUB_DISPATCH_TOKEN`, manual refresh triggers run in a Render background thread with stale-lock recovery.
- **`.env.example` documentation note:** `.env.example` still lists `SEC_EDGAR_FORM_TYPES=10-K,10-Q,8-K` and omits `RRF_DYNAMIC_ENABLED`; code defaults are `10-K,10-Q,8-K,20-F,6-K` and `true`.
- **Deferred frontend major upgrade & formatting:** `react-router-dom` v6→v7 major upgrade is deferred; no explicit `LICENSE` file is included yet.
- **Historical `ruff format` style note:** `ruff check` passes with `0` errors; code is frozen without cosmetic reformatting.

---

## Documentation

- [FINNEWS_FINAL_PROJECT_CLOSURE_REPORT.md](docs/FINNEWS_FINAL_PROJECT_CLOSURE_REPORT.md) — **Final closure report, audit & release decision**
- [PHASE_25_RETRIEVAL_AND_ABSTENTION_REPORT.md](docs/PHASE_25_RETRIEVAL_AND_ABSTENTION_REPORT.md) — Phase 25 final RAG benchmark (`Run 8`)
- [PHASE_24_ADAPTIVE_RETRIEVAL_REPORT.md](docs/PHASE_24_ADAPTIVE_RETRIEVAL_REPORT.md) — Adaptive dynamic RRF & soft recency (`Run 7`)
- [PHASE_23_OPTIMIZATION_REPORT.md](docs/PHASE_23_OPTIMIZATION_REPORT.md) — SEC `20-F`/`6-K` & strict temporal checks (`Run 6`)
- [PHASE_22_BENCHMARK_REPORT.md](docs/PHASE_22_BENCHMARK_REPORT.md) — 182-doc real-world benchmark (`Run 5`)
- [PHASE_21_OPTIMIZATION_REPORT.md](docs/PHASE_21_OPTIMIZATION_REPORT.md) — Reranker & abstention optimization (`Run 4`)
- [PHASE_20_RAG_EVALUATION_REPORT.md](docs/PHASE_20_RAG_EVALUATION_REPORT.md) — Initial live RAG evaluation framework (`Run 2`)
- [PHASE_19_FINAL_MODEL_SELECTION.md](docs/PHASE_19_FINAL_MODEL_SELECTION.md) — Cloud sentiment benchmark conclusions
- [API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) · [ARCHITECTURE.md](docs/ARCHITECTURE.md) · [DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) · [DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) · [TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md)
