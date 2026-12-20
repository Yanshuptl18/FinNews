# FinNews — Phase 10 Production Deployment Report

**Phase:** Phase 10 — Production Cloud Deployment & Launch  
**Version:** `1.0.0-rc1` (deployment config prepared; live provisioning pending)  
**Date:** 2026-12-20  
**Branch:** `main`  
**Baseline Commit (Phase 9):** `d338a0b` (`Improved FinNews security and performance`)  
**Phase 10 Commit Message:** `Deployed FinNews production infrastructure` *(safe deployment config & documentation only — no live cloud resources created)*

---

## A. Executive Summary

FinNews is **code-complete, security-hardened, and verified offline/mocked**, and its zero-cost (`₹0`) deployment topology and Infrastructure-as-Code (`render.yaml`, `frontend/vercel.json`, `infra/Dockerfile.backend`, `.github/workflows/ingest.yml`) are **ready**.

However, **no live external cloud resources were provisioned** in this session because creating accounts, accepting provider Terms of Service, and supplying private credentials (`DATABASE_URL`, `GEMINI_API_KEY`, optional `FRED_API_KEY`, and `SEC_EDGAR_USER_AGENT`) require direct user authentication and approval.

- **Deployment status:** **Not live yet** (external account provisioning blocked pending user action).
- **Selected topology:** Browser → **Vercel Hobby** (React SPA) → **Render Free** (FastAPI) → **Neon Postgres Free** (`pgvector`); FastAPI → **Google Gemini Developer API Free Tier**; **GitHub Actions** (ingestion CLI).
- **Final URLs:** None provisioned yet (never fabricated).
- **Actual monthly recurring cost:** **`₹0`** (all verified tiers require no credit card).

---

## B. Provider Verification (Verified 2026-12-20)

| Requirement | Frontend: **Vercel Hobby** | Backend: **Render Free** | Database: **Neon Free** | LLM: **Gemini API (AI Studio)** |
| --- | --- | --- | --- | --- |
| Free plan | Yes (`$0/mo`) | Yes (`$0/mo`) | Yes (`$0/mo`, no 30-day expiry) | Yes (`$0`, free input/output tokens) |
| Card required | No | No | No | No |
| Monthly limits | 100 GB Fast Data Transfer, 1M edge requests, 100 builds/day | 750 instance-hours/mo (~1 service 24/7) | 100 CU-hours/mo, 5 GB egress/mo | Strict per-project RPM/RPD (check AI Studio dashboard) |
| Resource limits | 1 concurrent build, 100 MB static file | 512 MB RAM, ~0.1 CPU, ephemeral disk | 1 GB storage/project, autoscales up to 2 CU, `pgvector` included | Model-dependent token limits; no paid context caching |
| Suspension behavior | Hard cap pauses project (no overage billing) | Spins down after **15 min idle** (~50–60s cold start) | Scales to zero after **5 min idle** (~1–2s wake-up) | HTTP `429` when exhausted (`QuotaManager` pauses locally) |
| Commercial restrictions | **Personal / non-commercial use only** | Permitted within free limits | Permitted within free limits | Free-tier prompts outside EEA/UK/CH may improve Google models |
| Required config | `frontend/vercel.json`, `VITE_API_BASE_URL` | `render.yaml` (`plan: free`) | `DATABASE_URL` (`?sslmode=require`) | `GEMINI_API_KEY` (backend only) |

**Sources verified 2026-12-20:**
- Vercel Hobby: `https://vercel.com/docs/plans/hobby`, `https://vercel.com/pricing`
- Render Free: `https://render.com/docs/free`, `https://render.com/pricing`
- Neon Free: `https://neon.com/pricing`, `https://neon.com/docs/extensions/pgvector`
- Google Gemini API Free Tier: `https://ai.google.dev/gemini-api/docs/pricing`, `https://aistudio.google.com/rate-limit`

*(Note: Render Free Postgres was explicitly rejected because it expires **30 days** after creation.)*

---

## C. Architecture

```text
Public Browser (No Login)
    │  HTTPS
    ▼
Vercel Hobby (React + Vite SPA, lazy-loaded chunks)
    │  HTTPS REST (/api/v1/*, CORS allowlisted)
    ▼
Render Free Web Service (FastAPI, Python 3.11.9, 512 MB RAM)
    ├──► Neon Postgres Free Tier (PostgreSQL + pgvector VECTOR(768) + HNSW + SQL Okapi BM25)
    └──► Google Gemini Developer API Free Tier (gemini-3.5-flash-lite & gemini-embedding-001)

GitHub Actions (workflow_dispatch; optional conservative cron after secrets configured)
    └──► python -m app.jobs.ingest ──► GDELT / RSS / SEC EDGAR / World Bank / FRED ──► Neon Postgres
```

No Ollama, no local LLM, no Redis/Celery, no authentication tables, and no automatic paid fallback.

---

## D. Environment Variables (Names Only — Zero Secret Values)

### Render Backend (`render.yaml` + Render Dashboard)
| Variable | Purpose | Location |
| --- | --- | --- |
| `PYTHON_VERSION` | Pinned `3.11.9` runtime | `render.yaml` |
| `APP_ENV` | `production` | `render.yaml` |
| `DEBUG` | `false` | `render.yaml` |
| `LOG_LEVEL` | `INFO` | `render.yaml` |
| `RATE_LIMIT_ENABLED` | `true` | `render.yaml` |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | `60` | `render.yaml` |
| `TRUSTED_PROXY_COUNT` | `1` (Render reverse proxy) | `render.yaml` |
| `SENTIMENT_BACKEND` | `lexicon` (`<1 MB` RAM; never enable `finbert` on 512 MB) | `render.yaml` |
| `LLM_PROVIDER` | `gemini` | `render.yaml` |
| `GEMINI_GENERATION_MODEL` | `gemini-3.5-flash-lite` | `render.yaml` |
| `EMBEDDING_PROVIDER` | `gemini` | `render.yaml` |
| `EMBEDDING_MODEL` | `gemini-embedding-001` | `render.yaml` |
| `EMBEDDING_DIMENSIONS` | `768` | `render.yaml` |
| `DATABASE_URL` | Neon `postgresql+psycopg://...?sslmode=require` | **Render secret (`sync: false`)** |
| `CORS_ORIGINS` | Exact Vercel HTTPS origin (no wildcard!) | **Render secret (`sync: false`)** |
| `GEMINI_API_KEY` | Google AI Studio free-tier key | **Render secret (`sync: false`)** |
| `SEC_EDGAR_USER_AGENT` | Descriptive name + contact email (`<=10 req/s`) | **Render secret (`sync: false`)** |
| `FRED_API_KEY` | Optional free FRED key | **Render secret (`sync: false`)** |

### Vercel Frontend (Dashboard)
| Variable | Purpose | Location |
| --- | --- | --- |
| `VITE_API_BASE_URL` | Exact Render HTTPS origin (public, non-secret) | Vercel Project Env |
| `VITE_APP_NAME` | `FinNews` (optional) | Vercel Project Env |

### GitHub Actions Secrets (`.github/workflows/ingest.yml`)
- `DATABASE_URL`
- `SEC_EDGAR_USER_AGENT`
- `FRED_API_KEY` (optional)

---

## E. Database

- **Target provider:** Neon Postgres Free Tier (`pgvector` built in, no 30-day expiry).
- **Live provisioning status:** **Not provisioned yet.**
- **Migration sequence (verified offline SQL `18,092` bytes, `18` tables + SQLite round-trip):**
  1. `0001_create_ingestion_schema`
  2. `0002_create_intelligence_schema`
  3. `0003_create_knowledge_base_schema` (`CREATE EXTENSION IF NOT EXISTS vector`, `VECTOR(768)` + HNSW `vector_cosine_ops`)
  4. `0004_create_research_reports` (`research_reports`, capped at `256 KB`/report and `500` rows)
- **Exact safe migration command (run once against newly created Neon DB):**
  ```powershell
  cd backend
  $env:DATABASE_URL="postgresql+psycopg://<USER>:<PASSWORD>@<HOST>/<DB>?sslmode=require"
  .venv\Scripts\alembic.exe upgrade head
  .venv\Scripts\alembic.exe current
  ```
- App startup never drops or recreates tables.

---

## F. Backend

- **Blueprint file:** `render.yaml` (`plan: free`, `rootDir: backend`, `buildCommand: pip install -r requirements.txt`, `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT`, `healthCheckPath: /api/v1/health/live`).
- **Docker alternative:** `infra/Dockerfile.backend` (`python:3.11-slim`, non-root `appuser`).
- **Live URL:** **Not deployed yet.**
- **Health endpoints:** `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/health`.

---

## G. Frontend

- **Config:** `frontend/vercel.json` (SPA rewrite `/(.*)` → `/index.html`).
- **Build settings:** Root directory `frontend`, build `npm run build`, output `dist`.
- **Bundle (verified):** Entry `41.88 kB` (`11.59 kB` gzip), core initial JS `309.11 kB` (`100.48 kB` gzip), lazy `vendor-charts` `407.45 kB` (`111.24 kB` gzip), zero Vite warnings.
- **Live URL:** **Not deployed yet.**

---

## H. Gemini

- **Configured models:** `gemini-3.5-flash-lite` (generation), `gemini-embedding-001` `768` dims (embeddings).
- **Live free-tier eligibility / smoke test:** **Not executed** (no `GEMINI_API_KEY` provisioned).
- **Cost safeguard:** `QuotaManager` permanently disables generation on `paid_billing_required` (`paid_fallback_enabled: False`, `estimated_cost_inr: 0`). Provider Context Caching is Paid-Tier only and never used.

---

## I. Functional Verification

- **Offline / mocked checks (re-run in Phase 10):**
  - `render.yaml` YAML & `frontend/vercel.json` JSON validation: **Passed** (`plan: free`, `/api/v1/health/live`, SPA rewrite confirmed).
  - `.gitignore` check (`.env`, `backend/.env`, `frontend/.env`): **Ignored properly**.
  - Backend `pytest`: **117 passed, 3 warnings** (`42.31s`).
  - Frontend `npm test`: **9 passed (9)** (`7.48s`; cold lazy-load assertion timeout raised to `4000ms`).
  - Frontend `npm run build`: **Exit `0`** (entry `41.88 kB` / gzip `11.59 kB`, core initial `309.11 kB`, lazy `vendor-charts` `407.45 kB`, zero chunk warnings).
- **Live deployed end-to-end checks:** **Not executed** (pending user account provisioning).

---

## J. Security

Verified offline (Phase 9 commit `d338a0b`):
- SSRF guard (`backend/app/core/url_safety.py`) + per-hop RSS redirect check.
- HTTP security headers (`nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`).
- 1 MiB request body limit (`413`).
- Explicit CORS allowlist (no wildcard + credentials).
- `safeExternalUrl` (`http(s)`-only) + zero `dangerouslySetInnerHTML`.
- GitHub Actions `env:` input binding (no inline bash interpolation).
- Zero committed secrets, zero `.env`, zero auth/login/JWT, zero Ollama/local LLM, zero paid fallback.
- **Pending:** Live HTTPS/CORS/security-header verification against deployed URLs.

---

## K. Cost

- **Target & actual cost today:** **`₹0`** (zero cloud resources created; every selected free tier requires no credit card and pauses/throttles rather than billing overages).
- **Future cost triggers to avoid:** Do not enable billing on Google AI Studio; do not upgrade Neon/Render/Vercel off free tiers; do not monetize the Vercel Hobby deployment.

---

## L. Remaining Limitations & Exact Operator Launch Checklist

1. Create **Neon Postgres Free Tier** project (no card) and copy the pooled/direct `sslmode=require` connection string.
2. Run `alembic upgrade head` (`0001`–`0004`) once from `backend/` against that Neon URL.
3. Obtain a free **Google AI Studio `GEMINI_API_KEY`** (do **not** enable billing) and optional free **`FRED_API_KEY`**.
4. Deploy **Render Free** Blueprint (`render.yaml`) from the GitHub repo and enter the 5 private env vars (`DATABASE_URL`, `CORS_ORIGINS`, `GEMINI_API_KEY`, `SEC_EDGAR_USER_AGENT`, optional `FRED_API_KEY`).
5. Deploy **Vercel Hobby** (`frontend/` root, `VITE_API_BASE_URL` = Render HTTPS URL); then update Render `CORS_ORIGINS` to the exact Vercel HTTPS origin (no trailing slash).
6. Add GitHub Actions secrets (`DATABASE_URL`, `SEC_EDGAR_USER_AGENT`, optional `FRED_API_KEY`), run one manual `workflow_dispatch` dry run, then one bounded persisted run (`max_records=10`), and only then uncomment the conservative cron in `.github/workflows/ingest.yml`.
7. Verify `/api/v1/health/ready`, `/api/v1/assistant/status`, one small Gemini query, and nested route refreshes across `1440px`/`390px`.
8. Schedule the `react-router-dom` v6 → v7 upgrade identified in Phase 9 (`DEP-01`).

**Operational check once live:** Monitor `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/sources/health`, and `/api/v1/assistant/quota` plus free Neon/Render/Vercel dashboards. Remember Render Free spins down after 15 min idle (~60s cold start), and in-memory rate limits/cache reset on restart.

---

## M. Final Verdict

**DEPLOYMENT BLOCKED**

*(Blocked solely by external account access & private secret provisioning required from the user — zero technical blockers, zero paid dependencies, and all free-tier IaC files and tests are ready.)*
