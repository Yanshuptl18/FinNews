# Phase 18 — Cloud Benchmark Deployment & Verification Report

**Date:** 2026-12-29  
**Deployment Commit:** `bd91385`  
**Live Frontend:** `https://finnews-blond.vercel.app/benchmark` (verified in real Chrome)  
**Live Backend:** `https://finnews-h33t.onrender.com` (Render Free, deploy `dep-dcpsi3p42hec73f9573g`, **`live`**)  
**Live Database:** Neon Free (`0006_phase18_benchmark_tables`, `25` tables, `17` prod docs & `22` prod sentiment rows untouched)  
**Verified Cost:** **`₹0`**

---

## 1. Completed & Verified Deployment Stages

| Stage | Status | Evidence |
| --- | --- | --- |
| **Stage 1:** DB schema (`0006`), APIs & coordinator | **Complete & Live** | SQLite `0001→0006→0005→0006` passed; Neon upgraded to `0006`; `164/164` pytest, `mypy 0`, `ruff 0`; Render `dep-dcpsi3p42hec73f9573g` live |
| **Stage 2:** Dedicated GH Actions worker (`sentiment-benchmark.yml`) | **Created & Pushed** | Manual `workflow_dispatch` only, HF weight cache, `timeout-minutes: 60`, `contents: read` |
| **Stage 3:** `/benchmark` frontend dashboard | **Complete & Live** | `typecheck 0`, `lint 0`, `vitest 9/9`, `build 0` (`BenchmarkPage` lazy chunk `23.67 kB`); live Chrome verified `0` errors / `0` failed requests |
| **Baseline Import:** Real Phase 16 data in Neon | **Complete & Live** | `phase16-baseline-tfns450` imported (`run_id=1`, `6` models, `9` metrics, `160` errors) |
| **Stage 4:** Cloud `smoke10` on GH Actions | **Complete (`success`)** | Run `52546877376`: all 6 models ran in cloud, cached `4.78 GB` HF weights (`hf-sentiment-models-v1`), `gemini-3.5-flash-lite` `9/9` (`1` transient fail) |
| **Stage 5:** Cloud `pilot30` on GH Actions | **Complete (`success`)** | Run `52547859563` (balanced `10/10/10`, post `174102a`): **`gemini-3.5-flash-lite` `0.8982`**, `prosus_finbert` `0.7338`, `finbert_tone` `0.6904`, `lexicon` `0.5463`, `cardiff` `0.3620`, `siebert` `1.000` (binary `n=20`) |
| **Real Corpus:** Cloud `finnews17` on GH Actions | **Complete (`success`)** | Run `52549446719`: `gemini-3.5-flash-lite` **`17/17`** (`0` errors, caught `fn-2` SEC fraud & `fn-12` SEBI defaulter recovery cert. as `negative`, `15/15` routine as `neutral`) |
| **Stage 6:** Cloud `full450` on GH Actions | **Ready (next PT quota reset)** | `57` Gemini requests used today (~`443/500` RPD left — run after midnight PT reset for one clean pass) |
| **Stage 7:** Live website verification | **Complete (read-only)** | Real Chrome verified desktop `1280×800` & mobile `390×844` on `/benchmark` |

---

## 2. Live API Verification Results (`https://finnews-h33t.onrender.com`)

| Endpoint / Check | Status | Result |
| --- | --- | --- |
| `GET /api/v1/benchmark/overview` | **`200`** | `8` candidates, `5` evaluated (incl. Siebert binary), `1` blocked Gemini, `0` failed, `trigger_configured: false`, `transformers_on_render: false`, `paid_fallback_enabled: false` |
| `GET /api/v1/benchmark/runs/1` | **`200`** | `phase16-baseline-tfns450` (`6` models, `9` metrics) |
| `GET /api/v1/benchmark/runs/1/errors?model_key=prosus_finbert` | **`200`** | `40` real error items |
| `GET /api/v1/benchmark/runs/1/export?format=csv` | **`200`** | `1,701` bytes valid CSV |
| `POST /api/v1/benchmark/runs/trigger` (unauth/unconfigured) | **`503`** | Safely refuses trigger until Render secrets are configured |
| `OPTIONS /api/v1/benchmark/runs/trigger` (CORS preflight) | **`200`** | `Access-Control-Allow-Headers: Accept, Accept-Language, Content-Language, Content-Type, X-Benchmark-Secret` |

---

## 3. Live Browser Verification (`https://finnews-blond.vercel.app/benchmark`)

- Sidebar displays **`Model Benchmark`** linking to `/benchmark`.
- Overview KPI strip renders real Neon data: `CANDIDATES: 8`, `EVALUATED: 5`, `PENDING / BLOCKED: 1`, `FAILED: 0`, `DATASET SIZE: 450`, `LATEST STATUS: Completed`.
- Trigger panel renders honestly with **`Awaiting Render secret setup`** badge, empty password input (`type="password"`), 8 checkboxes (`6` checked by default), and disabled **`Dispatch Cloud Benchmark`** button.
- Model Comparison Matrix displays exact real metrics (`Siebert` `0.9567` binary, `ProsusAI FinBERT` `0.6924`, `FinBERT Tone` `0.6456`, `CardiffNLP` `0.5868`, `Existing FinNews` `0.5163`).
- Charts (11 Recharts SVGs), 4 Confusion Matrices, Error Analysis Inspector, Run History, and JSON/CSV export buttons all rendered cleanly.
- **Console errors:** `0` | **Console warnings:** `0` | **Failed requests:** `0` (`19/19` returned `200`/`304`) | **Page-level horizontal overflow:** `0` on `1280×800` desktop & `390×844` mobile.
- Minor notes: `1` verbose DOM password-form hint + `1` DevTools form-attribute notice (`2` controls).

---

## 4. Required User Action to Enable Browser-Triggered Cloud Runs

Add these **two** private environment variables in **Render Dashboard → FinNews → Environment** (never commit or paste in chat):

1. `BENCHMARK_TRIGGER_SECRET` — strong random passphrase you will enter in `/benchmark` when triggering a cloud run.
2. `GITHUB_DISPATCH_TOKEN` — fine-grained GitHub PAT scoped **only** to `Yanshuptl18/FinNews` with **`Actions: Read and write`** permission (no repo contents write needed).

*(Optional: you can also trigger `FinNews Cloud Sentiment Benchmark` directly from GitHub → Actions → `Run workflow` using your existing `DATABASE_URL` and `GEMINI_API_KEY` secrets.)*
