# Phase 17 — Gemini Free-Tier vs. FinBERT Financial Sentiment Benchmark

**Date:** 2026-12-29  
**Audited Base Commit:** `2a41933` (`Phase 16 financial sentiment benchmark`)  
**Dataset Reused (Unchanged):** `backend/evaluation/sentiment/data/tfns_splits_450.json` (`zeroshot/twitter-financial-news-sentiment`, MIT License, `n=450`: `150` positive / `150` negative / `150` neutral; `dev=315`, `val=66`, `test=69`; `0` duplicates, `0` leakage)  
**Qualitative Corpus Reused (Unchanged):** `backend/evaluation/sentiment/data/finnews_corpus_17.json` (`17` live official documents, `requires_human_owner_review`)  
**Production Changes Made:** **`NONE`** (zero changes to `sentiment.py`, `run_pipeline.py`, DB schema, Neon, Render, Vercel, or `ingest.yml`)

> **Final Decision Category:** **`Insufficient data or API quota to make a conclusion`** (specifically: **`blocked_no_api_key`** — `GEMINI_API_KEY` is not present in the local evaluation environment, so **0 live Gemini API calls** were executed and **zero Gemini scores were fabricated**).

---

## 1. Live Model Verification Status (`2026-12-29`)

Verified against official `ai.google.dev` documentation (`models`, `pricing`, `rate-limits`). **Live per-project access and quota remain unverified until `GEMINI_API_KEY` is provided locally.**

| Candidate Model ID | Public Free-Tier Pricing Verified? | Reported Free-Tier Defaults (Verify in AI Studio) | Local Execution Status |
| --- | :---: | --- | --- |
| `gemini-3.5-flash-lite` | **Yes** (`$0` input/output on free tier; context caching paid-only) | `15 RPM`, `500 RPD`, `250K TPM` *(may vary by project)* | `blocked_no_api_key` |
| `gemini-3.8-flash` | **Yes** (`$0` input/output on free tier) | `5 RPM`, `20 RPD`, `250K TPM` *(450 samples ≈ 23 days)* | `blocked_no_api_key` |
| `gemini-4-hydrogen` | **Yes** (`$0` input/output + implicit caching on free tier) | `5 RPM`, `20 RPD`, `250K TPM` *(450 samples ≈ 23 days)* | `blocked_no_api_key` |

---

## 2. Numerical Comparison Table (`n=450`, Preserved Phase 16 + Honest Gemini Status)

| Model | Accuracy | Macro F1 | Macro F1 95% CI | Positive F1 | Negative F1 | Neutral F1 | Median Latency | p95 Latency | API Cost |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **ProsusAI FinBERT** | **`0.6933`** | **`0.6924`** | `0.6499–0.7332` | `0.6515` | **`0.7550`** | **`0.6707`** | `57.04 ms` | `65.52 ms` | `₹0` |
| **FinBERT Tone** | `0.6467` | `0.6456` | `0.6007–0.6881` | **`0.6718`** | `0.6167` | `0.6484` | `52.48 ms` | `68.31 ms` | `₹0` |
| **CardiffNLP RoBERTa** | `0.5867` | `0.5868` | `0.5401–0.6299` | `0.5328` | `0.6444` | `0.5833` | `52.85 ms` | `64.79 ms` | `₹0` |
| **FinNews Lexicon** (`v1`) | `0.5333` | `0.5163` | `0.4712–0.5622` | `0.4887` | `0.4834` | `0.5769` | **`0.017 ms`** | **`0.032 ms`** | `₹0` |
| **Gemini 3.5 Flash-Lite** | `N/A` *(blocked)* | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `₹0` (`0` calls) |
| **Gemini 3.8 Flash** | `N/A` *(blocked)* | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `₹0` (`0` calls) |
| **Gemini 4 Hydrogen** | `N/A` *(blocked)* | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `₹0` (`0` calls) |

*Note on probability metrics:* For Gemini models, `ROC-AUC`, `Log Loss`, `Brier Score`, and `ECE` are strictly marked **`N/A`** because structured JSON text responses do not provide calibrated class probabilities.

### Strict Held-Out `test` Split (`n=69`, Phase 16 Reference)
- `ProsusAI FinBERT`: `0.6157` Macro F1 (`0.6232` Acc)
- `FinBERT Tone`: `0.6018` Macro F1
- `CardiffNLP RoBERTa`: `0.5868` Macro F1 (`0.5942` Acc)
- `FinNews Lexicon`: `0.4955` Macro F1 (`0.5217` Acc)
- `Gemini` candidates: `N/A` (`blocked_no_api_key`)

---

## 3. Ready-to-Run Resumable Evaluation Harness

Implemented and unit-tested in `backend/evaluation/sentiment/gemini_benchmark.py` (with zero secret exposure and `x-goog-api-key` header auth):

```powershell
# Set your Gemini Developer API free-tier key in this shell session ONLY (never commit):
$env:GEMINI_API_KEY = "<your-free-tier-key>"

# Stage A: 10-example smoke test (all 3 candidates)
backend\.venv\Scripts\python.exe backend\evaluation\sentiment\gemini_benchmark.py --stage smoke10 --pacing-seconds 13

# Stage B: 30-example pilot + token/quota projection for 450
backend\.venv\Scripts\python.exe backend\evaluation\sentiment\gemini_benchmark.py --stage pilot30 --models gemini-3.5-flash-lite --pacing-seconds 4.5

# Stage C: Full 450-example resumable benchmark + 17-doc FinNews qualitative audit
backend\.venv\Scripts\python.exe backend\evaluation\sentiment\gemini_benchmark.py --stage full450 --models gemini-3.5-flash-lite --pacing-seconds 4.5
backend\.venv\Scripts\python.exe backend\evaluation\sentiment\gemini_benchmark.py --stage finnews17 --models gemini-3.5-flash-lite --pacing-seconds 4.5
```

- Automatically saves resumable state in `gemini_checkpoint.json` after every request.
- Skips already-completed `sample_id` rows on rerun (prevents duplicate API calls).
- Hard-stops cleanly on `billing_required`, `blocked_unavailable` (`404`), `permission_denied` (`403`), or `daily_quota_exhausted` (`429`).

---

## 4. Answers to Phase 17 Questions (Honest Status)

1. **Is Gemini better than ProsusAI FinBERT?** *Undetermined — blocked by missing local `GEMINI_API_KEY`.*
2. **Which Gemini model performs best?** *Undetermined — `gemini-3.5-flash-lite` is the only candidate whose reported free-tier RPD (`500/day`) fits all `450` examples in a single day.*
3. **Does Gemini outperform the existing lexicon classifier?** *Undetermined without live API predictions.*
4. **Does Gemini reasoning improve classification?** *Undetermined without live API predictions.*
5. **Best balance of accuracy, reliability, latency, and cost today?** **`ProsusAI/finbert`** remains the best **measured** 3-class model (`0.6924` Macro F1, `57 ms` CPU, `₹0` offline batch) until Gemini runs complete.
6. **Architecture recommendation today:** Retain **Option C** from Phase 16 (offline batch `ProsusAI/finbert` in GitHub Actions + `lexicon-v1` fallback on Render Free + Gemini for RAG/research/explanations), and revisit after running `gemini_benchmark.py` with `GEMINI_API_KEY`.
