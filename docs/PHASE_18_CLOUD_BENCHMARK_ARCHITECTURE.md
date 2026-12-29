# Phase 18 — Cloud Sentiment Benchmark Architecture

**Date:** 2026-12-29  
**Deployment Commit:** `bd91385` (`Added cloud sentiment benchmark platform and dashboard`)  
**Target Cost:** **₹0** (Vercel Hobby + Render Free + GitHub Actions Free + Neon Free + Gemini Developer API Free Tier)

---

## 1. Architecture (Zero ML on Render Free / Zero Local PC Inference)

```text
Browser (Vercel Hobby: /benchmark)
  │  GET overview/runs/errors/export (public)
  │  POST /api/v1/benchmark/runs/trigger + X-Benchmark-Secret (ephemeral header, never localStorage)
  ▼
Render Free (FastAPI coordinator, 512 MB RAM — ZERO PyTorch/Transformers)
  │  Validates HMAC secret, allow-listed models, quota confirmation, single active run lock
  │  Writes benchmark_runs + benchmark_models rows to Neon PostgreSQL
  │  Dispatches .github/workflows/sentiment-benchmark.yml via GitHub REST workflow_dispatch API
  ▼
GitHub Actions Hosted Runner (ubuntu-latest, 16 GB RAM, CPU-only, HF weight cache)
  │  Executes lexicon, ProsusAI/finbert, finbert-tone, cardiff_roberta, siebert_roberta, Gemini free tier
  │  Reads DATABASE_URL + GEMINI_API_KEY strictly from GitHub Actions Secrets
  │  Persists live progress, deduplicated predictions, metrics, errors -> Neon PostgreSQL
  ▼
Neon Free PostgreSQL 18.7 (5 isolated benchmark_* tables — ZERO prod sentiment table changes)
```

---

## 2. Database Schema (`0006_phase18_benchmark_tables`, 25 total tables)

Isolated completely from `documents` (`17` rows untouched) and `sentiment_results` (`22` rows untouched):
1. `benchmark_runs` — Run UID, stage (`smoke10|pilot30|full450|finnews17`), dataset hash, status, progress, lock expiry, workflow run ID.
2. `benchmark_models` — Per-model status, token usage, peak RAM, download size, load time, license, cost (`₹0`), `UNIQUE(run_id, model_key)`.
3. `benchmark_predictions` — Sample-level label, latency, tokens, probabilities (`null` for Gemini), evidence phrase, rationale, `UNIQUE(run_id, model_key, sample_id)`.
4. `benchmark_metrics` — Aggregate Accuracy, Macro P/R/F1, 95% bootstrap CI, Weighted F1, Balanced Acc, MCC, per-class F1, latency, calibration (`null` for Gemini), confusion matrix, pairwise stats, `UNIQUE(run_id, model_key, split_name)`.
5. `benchmark_errors` — Misclassified excerpts, true/pred labels, error category, probabilities/rationale, `UNIQUE(run_id, model_key, sample_id)`.

---

## 3. Security & Cost Guardrails

- **No login/JWT/accounts:** Triggering requires `X-Benchmark-Secret` matched via `hmac.compare_digest` against Render's `BENCHMARK_TRIGGER_SECRET`.
- **Never stored in browser:** The `/benchmark` password input stays strictly in React memory state and clears after dispatch.
- **CORS preflight hardened:** `CORSMiddleware.allow_headers` permits `X-Benchmark-Secret` only from configured `CORS_ORIGINS`.
- **No overlapping runs & rate limiting:** Single active run (`HTTP 409 Conflict`), stale-lock auto-recovery (`45 min`), and per-IP sliding-window throttling (`4 req/min`).
- **GitHub token isolation:** `GITHUB_DISPATCH_TOKEN` lives strictly on Render (`actions:write` only); never exposed to browser or API responses.
- **Manual-only workflow:** `.github/workflows/sentiment-benchmark.yml` has **no cron schedule** (`workflow_dispatch` only, `concurrency.group: finnews-sentiment-benchmark`, `timeout-minutes: 60`, `permissions: contents: read`, HF model cache).
- **Estimated GitHub Actions cost:**
  - `smoke10`: ~`2–3 min`
  - `pilot30`: ~`3–5 min`
  - `full450` (transformers + `gemini-3.5-flash-lite` w/ 4.5 s pacing): ~`40–45 min`
  - Well within GitHub Free private repo allowance (**`2,000 min/month`**).
- **Production isolation:** `backend/app/intelligence/sentiment.py`, `backend/app/jobs/run_pipeline.py`, `backend/app/models/intelligence.py`, and `.github/workflows/ingest.yml` remain **completely unchanged**.
