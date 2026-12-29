# FinNews — Final Production Audit Report

**Date:** 2026-12-29  
**Repository:** `https://github.com/Yanshuptl18/FinNews` (`main`)  
**Audited Code Commit:** `db5ab6c` (plus `0005` Ruff import-sort fix & final docs commit)  
**Production Frontend:** `https://finnews-blond.vercel.app` (Vercel Hobby, `READY`)  
**Production Backend:** `https://finnews-h33t.onrender.com` (Render Free, `live`)  
**Production Database:** Neon Free (`cool-pine-42287016`, `production`, `neondb`, PostgreSQL `18.7`, `pgvector 0.8.7`, Alembic `0005_phase15_lifecycle_tables`)  
**Final Readiness Verdict:** **`CONDITIONALLY READY`** *(production-live and verified end-to-end with zero critical/high runtime defects; minor documented limitations below)*

---

## 1. Repository & Architecture Audit

- Verified independent FinNews architecture across `backend/` (FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, HTTPX), `frontend/` (React 18, Vite 6, TypeScript 5.6, Tailwind 3, React Router 6, TanStack Query 5, Axios, Recharts, Lucide), `.github/workflows/` (`ci.yml`, `ingest.yml`), `infra/`, and `tests/`.
- Verified **no authentication system** (no login, signup, JWT, passwords, or user accounts). Watchlists use browser `localStorage`.
- Verified **cloud-only LLM architecture** (`gemini-3.5-flash-lite` + `gemini-embedding-001` `768d`, `paid_fallback_enabled: false`, `local_llm_enabled: false`). Zero Ollama or local LLM runtime dependencies.
- **No `LICENSE` file** exists at repository root — README intentionally omits any open-source license badge.
- Preserved 4 prior untracked reports on disk untouched (`ANTIGRAVITY_INTEGRATION_SETUP_REPORT.md`, `PHASE_12_INGESTION_AND_RAG_VERIFICATION_REPORT.md`, `PHASE_13_DATA_QUALITY_AND_RAG_RELIABILITY_REPORT.md`, `RAG_DENSE_RETRIEVAL_FIX_REPORT.md`).

---

## 2. Dependency Audit

- **Backend (`backend/requirements.txt`):** Lean 10 direct dependencies. `uv pip check` checked `44` installed packages: **all compatible (`0` conflicts)**.
- **Frontend (`npm audit --omit=dev`):** Reported **`2` advisories (`1 high`, `1 moderate`, `0 critical`)** affecting `react-router` / `react-router-dom` `6.28.1` (fix requires breaking major bump to `react-router-dom@7.18.8`).
  - *Risk note:* The `deserializeErrors()` SSR advisory does not affect this client-only Vite SPA, and internal routes never accept untrusted redirect URLs. Deferred to a dedicated v7 migration pass rather than blindly upgrading during the final audit.

---

## 3. Backend Testing, API Contract & Database Integrity

- **Static checks:**
  - `ruff check backend tests`: initially found **1 `I001` import-sort error** in `backend/alembic/versions/0005_phase15_lifecycle_tables.py` (which caused `FinNews CI` runs `52531264685` & `52531823069` to fail). **FIXED** and re-verified (`0` errors).
  - `ruff format --check backend\app tests`: `33` files have minor formatting diffs (`146` formatted). *Low severity; deferred to avoid broad churn in untouched files.*
  - `mypy backend\app`: **`Success: no issues found in 150 source files` (`0` errors)**.
- **Full Pytest suite:** **`142 passed, 0 failed, 3 warnings` in `43.78 s`** (warnings: FastAPI/Starlette `httpx2` notice + Alembic `path_separator` notice).
- **OpenAPI route inventory:** **`57` paths / `57` operations** (all public, documented in `docs/API_DOCUMENTATION.md`). Updated stale `51` count in `docs/API_DOCUMENTATION.md`.
- **Read-only Neon integrity audit:**
  - `alembic_rev`: `0005_phase15_lifecycle_tables`, `tables`: `20`, `pgvector`: `0.8.7`, `emb_dim`: `vector(768)`, `hnsw_idx`: `1`.
  - `docs`: `17` (`rss: 12`, `sec_edgar: 5`), `chunks`: `17` (`0` missing embeddings), `companies`: `3`, `company_identifiers`: `12`, `events`: `7`, `ingestion_runs`: `7` (`0` failed, `0` stuck).
  - `dup_canonical_urls`: `0`, `dup_content_hashes`: `0`, `missing_urls`: `0`, `missing_publishers`: `0`, `future_published_at`: `0`.
  - `orphan_chunks`: `0`, `orphan_postings`: `0`, `postings_missing_term`: `0`, `orphan_terms`: `0`, `orphan_ed_events`: `0`, `orphan_ed_docs`: `0`, `incomplete_processing`: `0`.
  - Minor expected observations: `null_published_at: 1` (SEBI doc #12 omits XML `pubDate`), `unlinked_events: 1` (legacy unlinked `event #2` from Phase 12; safe candidate for 180d cleanup).

---

## 4. RAG, Citation & AI Reliability Summary

Full details in [FINAL_RAG_EVALUATION_REPORT.md](FINAL_RAG_EVALUATION_REPORT.md):
- **Synthetic fixture (6 docs, sparse BM25-only):** Recall@5 `1.00`, MRR `1.00`, nDCG@10 `1.00`, citation validity `100%`, contradiction flagged, fabricated claim rejected. *(Explicitly labeled synthetic.)*
- **Live production (`17` docs):** Dense (`1957 ms`), sparse BM25 (`2159 ms`), hybrid RRF (`3178 ms`) all `HTTP 200` with `degraded: null`. Supported RBI query achieved `sufficiency: sufficient` (`0.9023`) and `3/3` valid citations (`100%`). Unsupported out-of-corpus query (`"What was SpaceX Starship profit margin in 1998?"`) returned `evidence_only_insufficient` with **`0` LLM tokens consumed**.
- **Fault handling:** Gemini `429`, `400`, `403`, `503`, timeout, invalid JSON, and incomplete JSON all verified in mocked resilience tests with zero paid fallback.

---

## 5. Frontend, Responsive & Real Browser Verification

- **Static checks & build:** `tsc -b --noEmit` (`0`), `eslint .` (`0`), `vitest run` (**`9/9` passed**), `vite build` (`0`, entry JS `40.97 kB`, total assets `841.2 kB` across lazy chunks).
- **Real Chrome check across 12 live routes (`/`, `/news`, `/companies`, `/competitors`, `/events`, `/macro`, `/risks`, `/opportunities`, `/assistant`, `/research`, `/reports`, `/watchlist`):**
  - All 12 routes returned `HTTP 200` with `API Online`.
  - **Console errors:** `0` | **Console warnings:** `0` | **Failed network requests:** `0` (all `200`/`304`).
  - **Horizontal overflow:** `0` at **`390×844` (mobile)**, **`768×1024` (tablet)**, and **`1280×800` (desktop)**.
  - **DevTools `[issue]` notices:** `6` minor form-attribute hints across `/competitors` (`2`), `/risks` (`1`), `/opportunities` (`1`), `/research` (`1`), and `/reports` (`1`) — `id`/`name`/`label`/`autocomplete` suggestions. *(Low severity, non-blocking.)*

---

## 6. Security, Automation, Storage & Production E2E

- **Secret & unsafe DOM scan (`backend/app`, `frontend/src`, `.github`, `render.yaml`, `vercel.json`):** `0` hits for `AIza`, `ghp_`, `gho_`, hardcoded Postgres credentials, `dangerouslySetInnerHTML`, `.innerHTML =`, or `eval(`.
- **Security headers & CORS (live):** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`; `https://finnews-blond.vercel.app` allowed, `https://evil.example.com` receives no `Access-Control-Allow-Origin` header.
- **SSRF & abuse protection:** `validate_public_http_url` blocks loopback/private/link-local/metadata IPs, non-HTTP(S) schemes, custom ports, and unsafe redirects; `1 MiB` request body cap; per-IP sliding-window middleware; PostgreSQL-backed atomic global `5/hr` manual refresh quota with truncated SHA-256 IP hashes.
- **Automation (`ingest.yml`):** Daily `30 2 * * *` (`02:30 UTC`) + weekly Monday `0 3 * * 1` (`03:00 UTC`), `concurrency.group: finnews-ingestion`, `timeout-minutes: 15`, `permissions: contents: read`. Verified live manual run `52531337485` (`completed/success` in `44.11 s`: `6` inserted, `4` skipped, `0` failed, `6` chunks + `6` embeddings).
- **Storage & retention:** `11,108,352` bytes / `1,073,741,824` bytes (**`1.03%`** of Neon `1 GB` branch logical limit; `warning_level: ok`). Retention windows: `90d` news, `730d` SEC, `180d` unlinked events, `30d` non-running runs; live dry-run showed `0` expired candidates.
- **Live E2E API latencies (22 endpoints):** `assistant_status` `330 ms`, `rag_status` `390 ms`, `economics` `1005 ms`, `reports` `1017 ms`, `companies` `1076 ms`, `events` `1197 ms`, `health_ready` `1202 ms`, `news` `1252 ms`, `health_live` `1712 ms`, `dense` `1957 ms`, `sparse` `2159 ms`, `hybrid` `3178 ms`, `rag_retrieve` `4271–4825 ms`, `sources_pipeline` `5997 ms` (all `HTTP 200`).

---

## 7. Issues Found & Resolution Status

| Severity | Finding | Status |
| --- | --- | --- |
| **High** | `FinNews CI` failed on `db5ab6c`/`228f719` due to `I001` import order in `0005_phase15_lifecycle_tables.py` | **Fixed** (re-verified `ruff check backend tests` = `0`) |
| **Medium** | `npm audit --omit=dev` flags `react-router` (`high`) / `react-router-dom` (`moderate`) `6.28.1` (breaking v7 upgrade) | Deferred (documented; SSR CVE does not apply to SPA) |
| **Medium** | `GITHUB_DISPATCH_TOKEN` unset on Render → manual refresh uses best-effort daemon thread | Documented honestly (stale-lock recovery active) |
| **Low** | `docs/API_DOCUMENTATION.md` listed `51` paths instead of `57` | **Fixed** |
| **Low** | `6` DevTools form-attribute notices across 5 secondary routes | Documented |
| **Low** | `ruff format --check` flags formatting drift in `33` existing files | Deferred (no logic impact; `ruff check` passes `0`) |
| **Low** | No `LICENSE` file in repository root | Documented (README omits license badge) |
| **Low** | SEBI RSS omits `pubDate` on doc #12 (`null_published_at: 1`) | Honest UI behavior (`Unavailable`) |
| **Info** | `backend/app/core/config.py` still reports `app_version="0.7.0"` / `app_phase="phase-7-research-engine"` | Deferred (changing breaks existing metadata expectations) |

---

## 8. Final Verdict

**`CONDITIONALLY READY`** — FinNews is live, secure against common web/SSRF/injection/quota risks, backed by verified data integrity and hybrid RAG/citation/abstention pipelines, and runs strictly within **₹0** free-tier limits. Remaining items (optional `GITHUB_DISPATCH_TOKEN`, `react-router-dom` v7 migration, larger labeled RAG benchmark, minor form-attribute polish, `LICENSE` file) are clearly documented and non-blocking.
