<div align="center">

# FinNews

**Global financial news intelligence and cited research platform.**

Collects official central bank, regulatory, SEC, and macroeconomic updates into one searchable knowledge base, then answers questions strictly from stored evidence using hybrid search and Google Gemini.

<br />

[![CI](https://github.com/Yanshuptl18/FinNews/actions/workflows/ci.yml/badge.svg?style=flat-square)](https://github.com/Yanshuptl18/FinNews/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-336791?style=flat-square&logo=postgresql&logoColor=white)
![Gemini](https://img.shields.io/badge/Google-Gemini_API-4285F4?style=flat-square&logo=google&logoColor=white)

<br />

[Live App](https://finnews-blond.vercel.app) | [API Docs](https://finnews-h33t.onrender.com/docs) | [RAG Dashboard](https://finnews-blond.vercel.app/rag-benchmark) | [Sentiment Dashboard](https://finnews-blond.vercel.app/benchmark) | [Documentation](docs/ARCHITECTURE.md)

</div>

---

## Overview

Financial updates are scattered across central bank feeds, securities regulators, corporate filings, and economic APIs. FinNews gathers those public records into one place, connects mentions to companies and events, and answers research questions strictly from cited sources.

If the database lacks enough evidence, or if a free Gemini quota runs out, the assistant steps back and abstains instead of guessing.

> **Note:** FinNews is an informational research tool, not financial advice. The backend runs on Render Free, so the first request after about 15 minutes of inactivity can take 50 to 60 seconds to wake up.

---

## Key Features

- **Official public sources:** Pulls 15 RSS feeds from SEBI, RBI, the Federal Reserve, SEC, ECB, Bank of England, and BIS, plus SEC EDGAR filings (`10-K`, `10-Q`, `8-K`, `20-F`, `6-K`), World Bank macro series, GDELT news discovery, and optional FRED data.
- **Structured intelligence:** Links mentions to canonical companies (using SEC CIK identifiers), groups related stories into events, runs sentiment analysis, and stores missing macro values as `null`.
- **Hybrid search:** Combines `pgvector` cosine similarity with an exact SQL Okapi BM25 index using intent-aware Reciprocal Rank Fusion (RRF) and deterministic reranking.
- **Multi-company filing search:** Keeps explicit form names (`20-F`, `6-K`, `10-K`, `10-Q`, `8-K`, `S-1`, `DEF 14A`) and dates attached to each subquery during company comparisons.
- **Grounded answers and abstention:** Blocks prompt injections, uncovered date windows, missing entities, and metadata-only metric questions before calling Gemini, then checks every citation against PostgreSQL.
- **Public workspace:** Browse news, companies, events, macro charts, side-by-side comparisons, findings, and saved JSON reports without creating an account. Watchlists stay in browser `localStorage`.
- **Cloud-only free-tier AI:** Runs without Ollama or local LLM servers. Uses the Gemini Developer API free tier with paid fallback turned off and a global `5/hour` cap on manual refreshes.

---

## Technology Stack

| Layer | Tools |
| --- | --- |
| **Frontend** | React 18, Vite 6, TypeScript 5.6, Tailwind CSS 3, React Router 6, TanStack Query 5, Axios, Recharts |
| **Backend** | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, HTTPX, feedparser, psycopg v3 |
| **Database** | Neon PostgreSQL 18.7, `pgvector` 0.8.7 (`vector(768)` HNSW index and SQL BM25 tables) |
| **AI and Search** | Google Gemini API (`gemini-3.5-flash-lite`, `gemini-embedding-001`), Okapi BM25, Adaptive RRF |
| **Testing and CI** | Pytest, Ruff, MyPy, Vitest, Testing Library, ESLint |
| **Deployment** | Vercel Hobby, Render Free, Neon Free, GitHub Actions |

---

## Architecture

```mermaid
flowchart TB
    subgraph Client["Browser"]
        User["Public User (No Login)"]
        LS["localStorage (Watchlist and Theme)"]
    end

    subgraph Web["Hosted Application"]
        FE["React + Vite SPA (Vercel Hobby)"]
        BE["FastAPI API (Render Free)"]
        RAG["RAG Engine (Dense + BM25 + Adaptive RRF + Rerank)"]
    end

    subgraph Data["Storage and Cloud AI"]
        DB[("Neon PostgreSQL 18.7 + pgvector")]
        Gemini["Google Gemini API (Free Tier)"]
    end

    subgraph Jobs["Background Automation"]
        GHA["GitHub Actions (Ingestion and Evals)"]
        Sources["SEBI, RBI, Fed, SEC, ECB, BoE, BIS, EDGAR, World Bank, GDELT"]
    end

    User -->|HTTPS| FE
    User --- LS
    FE -->|REST /api/v1| BE
    BE --> RAG
    RAG -->|SQL and Vector Search| DB
    RAG -->|Grounded Synthesis| Gemini
    Gemini -->|Cited Answer or Abstention| BE
    GHA -->|Fetch Public Feeds| Sources
    GHA -->|Normalize, Index, Evaluate| DB
```

---

## How It Works

1. **Collect:** GitHub Actions fetches official feeds daily (`02:30 UTC`) and World Bank macro data weekly (`Mon 03:00 UTC`), skipping duplicates and recording source provenance.
2. **Process:** New items are matched to companies, labeled with sentiment, and clustered into events.
3. **Index:** Eligible text is chunked, written to SQL BM25 tables, and embedded into 768-dimensional vectors with content-hash caching.
4. **Search and answer:** User queries pass through hybrid search, reranking, and abstention checks before calling Gemini for a cited answer.
5. **Maintain:** Cleanup removes old news (`90d`), old SEC filings (`730d`), unreferenced events (`180d`), and old logs (`30d`), while keeping companies, macro history, and research reports. It pauses automatically while an evaluation run is active.

---

## RAG Pipeline

| Step | Role |
| --- | --- |
| **1. Query Analysis** | Reads intent, companies, tickers, filing forms, and dates. Words like `recent` boost newer items without dropping older relevant filings. |
| **2. Hybrid Retrieval** | Runs `pgvector` HNSW cosine search and exact SQL Okapi BM25 side by side, falling back to BM25 if embeddings are unavailable. |
| **3. Adaptive RRF** | Uses `2.0:0.5` (dense:sparse) weights for pure semantic paraphrases and `1.0:1.0` for entity, temporal, form-specific, and mixed queries. |
| **4. Reranking** | Keeps filing forms and dates during multi-company splits, then reranks with source diversity and syndication checks. |
| **5. Abstention Gate** | Stops prompt injections, missing date ranges, missing entities, and metadata-only metric questions before calling Gemini (`0` tokens spent). |
| **6. Verification** | Calls `gemini-3.5-flash-lite` on sufficient evidence, checks every citation in PostgreSQL, and flags unsupported numbers. |

---

## Project Structure

```text
FinNews/
|-- .github/workflows/       # CI, scheduled ingestion, RAG and sentiment jobs
|-- backend/
|   |-- alembic/             # PostgreSQL + pgvector schema migrations
|   |-- app/
|   |   |-- api/             # FastAPI router and 70 public REST endpoints
|   |   |-- core/            # Settings, logging, rate limits, SSRF checks
|   |   |-- db/ and models/  # SQLAlchemy 2 ORM and session handling
|   |   |-- ingestion/       # Source connectors, dedup, catalog, refresh lock
|   |   |-- intelligence/    # Companies, entities, events, sentiment
|   |   |-- jobs/            # CLI runners for ingestion, indexing, cleanup
|   |   |-- knowledge/       # Chunking, embeddings, BM25, hybrid search
|   |   |-- llm/             # Gemini client, quota tracker, cache, verifier
|   |   |-- rag/             # Decomposition, adaptive RRF, rerank, citations
|   |   `-- research/        # Profiles, comparisons, macro, JSON reports
|   `-- evaluation/          # RAG and sentiment benchmark scripts and datasets
|-- frontend/
|   `-- src/
|       |-- components/      # Shared UI, charts, dashboard, research views
|       |-- hooks/           # Theme and localStorage watchlist hooks
|       |-- pages/           # Overview, News, Companies, Assistant, Benchmarks
|       `-- services/        # Typed API clients
|-- docs/                    # Architecture, DB, API, deployment, testing, eval
|-- infra/                   # Optional local PostgreSQL + pgvector Docker setup
|-- tests/                   # Backend unit and integration tests
|-- .env.example             # Environment variable template
`-- render.yaml              # Render Free backend blueprint
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 20+ and `npm`
- PostgreSQL with `pgvector` (a free [Neon](https://neon.tech) branch or Docker via `infra/docker-compose.yml`)
- Optional: a free Gemini API key from Google AI Studio

### 1. Clone and configure

```powershell
git clone https://github.com/Yanshuptl18/FinNews.git
cd FinNews
Copy-Item .env.example .env
# Edit .env with DATABASE_URL, SEC_EDGAR_USER_AGENT, and optional GEMINI_API_KEY
```

### 2. Start the backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

OpenAPI docs run at `http://localhost:8000/docs`.

### 3. Start the frontend

In a second terminal from the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` requests to `http://127.0.0.1:8000` in development.

### 4. Useful commands

```powershell
# Preview ingestion without writing to the database (from backend/)
python -m app.jobs.run_pipeline --source rss,sec_edgar --max-records 5 --dry-run --json

# Backend checks (from repository root)
backend\.venv\Scripts\python.exe -m ruff check backend tests
backend\.venv\Scripts\python.exe -m mypy --config-file pyproject.toml backend\app
backend\.venv\Scripts\python.exe -m pytest -q

# Frontend checks (from frontend/)
npm run typecheck
npm run lint
npm test -- --run
npm run build
```

### Key Environment Variables

Never commit `.env` or API keys. Only `VITE_` variables are exposed to the browser.

| Variable | Scope | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Backend, Actions | PostgreSQL connection URL (`postgresql+psycopg://...`) |
| `CORS_ORIGINS` | Backend | Comma-separated allowed browser origins |
| `SEC_EDGAR_USER_AGENT` | Backend, Actions | Descriptive User-Agent with contact email required by SEC |
| `GEMINI_API_KEY` | Backend, Actions | Optional; enables embeddings and grounded Gemini answers |
| `FRED_API_KEY` | Backend, Actions | Optional; enables FRED macroeconomic series |
| `GITHUB_DISPATCH_TOKEN` | Backend | Optional token (`actions:write`) for remote refresh dispatch |
| `RRF_DYNAMIC_ENABLED` | Backend | Enables adaptive RRF (defaults to `true` in code) |
| `SEC_EDGAR_FORM_TYPES` | Backend, Actions | Forms to fetch (`10-K,10-Q,8-K,20-F,6-K` by default in code) |
| `MANUAL_REFRESH_GLOBAL_LIMIT_PER_HOUR` | Backend | Global hourly cap for manual refresh triggers (default `5`) |
| `VITE_API_BASE_URL` | Frontend (public) | FastAPI origin, e.g. `https://finnews-h33t.onrender.com` |

---

## Deployment

| Component | Platform | Configuration |
| --- | --- | --- |
| **Frontend** | Vercel Hobby | `frontend/`, SPA rewrites in `frontend/vercel.json` |
| **Backend** | Render Free | `backend/`, `render.yaml` (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`) |
| **Database** | Neon Free | PostgreSQL 18.7 with `pgvector` 0.8.7 (`30` tables, `21 MB` used) |
| **Automation** | GitHub Actions | `ci.yml`, `ingest.yml`, `rag-evaluation.yml`, `sentiment-benchmark.yml` |

FinNews targets zero monthly cost using available free tiers with `paid_fallback_enabled` kept `false`. Free tiers have real quotas, RAM limits (`512 MB` on Render Free), and cold starts, and providers may change their terms over time.

---

## Final Evaluation Results

Measured on GitHub Actions workers against real data at zero cost. Full tables and statistical tests live in [docs/EVALUATION.md](docs/EVALUATION.md).

### RAG Pipeline (`200` live official documents, `133` queries)

| Metric | Result |
| --- | --- |
| Adaptive dynamic RRF (`nDCG@10` / `MRR@10` / `Recall@10`) | `0.9309` / `0.9706` / `0.9439` |
| Full pipeline (`hybrid_rrf_reranked` `nDCG@10`) | `0.9245` (vs. static `hybrid_rrf` `0.9213`, `sparse_bm25` `0.8700`) |
| Multi-company Form `20-F` query (`cmp-adr-20f`) | `0.9419` `nDCG@10`, `1.0000` `Recall@10`, `1.0000` `MRR@10` |
| Pre-LLM abstention gate | `95.65%` recall (`44/46`), `100.0%` precision, `0/87` false positives |
| Valid database-verified citations | `1,034 / 1,034` (`100.0%`) |
| Automated Gemini judge (`89` answers) | Faithfulness `0.9910`, Relevance `0.9966`, Completeness `0.9764` |

### Cloud Sentiment Benchmark (`450` balanced examples, held-out `n = 69`)

| Model | Full 450 Macro F1 | Held-Out Macro F1 |
| --- | ---: | ---: |
| `gemini-3.5-flash-lite` | `0.8755` | `0.8990` |
| `ProsusAI/finbert` | `0.6924` | `0.6157` |
| `finnews-lexicon-v1` (current default) | `0.5163` | `0.4955` |

### Automated Checks

Ruff `0` errors | MyPy `0` issues (`156` files) | Pytest `202/202` passed | TypeScript and ESLint `0` errors | Vitest `9/9` passed | Vite build passed.

---

## Known Limitations

- SEC filings are stored as `metadata_only` to stay within free storage limits; exact numeric questions about filing tables are abstained rather than guessed.
- Three-letter tickers (such as `TCS`) and metric phrases absent from metadata titles (such as `"gross margin"`) can skip the pre-LLM gate when a snippet enters top results. Gemini still refused both cleanly during evaluation.
- Automated RAG faithfulness scores come from a single model family (Gemini free tier), not human reviewers.
- Without `GITHUB_DISPATCH_TOKEN`, the public refresh button runs in a Render background thread with stale-lock recovery.
- `.env.example` still lists `SEC_EDGAR_FORM_TYPES=10-K,10-Q,8-K` and omits `RRF_DYNAMIC_ENABLED` (code defaults are `10-K,10-Q,8-K,20-F,6-K` and `true`).
- `react-router-dom` stays on v6 because v7 is a breaking major upgrade.

---

## License

This repository does not currently include a `LICENSE` file. Contact the repository owner before redistributing or reusing the code.

---

<div align="center">

[Live App](https://finnews-blond.vercel.app) | [Architecture](docs/ARCHITECTURE.md) | [Database](docs/DATABASE_DESIGN.md) | [API Docs](docs/API_DOCUMENTATION.md) | [Deployment](docs/DEPLOYMENT_GUIDE.md) | [Testing](docs/TESTING_STRATEGY.md) | [Evaluation](docs/EVALUATION.md) | [Local Docker](infra/README.md)

</div>
