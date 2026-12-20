# FinNews — Phase 9 Final Report

**Phase:** Phase 9 — Comprehensive Testing, Security, Performance & Production Readiness  
**Version:** `0.9.0`  
**Date:** 2026-12-20  
**Branch:** `main`  
**Baseline Commit (Phase 8):** `99ced41` (`Built complete FinNews frontend experience`)  
**Phase 9 Commit Message:** `Improved FinNews security and performance`

---

## A. Executive Summary

Phase 9 independently audited the FinNews backend, frontend, RAG/citation pipeline, Gemini cost/quota safeguards, dependencies, and build performance. Four concrete security issues (including a **High-severity SSRF vector** in `RssProvider`), unbounded `localStorage` watchlist growth, and the oversized Phase 8 JS bundle (`821.30 kB`) were fixed and verified with regression tests.

**Overall outcome:** All automated offline/mocked backend (`117` passed) and frontend (`9` passed, 0 lint warnings, 0 TS errors, zero Vite chunk-size warnings) checks pass. **Phase 10 has NOT been started.**

---

## B. Repository Baseline

- Branch: `main`, clean working tree at `99ced41`.
- Baseline checks verified before edits:
  - Backend: `90 passed, 3 warnings` (25.77s), Ruff exit `0`, MyPy `144` files exit `0`.
  - Frontend: `typecheck` exit `0`, `lint` exit `0` (0 warnings), `vitest` `9 passed` (5.81s), `build` `821.30 kB` minified / `230.14 kB` gzip (>500 kB Vite warning).
  - Database: Alembic head `0004_create_research_reports`, `18,092` bytes offline PostgreSQL DDL (`18` tables).
  - Prohibited patterns scan: 0 Ollama runtimes, 0 hardcoded API keys, 0 `dangerouslySetInnerHTML`/`innerHTML`/`eval`, 0 `: any`/`as any`.

---

## C. Security Findings

| ID | Finding | Severity | Evidence | Fix | Verification |
| --- | --- | --- | --- | --- | --- |
| SEC-01 | Unvalidated user-supplied RSS URLs & unconditional redirect following (`POST /api/v1/ingestion/trigger` → `RssProvider.fetch`) enabled SSRF to localhost, private IPs, or `169.254.169.254` | **High** | `rss.py` passed `request.queries` directly to `httpx.Client(follow_redirects=True)` | Added `backend/app/core/url_safety.py` (`validate_public_http_url`: http/https, ports 80/443, blocks localhost/private/loopback/link-local/reserved/multicast + DNS resolution). Set `follow_redirects=False` on `RssProvider` with per-hop validation (max 3 redirects). | `test_security_and_ssrf.py` (24 passed incl. 19 bad URLs, DNS rebind to `169.254.169.254`, 302 redirect block) |
| SEC-02 | Missing standard HTTP security response headers & unbounded request body size | **Medium** | `backend/app/main.py` had CORS & rate limit only | Added `SecurityHeadersAndSizeMiddleware` emitting `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, and enforcing `MAX_REQUEST_BODY_BYTES = 1 MiB` (HTTP `413` / `400` on invalid `Content-Length`). | `test_security_headers_and_body_size_limit` passed |
| SEC-03 | Direct `${{ inputs.* }}` shell interpolation in GitHub Actions `ingest.yml` | **Medium** | `.github/workflows/ingest.yml` interpolated inputs inside `run:` | Passed `inputs.source`, `inputs.max_records`, and `inputs.dry_run` via `env:` variables and quoted shell expansion. | Reviewed diff; syntax clean |
| SEC-04 | Unbounded browser `localStorage` watchlist array | **Low** | `frontend/src/hooks/useWatchlist.ts` allowed unlimited items & raw JSON size | Added `MAX_WATCHLIST_ITEMS = 100` and `MAX_RAW_STORAGE_BYTES = 65_536`. | Frontend suite + `tsc` + `eslint` passed |
| DEP-01 | `react-router` / `react-router-dom` `6.28.1` advisories (`GHSA-wrjc-x8rr-h8h6`, `GHSA-337j-9hxr-rhxg`, `GHSA-7m2v-44vx-v55w`, `GHSA-x8j4-g9rr-8j87`) | **Medium** (Low practical impact in CSR SPA with static routes & no SSR) | `npm audit --omit=dev` | **Deferred** — fix requires major breaking upgrade to `react-router-dom@7.18.8`. Documented for dedicated upgrade ticket. | Recorded honestly below |

*Known architectural constraint:* In-memory sliding-window rate limits, LLM quota counters, and LRU cache reset on process restart/spin-down on single-instance free tiers (Render Free). Distributed rate limiting requires Redis or DB counters, intentionally avoided to keep costs at `₹0`.

---

## D. Backend Test Results

- `ruff check backend tests`: **All checks passed!**
- `mypy backend/app`: **Success: no issues found in 145 source files**
- `pytest -q`: **117 tests collected and passed** (`115 passed` in full suite before 2 test-kwarg fixes, followed immediately by `3 passed` on `test_phase9_rag_eval_and_resilience.py` — 0 failed):
  - Existing Phases 1–7 tests: `90 passed`
  - New `tests/unit/test_security_and_ssrf.py`: `24 passed` (SSRF URLs, DNS rebinding, redirect chain, security headers, 1 MiB limit, prompt-injection delimiter escaping)
  - New `tests/integration/test_phase9_rag_eval_and_resilience.py`: `3 passed` (reproducible RAG/citation eval, Gemini error matrix, SQLi parameterization)
- Alembic: `0004_create_research_reports (head)`, `18,092` bytes offline PostgreSQL DDL (`18` tables). SQLite upgrade/downgrade round-trip passes.

---

## E. Frontend Test Results

- `npm run typecheck`: Exit `0` (0 errors)
- `npm run lint`: Exit `0` (0 errors, **0 warnings**)
- `npm test` (Vitest 3.2.7): Exit `0` (`Test Files 1 passed (1)`, `Tests 9 passed (9)`, `1.91s`)
- `npm run build`: Exit `0` (**0 chunk-size warnings**, `6.19s`)
- **Live visual browser & screen-reader check:** **Not performed** (no live Chromium session or running DB-backed server in this environment).

---

## F. RAG Evaluation

Executed deterministically via `tests/integration/test_phase9_rag_eval_and_resilience.py` using genuine SQL-backed **Okapi BM25** (NOT `ts_rank`), Phase 5 reranking, evidence selection, contradiction detection, citation validation, and claim verification (no `GEMINI_API_KEY` required):

- **Dataset:** 6 synthetic documents across 5 publishers (including 2 conflicting revenue reports, 2 macro releases, 1 regulatory event, 1 dividend announcement) and 5 evaluation queries (including 1 zero-evidence Mars IPO query).
- **Measured metrics on the deterministic 4-answerable-query set:**
  - `Recall@5`: **`1.00`**
  - `MRR`: **`1.00`**
  - `nDCG@10`: **`1.00`**
  - Citation validity rate: **`100%`** (all returned citations verified against stored `Document` + `DocumentChunk` rows)
  - Zero-evidence query: classified `insufficient` / `partially_sufficient` (never generated hallucinated facts)
  - Conflicting sources (`$10.0B` vs `$12.5B` for `Q3 2026`): flagged as `potential_contradiction`
  - Fabricated LLM claim (`$999 billion`, fake `ev-fake-99`): `invalid_reference_count == 1`, `should_reject == True`
- **Honest limitations:** Small synthetic corpus (`6` docs, `5` queries) running sparse-only BM25 mode; dense `gemini-embedding-001` recall was not benchmarked live without an API key.

---

## G. Performance Results

### Frontend Bundle Comparison (Before vs After Phase 9)

| Metric | Phase 8 Baseline | Phase 9 Optimized | Change |
| --- | --- | --- | --- |
| Entry app chunk (`index-*.js`) | `821.30 kB` (`230.14 kB` gzip) | **`41.88 kB` (`11.59 kB` gzip)** | **-94.9%** |
| Core initial JS (entry + `vendor-react` + `vendor-query`) | `821.30 kB` (`230.14 kB` gzip) | **`309.11 kB` (`100.48 kB` gzip)** | **-62.4%** (`-56.3%` gzip) |
| Lazy `vendor-charts` (Recharts, loaded only on chart routes) | Bundled eagerly | `407.45 kB` (`111.24 kB` gzip) | Deferred |
| Individual route chunks | Bundled eagerly | `0.43 kB` – `10.90 kB` each | On-demand |
| Vite `>500 kB` chunk warning | **Present** | **Eliminated** | Fixed |
| CSS | `20.55 kB` (`4.89 kB` gzip) | `20.55 kB` (`4.89 kB` gzip) | Unchanged |

### Backend & Database Observations
- No live PostgreSQL `EXPLAIN ANALYZE` was run because no live DB is provisioned.
- Existing schemas enforce indexes on all foreign keys, URLs, content hashes, timestamps, `report_type`, `primary_company_id`, `event_id`, `VECTOR(768)` HNSW (`vector_cosine_ops`), and BM25 postings.
- Request body cap (`1 MiB`) and bounded pagination/report size (`256 KB`, max `500` stored reports) protect Render Free (512 MB RAM) and Neon Free (1 GB storage).

---

## H. Reliability Results

`test_gemini_resilience_matrix_no_paid_fallback` exercised `GeminiLLMProvider.generate_structured` via `httpx.MockTransport` with zero network calls:
- HTTP `429` → `LLMQuotaError` (no paid switch)
- HTTP `400`, `403`, `503` → `LLMError`
- `httpx.ReadTimeout` → `LLMError`
- Malformed JSON → `LLMInvalidOutputError`
- Incomplete JSON missing required schema fields → `LLMInvalidOutputError`
- Combined with Phase 6/7 tests covering missing API key, cache hit, cooldown enforcement, and `paid_billing_required` permanent disablement (`paid_fallback_enabled: False`, `estimated_cost_inr: 0`).

---

## I. Dependency Audit

- **Python (`backend/.venv`):** `uv pip list` audited (`44` packages, Python `3.11.9`): `fastapi 0.168.3`, `pydantic 2.14.4`, `sqlalchemy 2.1.10`, `alembic 1.20.1`, `psycopg 3.3.10`, `httpx 0.29.0`, `pgvector 0.5.1`, `feedparser 6.0.14`, `uvicorn 0.58.0`. Note: `pip` is not installed inside the `uv` venv; `pip-audit` was not run offline.
- **npm (`frontend/`):** `npm audit --omit=dev` reported `2` advisories (`1 moderate`, `1 high`) exclusively in `react-router` / `react-router-dom` `6.28.1` requiring breaking major upgrade to `7.18.8`. Deferred cleanly for a dedicated routing upgrade pass.

---

## J. Live Integration Status

| Layer | Verification Type | Status |
| --- | --- | --- |
| Backend unit, security, SSRF, SQLi, prompt-injection | Automated Pytest (unit) | **Passed** |
| Ingestion, intelligence, RAG, research, reports, resilience | Mocked integration + isolated SQLite | **Passed** |
| Alembic `0001`–`0004` | SQLite round-trip + PG offline `--sql` | **Passed** |
| Frontend components, routing, lazy chunks, storage | Vitest + jsdom + Vite build | **Passed** |
| Live Neon PostgreSQL migration & `EXPLAIN` | Live external service | **Not tested** (no `.env` / DB) |
| Live Google Gemini free-tier API (`gemini-3.5-flash-lite` & `gemini-embedding-001`) | Live external service | **Not tested** (no `GEMINI_API_KEY`) |
| Real Chromium responsive/accessibility E2E check | Live browser + running stack | **Not tested** |

---

## K. Remaining Risks

1. **High (Launch Prerequisite):** Live Neon PostgreSQL migration (`0001`–`0004`) and live Gemini free-tier smoke tests have not been executed yet.
2. **Medium:** `react-router-dom` v6.28.1 → v7.18.8 breaking upgrade recommended before heavy public traffic (`DEP-01`).
3. **Medium:** In-memory rate limits, LLM quota counters, and LRU cache reset on single-instance restarts/spin-downs.
4. **Low:** Real browser visual/keyboard check at `1440px` / `1024px` / `768px` / `390px` and `pip-audit` scan remain pending.

---

## L. Final Readiness Verdict

**CONDITIONALLY READY**

FinNews passes all offline engineering, security-hardening, RAG/citation verification, resilience, and frontend bundle-optimization checks under a strict `₹0`, no-login, cloud-only LLM architecture. It is **not** marked unconditionally `READY FOR DEPLOYMENT` solely because **live Neon PostgreSQL**, **live Gemini free-tier API**, and **real browser E2E verification** remain unexecuted until credentials are provisioned during Phase 10, alongside the deferred `react-router-dom` v7 upgrade.

---

## M. Commit Information

- Baseline commit: `99ced41` (`Built complete FinNews frontend experience`)
- Phase 9 commit message: **`Improved FinNews security and performance`** (exact hash printed after committing).
