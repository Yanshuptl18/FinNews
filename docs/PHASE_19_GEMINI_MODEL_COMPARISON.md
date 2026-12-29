# Phase 19 — Gemini Free-Tier Model Comparison

**Date:** 2026-12-29  
**Prompt Version:** `phase17-gemini-v1` (identical system instruction, `RESPONSE_SCHEMA`, `temperature=0.0`, no RAG/web/external context across all Gemini models)  
**Verified Cost:** **`₹0`** (no billing enabled, no paid fallback)

---

## 1. Candidate Model Verification & Live Cloud Behaviour

| Model ID | Free-Tier Pricing | Observed Free-Tier Quota | Per-Model Config (`cb4a176` / `270a705`) | Cloud Result | Eligibility Verdict |
| --- | --- | --- | --- | --- | --- |
| **`gemini-3.5-flash-lite`** | `$0` input & output (free tier) | High RPD (`~500 RPD` observed on project; `15 RPM` safe pacing) | `maxOutputTokens=512`, `timeout=45s`, default thinking | **`392/450`** (`0` errors until sample #393 `HTTP 429 daily_quota_exhausted`), `17/17` `finnews17`, `30/30` `pilot30` | **Primary eligible Gemini model** |
| **`gemini-3.8-flash`** | `$0` input & output (free tier) | Strict cap (~`20 RPD` / `5 RPM`) | `maxOutputTokens=1024`, `timeout=60s`, `thinkingLevel="LOW"` | `0/1` (`HTTP 429` in Stage A `52554653386`; previously mislabelled `billing_required` by `"plan and billing details"` boilerplate — fixed in `270a705`) | **`blocked_quota_exhausted` / impractical for bulk 450** (~23 days at 20 RPD) |
| **`gemini-4-hydrogen`** | `$0` input & output (free tier) | Strict cap (~`20 RPD` / `5 RPM`) | `maxOutputTokens=1024`, `timeout=60s`, `thinkingLevel="LOW"` | `6/10` (`6/6` accurate on completed rows; `3× HTTP 503` + `1× 60s timeout`), `~149` thinking tok/sample | **Too slow & unreliable on free tier for bulk sentiment** (`10.6–54.2 s` per doc) |

---

## 2. Measured Resource, Latency & Token Comparison

| Metric | `gemini-3.5-flash-lite` (`n=392`) | `gemini-4-hydrogen` (`n=6` completed / `10` attempted) | `gemini-3.8-flash` (`n=0`) |
| --- | ---: | ---: | ---: |
| Success Rate | **`99.7%`** (`392/393` attempted; stopped cleanly on RPD `429`) | `60.0%` (`6/10`; `3×503` + `1×timeout`) | `0%` (`HTTP 429` on #1) |
| Median Latency | **`1,726.4 ms`** | `~28,000 ms` (`10.6–54.2 s` range) | `N/A` |
| p95 Latency | `8,615.2 ms` | `~54,176 ms` | `N/A` |
| Mean Latency | `3,123.1 ms` | `29,665.9 ms` | `N/A` |
| Prompt Tokens / Sample | `~195.2` (`76,530` total) | `~442.3` (`2,654` total) | `N/A` |
| Output + Thoughts Tokens / Sample | `~63.3` out (`24,825` total; `101,355` grand total) | `~68` out + **`~149` thinking** (`~667` total/sample) | `N/A` |
| Actual Cost | **`₹0`** | **`₹0`** | **`₹0`** |

---

## 3. Root-Cause Fixes Delivered in Phase 19

1. **Thinking-token & timeout fix (`cb4a176`):** Raised `maxOutputTokens` (`512` for `3.5-flash-lite`; `1024` for reasoning models `3.8-flash` / `4-hydrogen`), set `thinkingLevel="LOW"` (`"MINIMAL"` is rejected by both reasoning models), added per-model timeouts (`45s` / `60s`), detected `finishReason == "MAX_TOKENS"` as `truncated_output`, and logged `thoughtsTokenCount` + sanitized errors to stdout.
2. **HTTP `429` boilerplate bug fix (`270a705`):** Moved `status_code == 429` handling **above** substring checking `"billing"` inside `classify_http_error()`, preventing Google's standard 429 text (`"check your plan and billing details"`) from falsely triggering `billing_required`.
3. **Zero-waste checkpoint reuse (`cb4a176`):** Added `--reuse-from-run-uid` matching `dataset_hash`, `model_key`, `sample_id`, and `prompt_version`. Saved `30` real Gemini calls on Run `7` and enables resuming the remaining `58` samples in ~`6 min` after PT midnight reset.
4. **Stale-run recovery (`cb4a176`):** Worker now sets and refreshes `lock_expires_at` (`95 min`), GitHub Actions runs an `if: cancelled() || failure()` finalizer, and Render's `_recover_stale_runs()` recovers `NULL`-lock runs idle `>65 min` (verified live: Neon Run `5` transitioned from `running` to `stale_recovered`).

---

## 4. Qualitative Evaluation — Real FinNews Corpus (`finnews17`, Run `4`)

*(Qualitative only — no human-verified ground-truth labels; no F1 claimed.)*

| Doc | Source | `lexicon-v1` | `ProsusAI/finbert` | `finbert-tone` | `cardiff_roberta` | **`gemini-3.5-flash-lite`** |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| **`fn-12`** | **SEBI Defaulter / Market Manipulation Recovery Cert.** | `positive` *(bug)* | `neutral` | `neutral` | `neutral` | **`negative`** *(quotes "Defaulter, in the matter of Market Manipulation using social media")* |
| **`fn-2`** | **SEC `$68M` Fraud Enforcement** | `negative` | `negative` | `neutral` | `negative` | **`negative`** *(quotes "SEC Charges Broad Street Capital Markets...")* |
| `fn-1, 3–11, 13–17` | Routine SEC `10-K`/`8-K`, Fed, ECB, BoE, RBI, BIS | `neutral` | `neutral` | `neutral` | `neutral` | **`neutral` (`15/15`)** |

**Data-privacy note:** Google's free tier permits using submitted prompts to improve Google products — suitable for public financial news/filings only, never private/proprietary client data.
