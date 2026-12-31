# FinNews Deployment Guide

FinNews deploys across four free-tier services (**₹0/month target**, subject to each provider's current free-tier limits).

## Production Stack

| Component | Provider | Live URL / Notes |
| --- | --- | --- |
| Frontend (React + Vite) | **Vercel Hobby** | https://finnews-blond.vercel.app (SPA rewrites via `frontend/vercel.json`) |
| Backend (FastAPI) | **Render Free** | https://finnews-h33t.onrender.com (configured in `render.yaml`; sleeps after ~15 min idle, ~50–60 s cold start) |
| Database (PostgreSQL + `pgvector`) | **Neon Free** | `neondb` (`PostgreSQL 18.7`, `pgvector 0.8.7`, no 30-day expiry) |
| Automation & Benchmarks | **GitHub Actions** | `ci.yml`, `ingest.yml`, `rag-evaluation.yml`, `sentiment-benchmark.yml` |

*(Render Free PostgreSQL expires after 30 days, which is why Neon Free is used instead.)*

## Backend Service Settings (Render)
- **Root directory:** `backend`
- **Build command:** `pip install -r requirements.txt`
- **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health check path:** `/api/v1/health/live`

Alternatively, `infra/Dockerfile.backend` provides a non-root container image.

## Required Environment Variables

Set these in each platform's dashboard—never commit `.env` or secret values.

### Render (Backend) & GitHub Actions Secrets
- `DATABASE_URL` — Neon PostgreSQL URL (`postgresql+psycopg://...?sslmode=require`)
- `SEC_EDGAR_USER_AGENT` — Descriptive User-Agent with contact email (SEC fair-access policy)
- `CORS_ORIGINS` *(Render)* — Comma-separated allowed frontend origins (e.g., `https://finnews-blond.vercel.app`)
- `GEMINI_API_KEY` *(optional)* — Google AI Studio free-tier key for embeddings and grounded generation
- `FRED_API_KEY` *(optional)* — Enables the FRED macroeconomic connector
- `GITHUB_DISPATCH_TOKEN` *(optional, Render)* — Fine-grained token (`actions:write`) to let public manual refreshes dispatch `ingest.yml`; when unset, Render runs a bounded background thread with stale-lock recovery.

### Vercel (Frontend — Public Browser Bundle)
- `VITE_API_BASE_URL` — Public FastAPI origin (e.g., `https://finnews-h33t.onrender.com`)
- `VITE_APP_NAME` — `FinNews`

## Scheduled GitHub Actions Workflows
- `.github/workflows/ci.yml` — Runs backend (`ruff`, `pytest`) and frontend (`typecheck`, `lint`, `vitest`, `build`) checks on pushes/PRs to `main`.
- `.github/workflows/ingest.yml` — Daily incremental ingestion + embeddings + retention cleanup at `02:30 UTC`, plus weekly Monday `03:00 UTC` World Bank macroeconomic refresh.
- `.github/workflows/rag-evaluation.yml` — Manual cloud RAG benchmark worker (`workflow_dispatch` only to protect Gemini free-tier quota).
- `.github/workflows/sentiment-benchmark.yml` — Manual cloud sentiment benchmark worker.

## Honest Free-Tier Caveats
- Render Free has `512 MB` RAM and spins down when idle; in-memory rate-limit and cache counters reset on restart.
- Gemini free tier enforces RPM/TPM/RPD caps; `paid_fallback_enabled` is kept `false` so quota exhaustion returns a controlled unavailable state instead of billing.
- Vercel Hobby is intended for personal/non-commercial projects.
- Private GitHub repositories have a monthly Actions minute cap (currently well above FinNews's daily ingestion usage).
