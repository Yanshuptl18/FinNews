# FinNews

**Real-Time Global Financial Intelligence & AI Research Platform**

FinNews brings together official financial news, central bank updates, regulatory releases, SEC filings, and macroeconomic data in one searchable platform. It turns those public sources into a grounded research assistant powered by hybrid Retrieval-Augmented Generation (RAG) and the Google Gemini API—built to run on free-tier infrastructure (**₹0/month target**) with no login required and no paid fallbacks.

[![CI](https://github.com/Yanshuptl18/FinNews/actions/workflows/ci.yml/badge.svg)](https://github.com/Yanshuptl18/FinNews/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![PostgreSQL + pgvector](https://img.shields.io/badge/PostgreSQL-pgvector-336791?logo=postgresql&logoColor=white)

> **Live Demo:** [finnews-blond.vercel.app](https://finnews-blond.vercel.app) · **API Docs:** [finnews-h33t.onrender.com/docs](https://finnews-h33t.onrender.com/docs) · **RAG Dashboard:** [/rag-benchmark](https://finnews-blond.vercel.app/rag-benchmark) · **Sentiment Benchmark:** [/benchmark](https://finnews-blond.vercel.app/benchmark)
>
> *Informational research tool only—not financial advice. The backend runs on Render Free, so the first request after ~15 minutes of inactivity may take 50–60 seconds to wake up.*

---

## What FinNews Does

Financial updates are scattered across central banks, securities regulators, corporate filing systems, and economic databases. FinNews automatically collects verified public feeds from India and around the world, extracts companies and events, indexes documents for semantic and keyword search, and answers research questions strictly from cited evidence.

When the database does not have enough evidence to answer a question—or when a free AI quota is unavailable—FinNews abstains instead of guessing.

## ✨ Key Features

- **Global & Indian Public Feeds:** Ingests SEBI, RBI, Federal Reserve, SEC Press Releases, ECB, Bank of England, BIS, **SEC EDGAR** (`10-K`, `10-Q`, `8-K`, `20-F`, `6-K`), **World Bank Open Data**, **GDELT**, and optional **FRED**.
- **Structured Financial Intelligence:** Resolves canonical companies (with SEC CIK identifiers), classifies and clusters financial events, runs sentiment analysis, and stores macroeconomic series while keeping missing values as `null`.
- **Hybrid RAG Search:** Combines `pgvector` cosine similarity, exact SQL **Okapi BM25**, **Adaptive Dynamic RRF**, and deterministic reranking.
- **Multi-Company Filing Search:** Preserves explicit form names (`20-F`, `6-K`, `10-K`, `10-Q`, `8-K`, `S-1`, `DEF 14A`) and date constraints when comparing multiple companies.
- **Grounded Answers & Abstention:** Checks entity presence, date windows, prompt injection, and metadata-only traps before calling Gemini, then verifies every citation against PostgreSQL.
- **Research Workspace:** Company profiles, multi-company comparisons, event impact, risk/opportunity findings, saved JSON reports, browser-`localStorage` watchlists, and a rate-limited public refresh button (`5/hour` globally).
- **Zero Login & Cloud-Only AI:** No user accounts, passwords, or Ollama/local LLM inference—everything runs in the cloud using free tiers with paid fallback disabled.

## 🛠️ Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, Vite 6, TypeScript, Tailwind CSS, React Router, TanStack Query, Axios, Recharts |
| **Backend** | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, HTTPX, feedparser, psycopg v3 |
| **Database** | Neon PostgreSQL `18.7` + `pgvector 0.8.7` (`vector(768)` HNSW index + SQL BM25 tables) |
| **AI & RAG** | Google Gemini API (`gemini-3.5-flash-lite`, `gemini-embedding-001`), Adaptive Weighted RRF |
| **Testing & CI** | Pytest, Ruff, MyPy, Vitest, Testing Library, ESLint |
| **Deployment** | Vercel Hobby (frontend), Render Free (backend), Neon Free (database), GitHub Actions |

## 🏗️ System Architecture

```mermaid
flowchart LR
    User["User / Browser"] -->|HTTPS| FE["React + Vite Frontend\n(Vercel Hobby)"]
    FE -->|REST /api/v1| BE["FastAPI Backend\n(Render Free)"]
    BE --> RAG["RAG Engine\n(Dense + BM25 + Adaptive RRF + Rerank)"]
    RAG -->|SQL & Vector Search| DB[("Neon PostgreSQL 18.7\npgvector 0.8.7")]
    RAG -->|Grounded Synthesis| Gemini["Google Gemini API\n(Free Tier)"]
    Gemini -->|Verified Response\nwith Citations / Abstention| BE

    GHA["GitHub Actions\n(Scheduled Ingestion & Eval Workers)"] -->|Fetch Public Sources| Sources["SEBI · RBI · Fed · SEC · ECB · BoE · BIS\nSEC EDGAR · World Bank · GDELT"]
    GHA -->|Normalize, Index & Benchmark| DB
    User ---|Watchlist & Theme| LS["Browser localStorage"]
```

## 🔄 How It Works

1. **Collect:** GitHub Actions runs daily ingestion (`02:30 UTC`) and weekly World Bank macro refreshes (`Mon 03:00 UTC`), skipping duplicates and recording source provenance.
2. **Process:** FinNews resolves company mentions, classifies financial events, clusters related stories, and runs sentiment analysis.
3. **Explore:** Visitors browse news, companies, events, macro indicators, comparisons, and generated reports directly—no signup needed.
4. **Ask:** Questions sent to the AI assistant go through the hybrid RAG pipeline, returning either a cited, verified answer or a clear abstention when evidence is insufficient.
5. **Maintain:** Scheduled cleanup removes expired records while preserving companies, macro history, and research reports—and defers deletions if an evaluation run is active.

## 🔎 RAG Pipeline

| Step | What Happens |
| --- | --- |
| **1. Ingestion** | Pulls official RSS/API feeds with SSRF checks, URL canonicalization, deduplication, and completeness labels (`metadata_only`, `snippet_only`, `permitted_full_text`). |
| **2. Chunking** | Splits eligible text with character offsets (`400` target tokens, `50` overlap, `500` max). |
| **3. Embeddings** | Generates `768`-dim vectors using `gemini-embedding-001` with content-hash caching (`embedding_cache`) to save free quota. |
| **4. Hybrid Retrieval** | Runs `pgvector` HNSW cosine search alongside exact SQL **Okapi BM25** (`bm25_terms`, `bm25_postings`). Falls back transparently to BM25 if embeddings are unavailable. |
| **5. Adaptive RRF** | Fuses dense and sparse rankings with intent-aware weights: `2.0:0.5` for pure semantic paraphrases and `1.0:1.0` for entity, temporal, form-specific, or mixed queries. |
| **6. Decomposition & Reranking** | Preserves filing forms and period constraints in multi-company queries; applies soft recency boosting and diversity/syndication checks. |
| **7. Evidence & Abstention** | Checks missing entities, calendar windows, prompt injection, and metadata-only metric traps. If evidence is weak, skips Gemini completely (`0` tokens used). |
| **8. Generation & Citations** | Calls `gemini-3.5-flash-lite` on sufficient evidence, validates every citation against PostgreSQL, and checks numeric claim grounding. |

## 📁 Project Structure

```text
FinNews/
├── .github/workflows/       # CI, scheduled ingestion, RAG & sentiment workers
├── backend/
│   ├── alembic/             # Database schema migrations (PostgreSQL + pgvector)
│   ├── app/
│   │   ├── api/             # FastAPI router & 70 public REST endpoints
│   │   ├── core/            # Settings, logging, rate limiting, SSRF safety
│   │   ├── db/ & models/    # SQLAlchemy 2 ORM models & session handling
│   │   ├── ingestion/       # Source connectors, dedup, catalog, refresh lock
│   │   ├── intelligence/    # Companies, entities, events, sentiment
│   │   ├── jobs/            # CLI runners for ingestion, indexing & cleanup
│   │   ├── knowledge/       # Chunking, embeddings, BM25 & hybrid retrieval
│   │   ├── llm/             # Gemini provider, quota tracker, cache, verifier
│   │   ├── rag/             # Decomposition, adaptive RRF, rerank, citations
│   │   └── research/        # Profiles, comparisons, macro & JSON reports
│   └── evaluation/          # Cloud RAG & sentiment datasets, workers & charts
├── frontend/
│   └── src/
│       ├── components/      # Shared UI, charts, dashboard & research widgets
│       ├── hooks/           # Theme & localStorage watchlist hooks
│       ├── pages/           # Dashboard, News, Companies, Assistant & Benchmarks
│       └── services/        # Typed API clients
├── docs/                    # Architecture, DB, API, deployment, testing & eval
├── infra/                   # Optional local PostgreSQL + pgvector Docker setup
├── tests/                   # Backend unit & integration test suites
├── .env.example             # Environment variable template
└── render.yaml              # Render Free backend blueprint
```

## 🚀 Local Setup

### Prerequisites
- Python `3.11+`
- Node.js `20+` and `npm`
- PostgreSQL with `pgvector` (a free [Neon](https://neon.tech) database or Docker via `infra/docker-compose.yml`)
- Optional: free Google Gemini API key from Google AI Studio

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

API docs are available at `http://localhost:8000/docs`.

### 3. Start the frontend

In a new terminal from the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` (Vite proxies `/api` to `http://127.0.0.1:8000` by default).

### 4. Useful CLI commands (from `backend/`)

```powershell
python -m app.jobs.run_pipeline --source rss,sec_edgar --max-records 5 --dry-run --json
python -m app.jobs.cleanup_expired_data --dry-run --json
```

## ⚙️ Environment Variables

Copy [`.env.example`](.env.example). **Never commit `.env` or API keys.** Only variables prefixed with `VITE_` are exposed to the browser.

| Variable | Scope | Description |
| --- | --- | --- |
| `DATABASE_URL` | Backend / Actions | PostgreSQL connection URL (`postgresql+psycopg://...`) |
| `CORS_ORIGINS` | Backend | Comma-separated allowed browser origins |
| `SEC_EDGAR_USER_AGENT` | Backend / Actions | User-Agent with contact email required by SEC fair-access rules |
| `GEMINI_API_KEY` | Backend / Actions | Optional; enables embeddings and grounded Gemini answers |
| `FRED_API_KEY` | Backend / Actions | Optional; enables the FRED macroeconomic connector |
| `GITHUB_DISPATCH_TOKEN` | Backend | Optional fine-grained token (`actions:write`) for remote refresh dispatch |
| `RRF_DYNAMIC_ENABLED` | Backend | Enables adaptive RRF (`true` by default in code) |
| `SEC_EDGAR_FORM_TYPES` | Backend / Actions | SEC form list (`10-K,10-Q,8-K,20-F,6-K` by default in code) |
| `MANUAL_REFRESH_GLOBAL_LIMIT_PER_HOUR` | Backend | Rolling-hour global refresh limit (default `5`) |
| `VITE_API_BASE_URL` | Frontend (public) | Backend API base URL (e.g., `https://finnews-h33t.onrender.com`) |

## ☁️ Deployment Overview

- **Frontend:** Vercel Hobby (`frontend/`, SPA rewrites in `frontend/vercel.json`).
- **Backend:** Render Free (`backend/`, `render.yaml`, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
- **Database:** Neon Free PostgreSQL `18.7` with `pgvector 0.8.7` (`30` tables, `21 MB` used).
- **Automation:** GitHub Actions handles CI (`ci.yml`), scheduled ingestion & cleanup (`ingest.yml`), and on-demand cloud evaluation workers (`rag-evaluation.yml`, `sentiment-benchmark.yml`).

FinNews is designed around a **₹0/month free-tier target** with `paid_fallback_enabled: false`. Free tiers have real quotas, RAM limits (`512 MB` on Render Free), and cold starts, and providers may change their terms over time.

## 📊 Testing & Evaluation

### Run tests locally

```powershell
# Backend (from repo root)
backend\.venv\Scripts\python.exe -m ruff check backend tests
backend\.venv\Scripts\python.exe -m mypy --config-file pyproject.toml backend\app
backend\.venv\Scripts\python.exe -m pytest -q

# Frontend (from frontend/)
npm run typecheck
npm run lint
npm test -- --run
npm run build
```

**Latest checks:** Ruff `0` errors · MyPy `0` issues (`156` files) · Pytest **`202/202` passed** · ESLint & TypeScript `0` errors · Vitest **`9/9` passed** · Vite build passed.

### Final Evaluation Metrics (Real Official Corpus)

Evaluated on **`200` live official documents** and **`133` real-world queries** (`87` answerable, `46` unanswerable/adversarial traps) at **₹0.00 cost**. Full methodology and sentiment model comparisons are in [docs/EVALUATION.md](docs/EVALUATION.md).

| Metric | Result |
| --- | --- |
| Best overall retrieval (`adaptive_dynamic` RRF) | **`nDCG@10 = 0.9309`** · `MRR@10 = 0.9706` · `R@10 = 0.9439` |
| Full pipeline (`hybrid_rrf_reranked`) | `nDCG@10 = 0.9245` (vs. static `hybrid_rrf` `0.9213`, `sparse_bm25` `0.8700`) |
| Pre-LLM abstention gate | **`95.65%` recall (`44/46`)** · **`100.0%` precision** · **`0/87` false positives** |
| Database-verified citations | **`1,034 / 1,034` (`100.0%`)** |
| Automated Gemini judge (`n = 89` answers) | Faithfulness `0.9910` · Relevance `0.9966` · Completeness `0.9764` |
| Cloud sentiment benchmark (`full450` / `test_69`) | `gemini-3.5-flash-lite` **`0.8755` / `0.8990` Macro F1** vs. `ProsusAI/finbert` `0.6924` / `0.6157` |

## ⚠️ Known Limitations

- **Metadata-only SEC filings:** Full filing text (financial tables and footnotes) is not stored under the ₹0 storage budget; exact numeric filing questions are abstained instead of fabricated.
- **Minor pre-LLM abstention edge cases:** 3-letter tickers (e.g., `TCS`) and phrases absent from metadata titles (e.g., `"gross margin"`) can skip the pre-LLM gate when a snippet enters top-`k`; in evaluation, Gemini still refused both cleanly (`faithfulness = 1.0`).
- **Single-family judge:** Automated faithfulness scores come from Gemini free tier rather than independent human reviewers.
- **Free-tier constraints:** Render Free sleeps when idle (`512 MB` RAM), and manual refreshes run in a best-effort background thread unless `GITHUB_DISPATCH_TOKEN` is set.
- **Config template note:** `.env.example` still lists `SEC_EDGAR_FORM_TYPES=10-K,10-Q,8-K` and omits `RRF_DYNAMIC_ENABLED` (code defaults are `10-K,10-Q,8-K,20-F,6-K` and `true`).
- **Deferred upgrade:** `react-router-dom` remains on v6 (v7 is a breaking major upgrade).

## 🔮 Future Scope

- Ingest bounded full-text sections of SEC filings (e.g., Item 1A / MD&A) if free storage allows.
- Support optional Gemini-based sentiment classification in scheduled ingestion with lexicon fallback.
- Add 3-letter ticker matching in pre-LLM entity gating and a second independent evaluator for RAG judging.
- Add an explicit open-source `LICENSE` file and migrate to `react-router-dom` v7.

## 📚 Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — System design and module boundaries
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) — PostgreSQL + `pgvector` schema
- [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) — Reference for all 70 public endpoints
- [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) — Render, Vercel, Neon & GitHub Actions setup
- [docs/TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md) — Testing layers and CI checks
- [docs/EVALUATION.md](docs/EVALUATION.md) — Complete RAG & sentiment evaluation results
- [infra/README.md](infra/README.md) — Optional local Docker database setup

## 📄 License & Contributing

This repository does not currently include a `LICENSE` file; please check with the repository owner before redistributing or reusing the code.

FinNews is a finished portfolio project and is currently **feature-frozen**, though bug reports and documentation suggestions are welcome via GitHub issues.
