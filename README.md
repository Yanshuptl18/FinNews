# FinNews

Financial news intelligence and research platform built with FastAPI, React, PostgreSQL (`pgvector`), and Google Gemini. It pulls updates from official regulators, central banks, SEC filings, and macroeconomic agencies, indexes them for hybrid search, and answers questions with verified citations or abstains when the data is not there.

[![CI](https://github.com/Yanshuptl18/FinNews/actions/workflows/ci.yml/badge.svg)](https://github.com/Yanshuptl18/FinNews/actions/workflows/ci.yml)

**Live app:** https://finnews-blond.vercel.app | **API docs:** https://finnews-h33t.onrender.com/docs | **RAG dashboard:** https://finnews-blond.vercel.app/rag-benchmark | **Sentiment dashboard:** https://finnews-blond.vercel.app/benchmark

*Informational research tool only, not financial advice. The backend runs on Render Free, so the first request after about 15 minutes of inactivity can take 50 to 60 seconds to wake up.*

---

## What FinNews Does

Financial updates are spread across central bank feeds, securities regulators, corporate filing systems, and economic APIs. FinNews collects those public records into one searchable database, links mentions to companies and events, and lets you ask questions strictly grounded in stored documents.

If the database lacks enough evidence to answer a question, or if a free Gemini quota runs out, the assistant returns an honest abstention instead of guessing.

## Key Features

- **Public data ingestion:** Pulls official feeds from SEBI, RBI, the Federal Reserve, SEC press releases and litigation releases, ECB, Bank of England, and BIS, plus SEC EDGAR filings (`10-K`, `10-Q`, `8-K`, `20-F`, `6-K`), World Bank macro indicators, GDELT news discovery, and optional FRED data.
- **Entity and event processing:** Maps mentions to canonical companies (using SEC CIK identifiers), classifies and clusters financial events, runs sentiment analysis, and keeps missing macro observations as `null` instead of zero.
- **Hybrid RAG search:** Combines `pgvector` cosine similarity with an exact SQL Okapi BM25 inverted index using intent-aware Reciprocal Rank Fusion (RRF) and deterministic reranking.
- **Multi-company filing queries:** Keeps explicit form codes (`20-F`, `6-K`, `10-K`, `10-Q`, `8-K`, `S-1`, `DEF 14A`) and period terms inside subqueries when comparing multiple companies.
- **Abstention and citation checks:** Filters out prompt injections, missing date windows, missing named entities, and metadata-only metric questions before calling Gemini. Every citation returned by the assistant is checked against PostgreSQL.
- **Research workspace:** Browse news, companies, events, macro series, side-by-side company comparisons, risk and opportunity findings, and saved JSON reports. Watchlists stay in browser `localStorage`.
- **No login and cloud-only AI:** Anyone can open the app without creating an account. There is no Ollama or local LLM setup; generation and embeddings use the Gemini API free tier with paid fallback turned off.
- **Rate-limited public refresh:** Visitors can trigger a bounded update from the UI, guarded by a global database lock capped at 5 requests per hour.

## Tech Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React 18, Vite 6, TypeScript 5.6, Tailwind CSS 3, React Router 6, TanStack Query 5, Axios, Recharts |
| Backend | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, HTTPX, feedparser, psycopg v3 |
| Database | Neon PostgreSQL 18.7 with `pgvector` 0.8.7 (`vector(768)` HNSW index and SQL BM25 tables) |
| AI and Search | Google Gemini API (`gemini-3.5-flash-lite`, `gemini-embedding-001`), Okapi BM25, Adaptive RRF |
| Testing and CI | Pytest, Ruff, MyPy, Vitest, Testing Library, ESLint |
| Hosting and Jobs | Vercel Hobby (frontend), Render Free (backend), Neon Free (database), GitHub Actions |

## System Architecture

```mermaid
flowchart LR
    User["User / Browser"] -->|HTTPS| Frontend["React + Vite Frontend (Vercel)"]
    Frontend -->|REST /api/v1| Backend["FastAPI Backend (Render)"]
    Backend --> RAG["RAG Pipeline (Dense + BM25 + Adaptive RRF + Rerank)"]
    RAG -->|SQL and Vector Search| DB[("Neon PostgreSQL 18.7 + pgvector")]
    RAG -->|Grounded Synthesis| Gemini["Google Gemini API (Free Tier)"]
    Gemini -->|Cited Answer or Abstention| Backend

    Actions["GitHub Actions (Ingestion and Benchmarks)"] -->|Fetch Public Feeds| Sources["SEBI, RBI, Fed, SEC, ECB, BoE, BIS, EDGAR, World Bank, GDELT"]
    Actions -->|Normalize, Index, Evaluate| DB
    User ---|Watchlist and Theme| Storage["Browser localStorage"]
```

## How It Works

1. **Collect:** GitHub Actions runs scheduled ingestion daily (`02:30 UTC`) and refreshes World Bank macro data weekly (`Mon 03:00 UTC`), skipping duplicates and recording source provenance.
2. **Process:** Incoming records are matched to companies, tagged with sentiment, and grouped into event clusters.
3. **Index:** Eligible text is split into chunks, indexed into SQL BM25 tables, and embedded into 768-dimensional vectors with content-hash caching.
4. **Research:** Users browse feeds, company profiles, comparisons, and macro charts, or ask questions in the assistant.
5. **Maintain:** Retention cleanup removes old news (`90d`), old SEC filings (`730d`), unreferenced events (`180d`), and old logs (`30d`), while keeping companies, macro history, and research reports. Cleanup defers automatically if an evaluation run is active.

## RAG Pipeline

The assistant processes each query in a clear sequence so weak matches never trigger fabricated answers:

1. **Query analysis:** Detects intent, companies, tickers, filing forms, and date constraints. Soft words like `recent` boost newer items instead of dropping older relevant filings; explicit date ranges stay strictly filtered.
2. **Hybrid retrieval:** Runs `pgvector` HNSW cosine search alongside SQL Okapi BM25 (`bm25_terms` and `bm25_postings`). If embeddings are unavailable, it falls back transparently to BM25.
3. **Adaptive RRF fusion:** Uses `2.0:0.5` (dense:sparse) weights for pure semantic paraphrases and keeps `1.0:1.0` for entity, temporal, filing-form, and mixed queries.
4. **Decomposition and reranking:** Splits multi-company comparisons while keeping filing forms and dates attached, then reranks with diversity and syndication checks.
5. **Pre-LLM abstention gate:** Rejects prompt injections, uncovered date windows, missing named entities, and metadata-only metric questions (for example, asking for an exact ratio when only filing metadata is stored). Skipped calls use zero generation tokens.
6. **Answer and citation check:** Sends sufficient evidence to `gemini-3.5-flash-lite`, validates every citation against PostgreSQL, and flags unsupported numeric claims.

## Project Structure

```text
FinNews/
|-- .github/workflows/       # CI, scheduled ingestion, RAG and sentiment workers
|-- backend/
|   |-- alembic/             # PostgreSQL + pgvector migrations
|   |-- app/
|   |   |-- api/             # FastAPI router and 70 public REST endpoints
|   |   |-- core/            # Settings, logging, rate limiting, SSRF protection
|   |   |-- db/ and models/  # SQLAlchemy 2 ORM and session management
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
`-- render.yaml              # Render Free backend configuration
```

## Local Installation and Setup

### Prerequisites
- Python 3.11+
- Node.js 20+ and `npm`
- PostgreSQL with `pgvector` (a free [Neon](https://neon.tech) database or Docker using `infra/docker-compose.yml`)
- Optional: a free Google Gemini API key from Google AI Studio

### 1. Clone and configure

```powershell
git clone https://github.com/Yanshuptl18/FinNews.git
cd FinNews
Copy-Item .env.example .env
# Edit .env with your DATABASE_URL, SEC_EDGAR_USER_AGENT, and optional GEMINI_API_KEY
```

### 2. Run the backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs run at `http://localhost:8000/docs`.

### 3. Run the frontend

Open a second terminal at the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Visit `http://localhost:5173`. In development, Vite proxies `/api` requests to `http://127.0.0.1:8000`.

### 4. Useful CLI commands (from `backend/`)

```powershell
# Preview ingestion without writing to the database
python -m app.jobs.run_pipeline --source rss,sec_edgar --max-records 5 --dry-run --json

# Preview retention cleanup without deleting anything
python -m app.jobs.cleanup_expired_data --dry-run --json
```

### 5. Run tests

```powershell
# Backend (from repository root)
backend\.venv\Scripts\python.exe -m ruff check backend tests
backend\.venv\Scripts\python.exe -m mypy --config-file pyproject.toml backend\app
backend\.venv\Scripts\python.exe -m pytest -q

# Frontend (from frontend/)
npm run typecheck
npm run lint
npm test -- --run
npm run build
```

## Environment Variables

Copy `.env.example` to `.env`. Never commit `.env` or real keys. Only variables prefixed with `VITE_` are exposed to the browser.

| Variable | Where Used | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Backend, Actions | PostgreSQL connection URL (`postgresql+psycopg://...`) |
| `CORS_ORIGINS` | Backend | Comma-separated allowed browser origins |
| `SEC_EDGAR_USER_AGENT` | Backend, Actions | Descriptive User-Agent with contact email required by SEC |
| `GEMINI_API_KEY` | Backend, Actions | Optional; enables embeddings and grounded Gemini answers |
| `FRED_API_KEY` | Backend, Actions | Optional; enables the FRED macroeconomic connector |
| `GITHUB_DISPATCH_TOKEN` | Backend | Optional fine-grained token (`actions:write`) for remote refresh dispatch |
| `RRF_DYNAMIC_ENABLED` | Backend | Enables adaptive RRF (defaults to `true` in code) |
| `SEC_EDGAR_FORM_TYPES` | Backend, Actions | SEC filing forms to fetch (`10-K,10-Q,8-K,20-F,6-K` by default in code) |
| `MANUAL_REFRESH_GLOBAL_LIMIT_PER_HOUR` | Backend | Shared rolling-hour cap for public refresh triggers (default `5`) |
| `VITE_API_BASE_URL` | Frontend (public) | FastAPI origin, e.g. `https://finnews-h33t.onrender.com` |

## Deployment Details

| Service | Platform | Notes |
| --- | --- | --- |
| Frontend | Vercel Hobby | Deployed from `frontend/` with SPA rewrites in `frontend/vercel.json` |
| Backend | Render Free | Deployed from `backend/` via `render.yaml` (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`) |
| Database | Neon Free | PostgreSQL 18.7 with `pgvector` 0.8.7 (`30` tables, `21 MB` currently used) |
| Jobs and evals | GitHub Actions | `ci.yml`, `ingest.yml`, `rag-evaluation.yml`, and `sentiment-benchmark.yml` |

FinNews targets zero monthly cost using available free tiers, with `paid_fallback_enabled` kept `false`. Free tiers have real quotas, memory limits (`512 MB` on Render Free), and cold starts, and providers may change their terms over time.

## Final Evaluation Results

Both evaluations run on GitHub Actions workers against real data at zero cost. Full tables and statistical tests are in [docs/EVALUATION.md](docs/EVALUATION.md).

**RAG evaluation** (`200` live official documents, `133` real-world queries: `87` answerable, `46` traps):

| Metric | Result |
| --- | --- |
| Adaptive dynamic RRF (`nDCG@10` / `MRR@10` / `Recall@10`) | `0.9309` / `0.9706` / `0.9439` |
| Full pipeline (`hybrid_rrf_reranked` `nDCG@10`) | `0.9245` (vs. static `hybrid_rrf` `0.9213`, `sparse_bm25` `0.8700`) |
| Multi-company Form `20-F` query (`cmp-adr-20f`) | `0.9419` `nDCG@10`, `1.0000` `Recall@10`, `1.0000` `MRR@10` |
| Pre-LLM abstention gate | `95.65%` recall (`44/46`), `100.0%` precision, `0/87` false positives |
| Valid database-verified citations | `1,034 / 1,034` (`100.0%`) |
| Automated Gemini judge (`89` answers) | Faithfulness `0.9910`, Relevance `0.9966`, Completeness `0.9764` |

**Cloud sentiment benchmark** (`450` balanced labeled financial-news examples, held-out test split `n = 69`):

| Model | Full 450 Macro F1 | Held-Out Test Macro F1 |
| --- | ---: | ---: |
| `gemini-3.5-flash-lite` | `0.8755` | `0.8990` |
| `ProsusAI/finbert` | `0.6924` | `0.6157` |
| `finnews-lexicon-v1` (current default) | `0.5163` | `0.4955` |

**Code verification:** Ruff `0` errors, MyPy `0` issues (`156` files), Pytest `202/202` passed, TypeScript and ESLint `0` errors, Vitest `9/9` passed, Vite production build passed.

## Known Limitations

- SEC filings are currently stored as `metadata_only` to stay within free storage limits. Exact numeric questions about filing tables are abstained rather than guessed.
- Three-letter tickers (like `TCS`) and metric terms absent from metadata titles (like `"gross margin"`) can occasionally slip past the pre-LLM gate when a snippet appears in top results; Gemini still refused both cleanly during evaluation.
- Automated RAG faithfulness scores come from a single model family (Gemini free tier), not human annotators.
- Without `GITHUB_DISPATCH_TOKEN`, the public refresh button runs inside a Render background thread with stale-lock recovery.
- `.env.example` still lists `SEC_EDGAR_FORM_TYPES=10-K,10-Q,8-K` and omits `RRF_DYNAMIC_ENABLED` (code defaults are `10-K,10-Q,8-K,20-F,6-K` and `true`).
- `react-router-dom` stays on v6 because v7 is a breaking major upgrade.

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) - System layout and module boundaries
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) - PostgreSQL and `pgvector` schema
- [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) - Reference for all 70 public endpoints
- [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) - Render, Vercel, Neon, and GitHub Actions setup
- [docs/TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md) - Testing layers and CI checks
- [docs/EVALUATION.md](docs/EVALUATION.md) - Full RAG and sentiment benchmark results
- [infra/README.md](infra/README.md) - Optional local Docker database setup

## License

This repository does not currently include a `LICENSE` file. Contact the repository owner before redistributing or reusing the code.
