# FinNews — Phase 10 Render Backend Deployment Report

**Date:** 2026-12-29  
**Render Workspace ID:** `tea-d9bkcnnlk1mc739175jg`  
**Render Service ID:** `srv-dcppa9d9fdbs73chrmlg`  
**Public Render URL:** `https://finnews-h33t.onrender.com`  
**GitHub Repository:** `https://github.com/Yanshuptl18/FinNews` (`main`, commit `53f653e`)  
**Previous Failed Deploy ID:** `dep-dcppa9l9fdbs73chrne0` (`build_failed`)  
**Current Live Deploy ID:** `dep-dcpq0auc6qcc73c48rrg` (`live`, deployed `2026-12-29T11:58:21Z`)

---

## 1. Original Deployment Failure

Deploy `dep-dcppa9l9fdbs73chrne0` failed at `2026-12-29T11:10:48Z` during the build phase:

```text
Using Python version 3.14.10 (default)
Running build command 'poetry install'...
Installing the current project: finnews (0.1.0)
Error: The current project could not be installed: No file/folder found for package finnews
```

## 2. Actual Root Cause

1. The Render service was created as a standalone Web Service instead of from `render.yaml`, so Render auto-detected Poetry from the root `pyproject.toml` and defaulted `buildCommand` to `poetry install` (even though all backend dependencies live in `backend/requirements.txt`).
2. `PYTHON_VERSION` defaulted to `3.14.10` rather than the tested `3.11.9`.
3. `SEC_EDGAR_USER_AGENT` and production runtime defaults were not yet configured.

## 3. Files Changed

- No application code changes were required for the Render build fix itself.
- Prior live-Neon fixes pushed in commit `53f653e` (`Fixed PostgreSQL driver and Alembic version width`):
  - `backend/alembic/env.py` — widened `alembic_version.version_num` to `VARCHAR(64)` and escaped `%` in passwords.
  - `backend/app/core/config.py` — added `normalized_database_url` (`postgresql://` → `postgresql+psycopg://`).
  - `backend/app/db/session.py` — switched engine creation to `normalized_database_url`.
- Added this report: `docs/PHASE_10_RENDER_DEPLOYMENT_REPORT.md`.

## 4. Fixes Implemented

- Changed Render `buildCommand` from `poetry install` to `pip install -r requirements.txt` (with `rootDir: backend/` and `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
- Merged `13` non-secret runtime environment variables via Render MCP (`PYTHON_VERSION=3.11.9`, `APP_ENV=production`, `DEBUG=false`, `LOG_LEVEL=INFO`, `RATE_LIMIT_ENABLED=true`, `RATE_LIMIT_REQUESTS_PER_MINUTE=60`, `TRUSTED_PROXY_COUNT=1`, `SENTIMENT_BACKEND=lexicon`, `LLM_PROVIDER=gemini`, `GEMINI_GENERATION_MODEL=gemini-3.5-flash-lite`, `EMBEDDING_PROVIDER=gemini`, `EMBEDDING_MODEL=gemini-embedding-001`, `EMBEDDING_DIMENSIONS=768`).
- User added `SEC_EDGAR_USER_AGENT` privately in the Render dashboard.
- Reused the existing service (zero duplicate services or databases created).

## 5. Environment-Variable Verification (Names Only — Zero Secret Values)

Confirmed **17** keys configured on `srv-dcppa9d9fdbs73chrmlg`:
- Secrets / user-provided: `DATABASE_URL`, `CORS_ORIGINS`, `GEMINI_API_KEY`, `SEC_EDGAR_USER_AGENT` *(optional `FRED_API_KEY` not set — FinNews runs normally without it)*.
- Runtime config: `APP_ENV`, `DEBUG`, `EMBEDDING_DIMENSIONS`, `EMBEDDING_MODEL`, `EMBEDDING_PROVIDER`, `GEMINI_GENERATION_MODEL`, `LLM_PROVIDER`, `LOG_LEVEL`, `PYTHON_VERSION`, `RATE_LIMIT_ENABLED`, `RATE_LIMIT_REQUESTS_PER_MINUTE`, `SENTIMENT_BACKEND`, `TRUSTED_PROXY_COUNT`.

## 6. Build & Runtime Logs

- **Build (`bld-dcpq0auc6qcc73c48rs0`):** `Using Python version 3.11.9 via environment variable PYTHON_VERSION`, `pip install -r requirements.txt` succeeded, `Build successful`. `secret_hits=0`.
- **Runtime (`app` logs, 39 entries):** `Starting FinNews 0.7.0 (production)`, `Application startup complete.`, `Uvicorn running on http://0.0.0.0:10000`, `Your service is live`. `0` errors, `secret_hits=0`.

## 7. Live Endpoint Test Results (`https://finnews-h33t.onrender.com`)

| Endpoint / Check | Status | Result |
| --- | --- | --- |
| `GET /api/v1/health/live` | **`200`** | `status: ok`, `environment: production`, `version: 0.7.0` |
| `GET /api/v1/health/ready` | **`200`** | `status: ok`, `database.status: ok` (`6319.88 ms` cold Neon wake-up) |
| `GET /api/v1/health` | **`200`** | `status: ok`, `phase: phase-7-research-engine`, `database: ok` (`696.08 ms` warm) |
| `GET /api/v1/assistant/status` | **`200`** | `provider: gemini`, `model: gemini-3.5-flash-lite`, `configured: true`, `available: true`, `paid_fallback_enabled: false`, `local_llm_enabled: false`, `provider_context_caching_enabled: false` |
| `GET /api/v1/assistant/quota` | **`200`** | `0/10` RPM, `0/200` RPD, `paid_fallback_enabled: false`, `estimated_cost_inr: 0` |
| `GET /api/v1/sources/health` | **`200`** | `database_available: true`, `4/5` configured (`gdelt`, `rss`, `sec_edgar`, `world_bank`; optional `fred` unconfigured) |
| `GET /api/v1/news?page=1&page_size=5` | **`200`** | Empty paginated envelope (0 ingested docs yet) |
| `GET /api/v1/companies?page=1&page_size=5` | **`200`** | Empty paginated envelope |
| `GET /api/v1/research/events?page=1&page_size=5` | **`200`** | Empty paginated envelope |
| `GET /api/v1/economics/series?page=1&page_size=5` | **`200`** | Empty paginated envelope |
| `GET /api/v1/research/reports?page=1&page_size=5` | **`200`** | Empty paginated envelope |
| `GET /api/v1/does-not-exist` | **`404`** | Standard error envelope |
| `POST /api/v1/assistant/answer` (empty DB query) | **`200`** | Gated cleanly: `answer_status: evidence_only_insufficient`, `0` LLM tokens consumed, `1299.04 ms` |

## 8. Database Connectivity Results

- Live Neon PostgreSQL (`neondb`, PostgreSQL `18.7`, `pgvector 0.8.7`, Alembic `0004_create_research_reports`, `18` tables, `VECTOR(768)` + HNSW index) verified directly via Render's `/api/v1/health/ready`, `/api/v1/health`, and `/api/v1/sources/health` (`database_available: true`).
- Cold wake-up latency observed on first query (`6319.88 ms`), dropping to `696.08 ms` warm.

## 9. Gemini Verification

- API key is configured (`configured: true`, `available: true`) and never exposed in logs or responses.
- Model: `gemini-3.5-flash-lite` (free tier, `paid_fallback_enabled: false`, `local_llm_enabled: false`, `provider_context_caching_enabled: false`).
- **Smoke test honesty:** Because `neondb` currently has `0` ingested documents, `POST /api/v1/assistant/answer` intentionally stopped at `evidence_only_insufficient` without calling Gemini (`generation_latency_ms: 0.0`, `0` tokens consumed). Live Gemini `generateContent` output should be smoke-tested immediately after the first bounded ingestion run (`max_records=10`).

## 10. Security Verification

- **Security headers verified live on every tested response:**
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
- **CORS preflight verified live:**
  - Allowed origin (`http://localhost:5173`): `200`, `Access-Control-Allow-Origin: http://localhost:5173`, `Access-Control-Allow-Methods: GET, POST, OPTIONS`, credentials disabled.
  - Disallowed origin (`https://evil.example.com`): **`400` blocked**.
- **Request body limit verified live:** `1.1 MB` POST to `/api/v1/rag/query/prepare` returned **`413`**.
- **Zero secrets exposed** in build logs, runtime logs, or API responses.
- **No login/auth/JWT** on public APIs.

## 11. Free-Tier Confirmation

- Render service `plan: free` (`0.1` CPU, `512 MB` RAM, spins down after `15 min` idle, `750 hrs/mo`).
- Neon Postgres Free Tier (`1 GB`, no 30-day expiry, scales to zero after `5 min` idle).
- Total monthly cost: **`₹0`**.

## 12. Remaining Limitations (Non-Blocking for Vercel Deploy)

1. **`healthCheckPath` is still empty (`""`)** on Render — recommend setting it to `/api/v1/health/live` in Render Settings.
2. **Live Gemini `generateContent` call** has not run yet because the database currently contains `0` documents (sufficiency gate correctly conserved quota).
3. **`CORS_ORIGINS`** currently allows `http://localhost:5173`; update it to the exact deployed Vercel HTTPS origin immediately after deploying Vercel.
4. Optional **`FRED_API_KEY`** is unset (World Bank, GDELT, RSS, and SEC EDGAR are all ready).
5. Render Free cold starts (~50–60s after 15 min idle) and in-memory rate-limit/cache/quota resets apply.

## 13. Final Deployment Verdict

**DEPLOYMENT COMPLETE WITH LIMITATIONS**

The **FinNews Render backend is live, verified, secure, and ready for Vercel frontend deployment** using:
```text
VITE_API_BASE_URL=https://finnews-h33t.onrender.com
```
