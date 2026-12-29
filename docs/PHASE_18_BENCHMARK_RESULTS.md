# Phase 18 — Cloud Sentiment Benchmark Results

**Date:** 2026-12-29  
**Live Dashboard:** `https://finnews-blond.vercel.app/benchmark`  
**Active Stored Run:** `phase16-baseline-tfns450` (`run_id=1`, `execution_backend=phase16_imported`, `n=450` MIT dataset)  
**Production Sentiment Changes:** **`NONE`**

---

## 1. Currently Stored & Live-Displayed Results (Imported Phase 16 Measured Baseline)

| Model | Split | Accuracy | Macro F1 (95% CI) | Balanced Acc | MCC | Pos / Neg / Neu F1 | Median / p95 ms | Peak RAM | Tokens | Cost |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| **ProsusAI FinBERT** | `full_450` (`n=450`) | **`0.6933`** | **`0.6924`** (`0.65–0.73`) | **`0.6933`** | **`0.5450`** | `0.65 / 0.76 / 0.67` | `57.0 / 65.5` | `859 MB` | `N/A` | `₹0` |
| **FinBERT Tone** | `full_450` (`n=450`) | `0.6467` | `0.6456` (`0.60–0.69`) | `0.6467` | `0.4995` | `0.67 / 0.62 / 0.65` | `52.5 / 68.3` | `1178 MB` | `N/A` | `₹0` |
| **CardiffNLP RoBERTa** | `full_450` (`n=450`) | `0.5867` | `0.5868` (`0.54–0.63`) | `0.5867` | `0.4233` | `0.53 / 0.64 / 0.58` | `52.8 / 64.8` | `832 MB` | `N/A` | `₹0` |
| **Existing FinNews** | `full_450` (`n=450`) | `0.5333` | `0.5163` (`0.47–0.56`) | `0.5333` | `0.3622` | `0.49 / 0.48 / 0.58` | **`0.02 / 0.03`** | **`74 MB`** | `N/A` | `₹0` |
| **Siebert RoBERTa-Large** *(binary only)* | `binary_300` (`n=300`) | `0.9567` | `0.9567` (`0.93–0.98`) | `0.9567` | `0.9134` | `0.96 / 0.96 / N/A` | `210.7 / 249.8` | `1676 MB` | `N/A` | `₹0` |
| **Gemini 3.5 Flash-Lite** | Pending cloud run | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | Cloud API | `0` | `₹0` |
| **Gemini 3.8 Flash** | Pending cloud run | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | Cloud API | `0` | `₹0` |
| **Gemini 4 Hydrogen** | Pending cloud run | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | Cloud API | `0` | `₹0` |

*All 3 Gemini rows will automatically populate inside `/benchmark` once the user executes `FinNews Cloud Sentiment Benchmark` (`smoke10` → `pilot30` → `full450`) on GitHub Actions.*

---

## 2. Known Limitations & Pending Cloud Runs

1. **Browser trigger awaits 2 Render secrets:** `BENCHMARK_TRIGGER_SECRET` and `GITHUB_DISPATCH_TOKEN` are not yet set on Render (trigger endpoint honestly returns `HTTP 503` and UI shows `Awaiting Render secret setup`).
2. **GitHub Actions cloud stages 4–6 (`smoke10`, `pilot30`, `full450`):** Not yet dispatched during this session because the Antigravity GitHub and Vercel plugins required re-authentication and Render dispatch secrets are unset. Once configured/re-authenticated, triggering directly from `/benchmark` (or GitHub Actions UI) executes every model — including Gemini using GitHub's existing `GEMINI_API_KEY` secret — strictly in the cloud.
3. **Free-tier Gemini RPD pacing:** `gemini-3.5-flash-lite` (~`500 RPD` reported) fits `full450` in 1 day; `gemini-3.8-flash` and `gemini-4-hydrogen` (~`20 RPD` reported) require multi-day checkpointed runs or `smoke10`/`pilot30` evaluation.
4. **No live billing or paid fallback:** Verified `paid_fallback_enabled: false` and `cost_inr: 0.0` across all records.
