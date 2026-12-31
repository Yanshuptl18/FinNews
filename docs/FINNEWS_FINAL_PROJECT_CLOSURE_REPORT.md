# FinNews — Final Project Closure Report

**Project:** FinNews — Real-Time Global Financial Intelligence & AI Research Platform  
**Date:** 2026-12-31  
**Repository:** https://github.com/Yanshuptl18/FinNews (`main`)  
**Audited Code Commit:** `9d88b239e1eb4a593ef0ce53e044fd1f976c3c08`  
**Status:** **DEVELOPMENT COMPLETE & FEATURE-FROZEN**  
**Release Decision:** **RELEASE READY WITH DOCUMENTED LIMITATIONS**

---

## 1. Project Overview

FinNews is an independent, full-stack financial intelligence and AI research platform built from scratch with a strict **₹0.00 operating cost target**. It ingests public financial news, central bank communications, regulatory releases, SEC corporate filings (`10-K`, `10-Q`, `8-K`, `20-F`, `6-K`), and macroeconomic series; structures them into a provenance-preserving PostgreSQL + `pgvector` knowledge base; and delivers evidence-grounded research using hybrid RAG and Google Gemini Developer API free-tier inference.

Core non-negotiable constraints maintained throughout delivery:
- Completely independent codebase and database history.
- **₹0.00** operating cost — no paid APIs, paid hosting, or automatic billing fallbacks (`paid_fallback_enabled: false`).
- Cloud LLM inference only (`local_llm_enabled: false`, no Ollama, no local generative model).
- Public application with **no login, signup, JWT, or user accounts** (`localStorage` watchlists only).

---

## 2. Final Architecture

- **Data Ingestion & Automation (GitHub Actions):** `ingest.yml` runs daily at `02:30 UTC` (`08:00 IST`) for RSS/SEC/GDELT ingestion, embeddings, and retention cleanup (plus Monday `03:00 UTC` macro refresh). Retention cleanup defers deletions whenever a `rag_eval_runs` row holds an unexpired running lock.
- **Backend API (Render Free, FastAPI):** Exposes **70 live OpenAPI paths** covering health, source catalog/lifecycle, `5/hr` manual refresh coordination, news/macro APIs, entity/event/sentiment intelligence, pgvector/BM25/RRF retrieval, citation/contradiction verification, grounded Gemini assistant, research engine, and benchmark exports.
- **Database (Neon Free, PostgreSQL `18.7` + `pgvector 0.8.7`):** `30` public tables (`21 MB` used), Alembic head **`0008_phase21_abstention_source`**, HNSW vector index `ix_document_chunks_embedding_hnsw` over `vector(768)` embeddings, plus SQL Okapi BM25 tables (`bm25_terms`, `bm25_postings`).
- **Frontend SPA (Vercel Hobby, React 18 + Vite 6 + TypeScript):** Responsive dark/light dashboard, news/events/companies/macro/research pages, assistant UI, `localStorage` watchlist, `/benchmark` sentiment evaluation dashboard, and `/rag-benchmark` RAG evaluation dashboard.
- **Cloud Evaluation Workers (GitHub Actions):** `rag-evaluation.yml` and `sentiment-benchmark.yml` isolate heavy benchmarking from Render Free (`512 MB` RAM).

---

## 3. Technology Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React 18, Vite 6, TypeScript 5.6, Tailwind CSS 3, React Router 6, TanStack Query 5, Axios, Recharts, Lucide React |
| Backend | Python 3.11, FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2, Alembic, HTTPX, feedparser, psycopg v3 |
| Database | PostgreSQL `18.7` (Neon Free), pgvector `0.8.7` (`vector(768)`, HNSW) |
| AI & Retrieval | Gemini Developer API (`gemini-3.5-flash-lite`, `gemini-embedding-001` 768d), SQL Okapi BM25, Adaptive Dynamic RRF (`2.0:0.5` / `1.0:1.0`) |
| Sources (`13` enabled) | SEBI, RBI (3 feeds), Fed, SEC Press Releases, ECB, BoE, BIS (2 feeds), SEC EDGAR (`10-K`/`10-Q`/`8-K`/`20-F`/`6-K`), World Bank Open Data, GDELT DOC v2 (optional FRED) |
| Verification | Pytest (`202`), Ruff, MyPy (`156` files), Vitest (`9`), ESLint, TypeScript (`tsc -b`), Vite build |
| Cloud Infrastructure | Vercel Hobby, Render Free, Neon Free, GitHub Actions |

---

## 4. Phase 20–25 Completion Summary

| Phase | Neon Run | Key Deliverable | Verified Outcome |
| --- | ---: | --- | --- |
| Phase 20 | `2` | Automated real-world RAG evaluation framework & `/rag-benchmark` dashboard | Baseline on `25` live docs, `36` queries (`254/254` citations, `10` gate FNs identified) |
| Phase 21 | `4` | Reranker weight tuning, subquery embedding cache, pre-LLM abstention gate | Gate `TP=13, TN=23, FP=0, FN=0`; reranked `nDCG@10` rose `0.8675 → 0.9161` |
| Phase 22 | `5` | Large-scale `182`-doc corpus, `84`-query `v2` benchmark, paired bootstrap stats | `hybrid_rrf=0.8923`, `657/657` citations, unseen traps surfaced temporal & detail gaps |
| Phase 23 | `6` | SEC `20-F`/`6-K` (`INFY`, `HDB`, `WIT`), strict `published_at` temporal check, weighted RRF sweep | `194` docs, `112` queries, `856/856` citations, `faith=0.9878`, `TP=35, TN=75, FP=1, FN=1` |
| Phase 24 | `7` | Soft recency boost (`cmp-us-banks`), intent-aware adaptive dynamic RRF promoted | `200` docs, `122` queries, `adaptive_dynamic=0.9322` (`#1`), `948/948` citations, `faith=0.9952` |
| Phase 25 | `8` | Multi-company filing constraint preservation (`cmp-adr-20f`), abstention generalization, retention deferral lock | `200` docs, `133` queries, `cmp-adr-20f`: `0.1310 → 0.9419`, `reranked=0.9245` (`>` `hybrid_rrf`), `TP=44, TN=87, FP=0, FN=2`, `1,034/1,034` citations |

*(Run `1` failed early during Phase 20 harness setup and is preserved in Neon for audit transparency. Run `3` was an intermediate Phase 21 check superseded by Run `4`.)*

---

## 5. Final Benchmark Metrics (Verified from Neon DB)

### Retrieval Mode Progression (Answerable Queries Only)
| Run (Phase) | `n` | `dense_only` `nDCG@10` | `sparse_bm25` `nDCG@10` | `hybrid_rrf` `nDCG@10` | `hybrid_rrf_reranked` `nDCG@10` | `adaptive_dynamic` `nDCG@10` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Run `2` (P20) | 23 | 0.9507 | 0.8724 | 0.9369 | 0.8675 | — |
| Run `4` (P21) | 23 | 0.9507 | 0.8724 | 0.9369 | 0.9161 | — |
| Run `5` (P22) | 60 | 0.9188 | 0.8612 | 0.8923 | 0.8887 | — |
| Run `6` (P23) | 76 | 0.9242 | 0.8703 | 0.9162 | 0.9054 | — |
| Run `7` (P24) | 82 | 0.9227 | 0.8726 | 0.9188 | 0.9103 | **0.9322** |
| **Run `8` (P25)** | **87** | **0.9295** | **0.8700** | **0.9213** | **0.9245** | **0.9309** |

### Grounding, Citations & Abstention (Run `8`, `finnews-live-200-v5`)
- **Dataset & Snapshot:** `133` queries (`87` answerable, `46` traps), `corpus_snapshot_hash = 31e58f2d399449e3`, `corpus_drift_detected = false`.
- **Latency (`hybrid_rrf_reranked`):** median `2,210.68 ms`, p95 `3,702.32 ms` (`dense_only`: `199.91 / 392.11 ms`; `sparse_bm25`: `591.25 / 595.08 ms`; `hybrid_rrf`: `799.21 / 1,181.77 ms`).
- **Statistical Significance (`paired_stats`, Holm-Bonferroni):** `hybrid_rrf` vs `sparse_bm25`: `ΔnDCG@10 = +0.0514`, `p_holm = 0.0176` (`< 0.05`).
- **Pre-LLM Abstention Gate:** `TP=44`, `TN=87`, `FP=0`, `FN=2` (`Recall = 95.65%`, `Precision = 100.00%`, `Over-abstention = 0.00%`). Split recalls: `seen=12/12`, `unseen=12/12`, `v3_unseen=11/12`, `v4_unseen=4/4`, frozen `v5_unseen=5/6`.
- **Zero-Hallucination Check:** Both remaining gate FNs (`v3-abs-01`, `v5-abs-01`) were honestly refused by the LLM (`faithfulness = 1.0`).
- **Citations:** `1,034 / 1,034` (`100.0%` DB-verified valid).
- **Judge (`89/89` scored, single-family Gemini free tier):** `faithfulness = 0.9910`, `relevance = 0.9966`, `completeness = 0.9764`, zero scores `< 0.8`.
- **Errors:** `0` `skipped_quota`, `0` `provider_error`, `0` `failed_queries`.

---

## 6. Test & Verification Results (`2026-12-31`, Commit `9d88b23`)

| Check | Result | Notes |
| --- | --- | --- |
| `ruff check backend tests` | **PASS** | `All checks passed!` (`0` errors) |
| `mypy --config-file pyproject.toml backend\app` | **PASS** | `Success: no issues found in 156 source files` |
| `pytest -q` | **PASS** | **`202 passed, 9 warnings in 46.10s`** (Starlette `httpx` & Alembic deprecation warnings only) |
| Frontend `npm run typecheck` | **PASS** | `0` errors |
| Frontend `npm run lint` | **PASS** | `0` errors |
| Frontend `npm test -- --run` | **PASS** | **`9/9` passed** (`4.59s`) |
| Frontend `npm run build` | **PASS** | Built in `5.97s` (`dist/assets/index-ynCBZCh6.js` `43.63 kB`) |
| Render `/api/v1/health/live`, `/ready`, `/health`, `/assistant/status` | **PASS** | All `HTTP 200`; DB verified; `paid_fallback_enabled: false`; `local_llm_enabled: false` |
| Live OpenAPI schema (`/openapi.json`) | **PASS** | **`70` public paths** |
| Vercel `/`, `/rag-benchmark`, `/benchmark` | **PASS** | All `HTTP 200` |
| Neon read-only DB inspection | **PASS** | `30` tables, `21 MB`, Alembic `0008_phase21_abstention_source`, `200/200` embedded chunks |

---

## 7. Deployment Information

| Component | Provider | Identifier / URL | Verified Live Commit |
| --- | --- | --- | --- |
| Frontend SPA | Vercel Hobby | https://finnews-blond.vercel.app (`dpl_FRGf3GVw4SFiM45Y8rqfii2MVTNL`, `READY`) | `9d88b23` |
| Backend API | Render Free | https://finnews-h33t.onrender.com (`dep-dcr3io8m7kps73aq42tg`, `live`) | `9d88b23` |
| Database | Neon Free | `finnews` (`neondb`, PostgreSQL `18.7`, `pgvector 0.8.7`, `21 MB`) | Alembic `0008_phase21_abstention_source` |
| Automation | GitHub Actions | `ci.yml`, `ingest.yml`, `rag-evaluation.yml`, `sentiment-benchmark.yml` | `main` |

All three surfaces (GitHub `main`, Render, Vercel) are in exact commit lockstep.

---

## 8. Cost Verification

- **Operating Cost:** **₹0.00 / month** across Vercel Hobby, Render Free, Neon Free, GitHub Actions free allowance, and Google Gemini Developer API free tier.
- **No Paid Fallback:** Verified live via `/api/v1/assistant/status` (`paid_fallback_enabled: false`, `provider_context_caching_enabled: false`, `local_llm_enabled: false`).
- **Evaluation Spend:** All 8 persisted `rag_eval_runs` record `cost_inr = 0` (Run `8` consumed `333,045` free-tier tokens total).
- **Free-Tier Disclaimer:** Free tiers carry RPM/TPM/RPD, RAM (`512 MB`), cold-start (~50–60 s), storage, and monthly runner-minute limits and are not guaranteed to remain free indefinitely.

---

## 9. Known Limitations

1. **Metadata-only SEC filings:** Full SEC filing text (financial statements, footnotes, tables) is not ingested under the ₹0 storage footprint; numeric filing questions are abstained rather than fabricated.
2. **3-letter ticker gap (`v3-abs-01`):** `_PROPER_NOUN_TOKEN_RE` requires `4+` characters, so 3-letter all-caps tickers like `TCS` rely on LLM refusal rather than pre-LLM gating (`faithfulness = 1.0` in Run `8`).
3. **Metadata-only phrase edge case (`v5-abs-01`):** Terms absent from metadata titles (e.g., `"gross margin"`) can bypass pre-LLM gating if a snippet document enters top-`k`; Run `8` still refused cleanly (`llm_abstained`, `faithfulness = 1.0`).
4. **Multi-company 10-Q ranking (`cmp-bigtech-10q`):** Scored `0.7502` on `hybrid_rrf_reranked` vs `1.0000` on `hybrid_rrf` (`R@10 = 0.60`, `sufficient`).
5. **Single-family LLM judge:** Automated RAG judge scores (`89/89`) originate from Gemini free tier (`single-family`); manual spot-auditing is recommended for external publication.
6. **Best-effort manual refresh:** `GITHUB_DISPATCH_TOKEN` is unset, so manual button triggers run in a Render daemon thread protected by `lock_expires_at` recovery.
7. **`.env.example` doc drift:** `.env.example` still shows `SEC_EDGAR_FORM_TYPES=10-K,10-Q,8-K` and omits `RRF_DYNAMIC_ENABLED`; code defaults are `10-K,10-Q,8-K,20-F,6-K` and `true`. Left untouched to honor feature freeze.
8. **Deferred dependencies & licensing:** `react-router-dom` v6→v7 major upgrade is deferred; no explicit `LICENSE` file is present; 4 pre-existing untracked historical reports remain in `docs/` (`ANTIGRAVITY_INTEGRATION_SETUP_REPORT.md`, `PHASE_12_INGESTION_AND_RAG_VERIFICATION_REPORT.md`, `PHASE_13_DATA_QUALITY_AND_RAG_RELIABILITY_REPORT.md`, `RAG_DENSE_RETRIEVAL_FIX_REPORT.md`).
9. **Deprecation warnings:** Non-blocking Starlette `TestClient` and Alembic `path_separator` warnings remain under the feature freeze.

---

## 10. Final Git Commit & Release State

- **Frozen Code Baseline:** `9d88b23` (code unchanged since `26db7f6`; this closure pass commits documentation only).
- **Release Decision:** **`RELEASE READY WITH DOCUMENTED LIMITATIONS`**
- **Project State:** **Development complete and feature-frozen.** FinNews is verified, deployed, documented, and ready to showcase in portfolios and technical interviews.
