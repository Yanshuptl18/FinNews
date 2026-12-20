# FinNews Deployment Guide (Zero-Cost Architecture)

> **Status:** Target deployment architecture is documented and **verified against free-tier terms (checked December 2026)**. Actual cloud provisioning happens in **Phase 10** (or earlier if desired for DB testing).

## 1. Verified Free-Tier Stack (₹0, No Credit Card)

| Component | Provider | Verified Free Limits & Caveats |
| --- | --- | --- |
| Frontend (React SPA) | **Vercel Hobby** *(alt: Cloudflare Pages)* | Non-commercial/personal use only; 100 GB bandwidth/mo; hard caps (no surprise bills); no credit card. |
| Backend (FastAPI) | **Render Free Web Service** | 750 instance-hours/mo; **spins down after 15 min idle** (~50–60s cold start); stateless (no persistent disk). |
| Database (PostgreSQL + `pgvector`) | **Neon Postgres Free Tier** | 1 GB/project; `pgvector` included; **no 30-day expiry**; 100 CU-hours/mo; scale-to-zero after 5 min (~1–2s wake-up); no credit card. |
| Scheduled Jobs (Phase 2+) | **GitHub Actions Cron** | Unmetered free minutes on **public repositories**; auto-disables after 60 days of repo inactivity; cron timing may jitter. |
| Primary Cloud LLM (Phase 6+) | **Google Gemini API (AI Studio)** | Free tier, no credit card; strict RPM/TPM/RPD per project; prompts outside EEA/UK/CH may be used to improve models. |
| Embeddings (Phase 4+) | **Google `gemini-embedding-001`** | Free tier via Google AI Studio; use `768` dims (MRL) to conserve Neon's 1 GB cap. (`text-embedding-004` is deprecated.) |
| Optional Secondary LLM (Phase 6+) | **Groq API Free Tier** | No credit card; org-wide RPM/TPM/RPD/TPD limits; shifts periodically. |

### Why NOT Render Free Postgres?
Render's free PostgreSQL databases **expire 30 days after creation** (with a 14-day grace period before deletion). Using Neon eliminates surprise data wipes while keeping costs at ₹0.

## 2. Honest Limitations of Zero-Cost Deployment

1. **Cold starts:** First API request after 15 minutes idle may take 50–60 seconds on Render Free. The frontend must communicate loading states clearly.
2. **Database cap:** Neon Free provides 1 GB per project (5 GB egress/mo). Store permitted snippets/metadata over bloated full text and use 768-dim vectors.
3. **LLM quota:** Free API tiers return `429` when exhausted. FinNews will gracefully report temporary AI unavailability and serve cached/non-AI data instead of upgrading to paid billing.
4. **Non-commercial hosting:** Vercel Hobby prohibits commercial monetization or ads. If FinNews ever becomes commercial, move hosting off Hobby or evaluate Cloudflare Pages terms.
5. **No laptop dependency:** Zero services run on the developer's machine in production.

## 3. Environment Variables Reference

Configure these securely in each provider's dashboard (never commit `.env`):

### Render (Backend)
- `APP_ENV=production`
- `DEBUG=false`
- `LOG_LEVEL=INFO`
- `CORS_ORIGINS=https://<your-frontend-domain>`
- `DATABASE_URL=postgresql+psycopg://...` (from Neon, with `?sslmode=require`)
- `RATE_LIMIT_ENABLED=true`
- `RATE_LIMIT_REQUESTS_PER_MINUTE=60`
- `TRUSTED_PROXY_COUNT=1`
- `GEMINI_API_KEY=` *(Phase 6)*
- `GROQ_API_KEY=` *(optional, Phase 6)*
- `SEC_EDGAR_USER_AGENT=FinNewsResearch/0.1 (your-contact-email)` *(Phase 2)*

### Vercel (Frontend)
- `VITE_API_BASE_URL=https://<your-render-backend>.onrender.com`
- `VITE_APP_NAME=FinNews`

## 4. Planned Render Service Configuration

- **Root directory:** `backend`
- **Build command:** `pip install -r requirements.txt`
- **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health check path:** `/api/v1/health/live`

*(Alternatively, deploy via `infra/Dockerfile.backend`.)*

## 5. Local Development Infrastructure

## 6. Scheduled Ingestion Workflow (Phase 2)

- Workflow file: `.github/workflows/ingest.yml` (`workflow_dispatch` enabled; `schedule:` cron line commented out until secrets are configured).
- Required GitHub Actions secrets for persisted runs:
  - `DATABASE_URL` (Neon Postgres Free Tier connection string)
  - `SEC_EDGAR_USER_AGENT` (descriptive app name + real contact email)
  - `FRED_API_KEY` (optional free key from FRED)
- Concurrency group `finnews-ingestion` prevents overlapping runs (`cancel-in-progress: false`).
## 7. Phase 3 NLP Memory Budget (Free Tier)

- Default `SENTIMENT_BACKEND=lexicon` uses **<1 MB RAM** with zero model downloads — safe on Render Free (512 MB RAM) and GitHub Actions runners.
- Optional `SENTIMENT_BACKEND=finbert` (`ProsusAI/finbert`, Apache-2.0) requires manual installation of `transformers` and `torch` (~700–900 MB installed, >1 GB RAM at inference). **Do not enable on 512 MB free instances.**
## 8. Phase 4 Embedding & Search Compatibility (Verified)

- **`gemini-embedding-001` (Google AI Studio):** Supports `outputDimensionality: 768` via MRL (2,048 max input tokens/text; sent via `x-goog-api-key` header). Free tier has strict account/region RPM/TPM bounds (approx. ~100 RPM / ~30,000 TPM) and is **not** guaranteed permanent. Prompts outside EEA/UK/CH may be used by Google on the free tier.
- **`pgvector` on Neon Free Tier:** Supported (`CREATE EXTENSION IF NOT EXISTS vector;` + HNSW `vector_cosine_ops`). Note: HNSW primarily improves **query latency**, not recall accuracy; building HNSW after initial bulk load improves graph quality.
## 9. Phase 5 Zero-Cost RAG & Observability Notes

- Phase 5 requires **zero new cloud services, zero neural rerankers, zero LLM API calls, and zero new PostgreSQL tables**.
- Stage timings and counters live in lightweight in-process memory (`RagMetricsCollector`) and never log raw user queries.
## 10. Phase 6 Cloud LLM Verification & Cost Protection (Verified 2026-12-20)

- **Default model:** `gemini-3.5-flash-lite` (free tier eligible on Google AI Studio without billing; `gemini-2.5-flash` began automatic rerouting on Dec 1, 2026). Optional free-tier alternative: `gemini-3.8-flash`.
- **No paid Context Caching:** Provider-side Gemini Context Caching is **Paid-Tier ONLY** and is never called by FinNews. Application-level bounded LRU response caching is used instead.
- **Strict ₹0 enforcement:** If Gemini ever responds with billing-required / payment-required errors, `QuotaManager` disables generation permanently (`paid_billing_required`) and serves evidence-only responses.
- **No Ollama / no local LLM** in any environment.
- **Live testing instructions:** Add a free-tier Google AI Studio `GEMINI_API_KEY` to `.env` (never commit it) and call `GET /api/v1/assistant/status` followed by a small synthetic `POST /api/v1/assistant/answer`.

## 11. Phase 7 Research Report Storage Safeguards (Neon Free 1 GB Cap)

- `research_reports` stores compact structured JSON payloads with validated citations and evidence IDs only — never raw article bodies, prompts, or personal data.
- Default limits: `RESEARCH_MAX_REPORT_BYTES=256000`, `RESEARCH_MAX_REPORTS_STORED=500`, `RESEARCH_MAX_COMPARE_COMPANIES=4`, `RESEARCH_RATE_LIMIT_PER_MINUTE=15`.
- When free-tier storage approaches capacity, oldest persisted reports are pruned automatically on insert.
