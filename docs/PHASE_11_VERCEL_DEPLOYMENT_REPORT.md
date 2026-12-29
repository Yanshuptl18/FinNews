# FinNews — Phase 11 Vercel Frontend Deployment & Production Integration Report

**Date:** 2026-12-29  
**Project:** FinNews — Real-Time Global Financial Intelligence & AI Research Platform  
**Repository:** `https://github.com/Yanshuptl18/FinNews` (`main`, deployed commit `9b8efb3515ede12e9c6450e5776f700908f463ad`)  
**Vercel Project:** `finnews` (`prj_5xFN4XRZwjeBRU5J11aeVERxm8Pc`)  
**Vercel Deployment ID:** `dpl_SFsGYFk2vjuhxd3RMiZ39DmsYdr2` (`READY`, `aliasError: null`)  
**Production Frontend URL:** `https://finnews-blond.vercel.app`  
**Production Backend URL:** `https://finnews-h33t.onrender.com`  
**Render Deploy ID (CORS update):** `dep-dcpqbsqvcj2c73ceso90` (`live`)

---

## 1. Executive Summary

FinNews's React + Vite + TypeScript frontend has been deployed to Vercel (Hobby free tier) and wired end-to-end to the production Render Free backend, Neon Free PostgreSQL (`pgvector`) database, and Google Gemini Developer API free tier. Zero application source-code changes were needed; production builds, unit tests, HTTP SPA checks, CORS isolation tests, secret scans, and **real Chrome browser verification** all passed cleanly. Total operating cost remains **₹0**.

## 2. Pre-Deployment Repository Audit

- **Branch / remote:** `main`, `origin = https://github.com/Yanshuptl18/FinNews.git` *(note: prompt referenced `YanshuPatel18/FinNews`; actual GitHub repository slug is `Yanshuptl18/FinNews`)*.
- **Uncommitted docs preserved untouched:** `docs/ANTIGRAVITY_INTEGRATION_SETUP_REPORT.md` and `docs/RAG_DENSE_RETRIEVAL_FIX_REPORT.md`.
- **Frontend stack & lockfile:** `frontend/package.json` (`finnews-frontend`), `frontend/package-lock.json` (`npm` lockfile), `frontend/vite.config.ts` (manual chunks `vendor-react`, `vendor-query`, `vendor-charts`), `frontend/vercel.json` (`/(.*)` → `/index.html` SPA rewrite).
- **API client:** `frontend/src/services/apiClient.ts` reads `import.meta.env.VITE_API_BASE_URL?.trim()` with a `30_000 ms` timeout; `frontend/src/app/appContexts.ts` configures TanStack Query `retry: 1` (covering up to ~60s across 2 attempts during Render Free cold starts without excessive retries).
- **Hardcoded URLs / secrets in `frontend/src`:** Zero hardcoded localhost URLs (comment only) and zero backend secrets (only user-facing disclaimer text mentioning `FRED_API_KEY`).
- **Pre-existing Vercel projects:** `5` unrelated projects (`brief-ready-intelligence`, `patient360`, `careermind-ai`, `sy`, `portfolio`); **zero** existing FinNews project.

## 3. Vercel Project Configuration

| Setting | Configured Value |
| --- | --- |
| Project name | `finnews` (`prj_5xFN4XRZwjeBRU5J11aeVERxm8Pc`) |
| Team | `yanshupatel453-5379's projects` (`team_OARj2fS9Wv96BwAeMppsk4qg`, `hobby`) |
| Git repository | `Yanshuptl18/FinNews` (`main`) |
| Root directory | `frontend` |
| Framework | `vite` |
| Install command | `npm ci` |
| Build command | `npm run build` (`tsc -b && vite build`) |
| Output directory | `dist` |
| Build machine | `basic` (`elasticConcurrencyEnabled: false`) |
| SSO protection | `preview` only *(production URL is publicly accessible, no login wall)* |
| Environment variable | `VITE_API_BASE_URL=https://finnews-h33t.onrender.com` (`plain`, `production` & `preview`) |

*Confirmed `list_projects` after creation: total `6` projects, **exactly `1` FinNews project**.*

## 4. Build & Test Results

### Local verification (`frontend/`)
- `npm ci --no-audit --no-fund`: **exit `0`** (`395` packages installed)
- `npm run typecheck` (`tsc -b --noEmit`): **exit `0`**
- `npm run lint` (`eslint .`): **exit `0`** (`0` errors, `0` warnings)
- `npm test` (`vitest run`): **exit `0`** (**`9/9 passed`**, `4.26s`)
- `npm run build` (with `VITE_API_BASE_URL=https://finnews-h33t.onrender.com`): **exit `0`** (`4.71s`)

### Vercel production build (`dpl_SFsGYFk2vjuhxd3RMiZ39DmsYdr2`)
- **State:** `READY`, **Build time:** `43s` (Vite `11.04s`), **`aliasError: null`**.
- **Chunks verified:** `index-C04_C719.js` (`41.94 kB` / `11.64 kB` gzip), `vendor-query-rpG9ANuM.js` (`102.56 kB` / `35.02 kB` gzip), `vendor-react-B8WsbGkF.js` (`164.67 kB` / `53.87 kB` gzip), `vendor-charts-Ch5g1Jgh.js` (`407.45 kB` / `111.24 kB` gzip, lazy-loaded).
- **Assigned production domain:** **`https://finnews-blond.vercel.app`** *(aliases: `finnews-yanshupatel453-5379.vercel.app`, `finnews-git-main-yanshupatel453-5379.vercel.app`)*.
- **Git commit deployed:** `9b8efb3515ede12e9c6450e5776f700908f463ad` (`main`).

## 5. Render Integration & CORS Verification

- Updated `CORS_ORIGINS` via Render MCP (`replace: false`, merging safely without exposing or modifying any other variable) to allow the exact Vercel HTTPS production origin plus `http://localhost:5173` (no wildcard `*`).
- Triggered deploy `dep-dcpqbsqvcj2c73ceso90` → **`live`** (`2026-12-29T12:22:58Z`).
- **CORS tests:**
  - `OPTIONS /api/v1/assistant/answer` with `Origin: https://finnews-blond.vercel.app` → **`200 OK`**, `Access-Control-Allow-Origin: https://finnews-blond.vercel.app`, `Access-Control-Allow-Methods: GET, POST, OPTIONS`, credentials disabled.
  - `OPTIONS /api/v1/assistant/answer` with `Origin: https://evil.example` → **`400` blocked**, `ACAO` empty.
  - `GET /api/v1/health/live` with `Origin: https://evil.example` → `200`, **`ACAO` empty** (browser blocks cross-origin read).

## 6. Production HTTP & Backend API Test Results

All `10/10` backend endpoints tested with `Origin: https://finnews-blond.vercel.app` returned **`200 OK`** with exact `Access-Control-Allow-Origin: https://finnews-blond.vercel.app`:

| Endpoint | Status | Latency |
| --- | --- | --- |
| `/api/v1/health/live` | `200` | `1377 ms` |
| `/api/v1/health/ready` | `200` | `7438 ms` *(cold Neon wake-up)* |
| `/api/v1/health` | `200` | `992 ms` |
| `/api/v1/assistant/status` | `200` | `552 ms` |
| `/api/v1/sources/health` | `200` | `1637 ms` |
| `/api/v1/news?page=1&page_size=5` | `200` | `1012 ms` |
| `/api/v1/companies?page=1&page_size=5` | `200` | `1073 ms` |
| `/api/v1/research/events?page=1&page_size=5` | `200` | `1279 ms` |
| `/api/v1/economics/series?page=1&page_size=5` | `200` | `998 ms` |
| `/api/v1/research/reports?page=1&page_size=5` | `200` | `1009 ms` |

## 7. SPA Routing & Real Chrome Browser Verification

### Direct HTTP SPA checks (`https://finnews-blond.vercel.app`)
All `13/13` paths returned **`200 OK`**, `Content-Type: text/html; charset=utf-8`, containing `<div id="root">` and `FinNews` (no Vercel SSO login wall): `/`, `/news`, `/companies`, `/competitors`, `/events`, `/risks`, `/opportunities`, `/macro`, `/economics` *(renders SPA `NotFoundPage` — actual route is `/macro`)*, `/research`, `/reports`, `/assistant`, `/watchlist`.

### Real Chrome browser verification (via DevTools MCP)
- **Login / auth / SSO prompt:** **None** (`Public Access · No Login · ₹0 Free Stack`, `API Online`, `Watchlist 0`).
- **CORS errors:** **None**.
- **Failed network requests (4xx/5xx/network errors):** **None** (every asset and API call returned `200` or `304`).
- **Console errors / warnings:** **`0` errors, `0` warnings** across all tested routes.
- **Routes rendered & verified directly:** `/` (Overview: `0` docs/events/companies/series/reports, `4/5` sources ready), `/news`, `/companies`, `/events`, `/macro`, `/research`, `/assistant` (`Gemini · Free Tier`, `RPM 0/10 · RPD 0/200`), `/watchlist` (direct nav + explicit browser `reload`).
- **Theme & responsiveness:** Dark (`rgb(8, 12, 18)`) ↔ Light (`rgb(244, 246, 249)`) toggle verified; desktop (`1272px`) and mobile (`390×844`) had zero horizontal overflow (`scrollWidth === clientWidth`).

## 8. Security Audit

- **Local `dist/` scan (`31` files) & live Vercel JS bundle check:**
  - Live `/assets/index-C04_C719.js` contains `https://finnews-h33t.onrender.com`.
  - **`0`** occurrences of `localhost:8000`, `127.0.0.1:8000`, `localhost:5173`.
  - **`0`** occurrences of `GEMINI_API_KEY`, `DATABASE_URL`, `SEC_EDGAR_USER_AGENT`, `postgresql://`, `postgres://`.
  - **`0`** regex matches for `AIza...`, `ghp_/gho_...`, or `sk-...` tokens.
- **Backend security headers verified live:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`.
- **No `.env` files committed**, HTTPS enforced on both frontend and backend, no auth/login/debug mode exposed.

## 9. Cost & Free-Tier Verification

- **Vercel:** **`hobby`** plan (Free, non-commercial/personal use per Vercel Fair Use Terms; hard monthly caps, `excessBillingEnabled: false`).
- **Render:** **`free`** plan (`0.1` CPU, `512 MB` RAM, sleeps after `15 min` idle).
- **Neon:** **`free`** tier (`1024 MB` logical limit, `0.25–2 CU` autoscaling, scales to zero after `5 min` idle).
- **Gemini:** Free tier (`paid_fallback_enabled: false`, `local_llm_enabled: false`, `provider_context_caching_enabled: false`).
- **Paid services / add-ons introduced:** **None (`₹0`)**. Free tiers are subject to provider terms and are not guaranteed free forever.

## 10. Issues Discovered, Checks Not Performed & Remaining Limitations

- **Verified fix applied during setup:** Vercel defaulted `ssoProtection` to `all_except_custom_domains`; updated to `preview` so the public production URL loads without a Vercel login wall.
- **Minor accessibility notices (non-blocking):** Chrome DevTools reported form fields lacking `id`/`name` attributes on `/news` (`6`), `/companies` (`2`), `/events` (`4`), `/research` (`5`), and `/assistant` (`2`).
- **Backend HSTS header:** `Strict-Transport-Security` was empty on direct Render responses (HTTPS is still enforced by Render/Vercel TLS).
- **Route name note:** Prompt mentioned `/economics`; the actual FinNews React route is **`/macro`**.
- **Empty database:** `neondb` still has `0` ingested documents, so populated news/company/event views and live Gemini `generateContent` output await Phase 12 ingestion.
- **Cold starts & latency:** Render Free may sleep after `15 min` idle (~50–60s wake-up) and Neon Free observed `~7.4s` cold wake-up (`retry: 1` + `30s` timeout provides ~60s total retry budget). Initial `/macro` browser wait briefly exceeded 10s before settling cleanly.
- **Checks not performed:** Authenticated/paid load testing (not applicable); `npm audit` vulnerabilities reported during Vercel install (`7` dev/transitive advisories, incl. `react-router-dom` v6 `DEP-01`) remain deferred as tracked previously.

## 11. Final Verdict

**Phase 11 Verdict: COMPLETE**

All 14 acceptance criteria are verified live. Ready to proceed to bounded financial data ingestion and live Gemini synthesis verification in the next phase.
