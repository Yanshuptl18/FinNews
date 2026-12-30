# Phase 19 — Gemini Free-Tier Model Comparison (FINAL)

**Date:** 2026-12-30  
**Prompt Version:** `phase17-gemini-v1` (identical system instruction, `RESPONSE_SCHEMA`, `temperature=0.0`, no RAG/web/external context across all Gemini models)  
**Verified Cost:** **`₹0`** (no billing enabled, no paid fallback)

---

## 1. Candidate Model Verification & Final Cloud Status

| Model ID | Free-Tier Pricing | Observed Free-Tier Quota | Per-Model Config | Final Cloud Result | Eligibility Verdict |
| --- | --- | --- | --- | --- | --- |
| **`gemini-3.5-flash-lite`** | `$0` input & output (free tier) | `~500 RPD` observed on project; `15 RPM` safe pacing | `maxOutputTokens=512`, `timeout=45s`, default thinking | **`450/450` completed** (`full450`: **`0.8755`** Macro F1, **`test_69`**: **`0.8990`**), `17/17` `finnews17`, `30/30` `pilot30` | **Completed & recommended primary cloud model** |
| **`gemini-3.8-flash`** | `$0` input & output (free tier) | Strict cap (~`20 RPD` / `5 RPM`) | `maxOutputTokens=1024`, `timeout=60s`, `thinkingLevel="LOW"` | `0/1` (`HTTP 429` in Stage A `52554653386`; `billing_required` boilerplate bug fixed in `270a705`) | **`blocked_quota_exhausted` / impractical for bulk 450** (~23 days at 20 RPD) |
| **`gemini-4-hydrogen`** | `$0` input & output (free tier) | Strict cap (~`20 RPD` / `5 RPM`) | `maxOutputTokens=1024`, `timeout=60s`, `thinkingLevel="LOW"` | `6/10` (`6/6` accurate on completed rows; `3× HTTP 503` + `1× 60s timeout`, `~149` thinking tok/sample) | **Too slow & unreliable on free tier for bulk sentiment** (`10.6–54.2 s` per doc) |

---

## 2. Measured Resource, Latency & Token Comparison

| Metric | **`gemini-3.5-flash-lite` (`full450`, `n=450`)** | `gemini-4-hydrogen` (`6/10` attempted) | `gemini-3.8-flash` (`0/1` attempted) |
| --- | ---: | ---: | ---: |
| Execution Status | **`completed` (`450/450`, `0` failures)** | `partial` (`6/10`; `3×503` + `1×timeout`) | `HTTP 429` on #1 |
| Median Latency | **`1,549.3 ms`** | `~28,000 ms` (`10.6–54.2 s`) | `N/A` |
| p95 Latency | `8,532.8 ms` | `~54,176 ms` | `N/A` |
| Prompt Tokens | **`87,614`** (`~194.7 / sample`) | `2,654` (`~442.3 / sample`) | `N/A` |
| Output Tokens | **`28,581`** (`~63.5 / sample`) | `342` (`+ ~149 thinking / sample`) | `N/A` |
| Total Tokens | **`116,195`** (`~258.2 / sample`) | `~4,000` (`~667 / sample`) | `N/A` |
| API Quota Errors (`429`) | `1` on Run `7` (#393, resumed cleanly post-reset); **`0` on Run `8`** | `0` | `1` |
| Actual Cost | **`₹0`** | **`₹0`** | **`₹0`** |

---

## 3. Root-Cause Fixes Delivered Across Phase 19

1. **Thinking-token & timeout fix (`cb4a176`):** Raised `maxOutputTokens` (`512` for `3.5-flash-lite`; `1024` for reasoning models `3.8-flash`/`4-hydrogen`), set `thinkingLevel="LOW"`, added per-model timeouts (`45s`/`60s`), classified `finishReason == "MAX_TOKENS"` as `truncated_output`, and logged `thoughtsTokenCount` + sanitized errors.
2. **HTTP `429` boilerplate bug fix (`270a705`):** Checked `status_code == 429` before matching `"billing"` so Google's standard 429 text (`"check your plan and billing details"`) never falsely triggers `billing_required`.
3. **Zero-waste checkpoint reuse (`cb4a176`):** Reused `30` `pilot30` predictions on Run `7` and `392` Run `7` predictions on Run `8` — **zero repeated API calls**.
4. **Stale-run recovery (`cb4a176`):** Heartbeat `lock_expires_at` (`95 min`), `if: cancelled() || failure()` finalizer, and Render recovery for `NULL`-lock runs idle `>65 min` (verified live on Neon Run `5`).

---

## 4. Qualitative Real FinNews Corpus (`finnews17`, Run `4`)

*(Qualitative only — no human-verified ground-truth labels; no F1 claimed.)*

| Doc | Source | `lexicon-v1` | `ProsusAI/finbert` | `finbert-tone` | `cardiff_roberta` | **`gemini-3.5-flash-lite`** |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| **`fn-12`** | **SEBI Defaulter / Market Manipulation Recovery Cert.** | `positive` *(bug)* | `neutral` | `neutral` | `neutral` | **`negative`** *(quotes "Defaulter, in the matter of Market Manipulation using social media")* |
| **`fn-2`** | **SEC `$68M` Fraud Enforcement** | `negative` | `negative` | `neutral` | `negative` | **`negative`** *(quotes "SEC Charges Broad Street Capital Markets...")* |
| `fn-1, 3–11, 13–17` | Routine SEC `10-K`/`8-K`, Fed, ECB, BoE, RBI, BIS | `neutral` | `neutral` | `neutral` | `neutral` | **`neutral` (`15/15`)** |

**Data-privacy note:** Google's free tier permits using submitted prompts to improve Google products — suitable for public financial news and filings only, never private or proprietary client data.
