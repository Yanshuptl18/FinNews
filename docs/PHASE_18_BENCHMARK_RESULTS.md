# Phase 18 — Cloud Sentiment Benchmark Results (Live Cloud Verified)

**Date:** 2026-12-29  
**Live Dashboard:** `https://finnews-blond.vercel.app/benchmark`  
**Verified Cost:** **`₹0`** (zero paid APIs, zero billing enabled, zero Transformers on Render Free, zero local PC inference)  
**Production Sentiment Changes:** **`NONE`**

---

## 1. Live Cloud Benchmark Runs Executed on GitHub Actions (`sentiment-benchmark.yml`)

| Run ID (Neon) | Workflow Run | Stage | Status | Highlights |
| --- | --- | --- | --- | --- |
| `1` | `phase16-baseline-tfns450` | `full450` | `completed` | Imported real Phase 16 CPU baseline (`n=450` MIT dataset) |
| `2` | `52546877376` (`bench-gha-52546877376`) | `smoke10` | `partially_completed` *(workflow `success`)* | All 6 models executed live on GH Actions; cached **4.78 GB** HF model weights (`hf-sentiment-models-v1`); `gemini-3.5-flash-lite` got `9/9` (`1` transient failure). Exposed unbalanced `full_rows[:n]` bug (fixed in `174102a`!). |
| `3` | `52547859563` (`bench-gha-52547859563`) | **`pilot30` (balanced `10/10/10`)** | **`completed`** *(workflow `success`)* | **First head-to-head balanced cloud comparison including `gemini-3.5-flash-lite` (`30/30` success, `0` quota errors, `7,649` tokens, `₹0`)!** |
| `4` | `52549446719` (`bench-gha-52549446719`) | **`finnews17` (real official corpus)** | **`completed`** *(workflow `success`)* | **`17/17` (`0` failed, `5,486` tokens, `₹0`) — caught BOTH `fn-2` (SEC `$68M` fraud) AND `fn-12` (SEBI Market Manipulation Defaulter Recovery Cert.) as `negative`, and all `15/15` routine filings/central-bank releases as `neutral`!** |
| `5` | `52549477115` (`bench-gha-52549477115`) | `smoke10` (`3.8-flash`, `4-hydrogen`) | `stale_recovered` | Cancelled in Phase 18; auto-recovered in Phase 19 (`cb4a176`). Replaced by Phase 19 Stage A (`52554653386`) and full cloud benchmark Run `7` (`52557693438`, `docs/PHASE_19_FULL_CLOUD_SENTIMENT_BENCHMARK.md`). |

---

## 2. Live Balanced `pilot30` Comparison (`10` pos / `10` neg / `10` neu — Run `52547859563`)

| Model | Accuracy | Macro F1 (95% CI) | Pos F1 | Neg F1 | Neu F1 | MCC | Med / p95 ms | Peak RAM (GHA) | Tokens | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Gemini 3.5 Flash-Lite** | **`0.9000`** | **`0.8982`** (`0.79–1.00`) | **`0.9524`** | **`0.9000`** | **`0.8421`** | **`0.8514`** | `2397.8 / 7660.4` | Cloud API | `7,649` | `₹0` |
| **ProsusAI FinBERT** | `0.7333` | `0.7338` (`0.57–0.87`) | `0.7059` | `0.8000` | `0.6957` | `0.6092` | `94.8 / 195.0` | `531 MB` | `N/A` | `₹0` |
| **FinBERT Tone** | `0.7000` | `0.6904` (`0.51–0.83`) | `0.8235` | `0.5333` | `0.7143` | `0.6013` | `89.5 / 92.0` | `575 MB` | `N/A` | `₹0` |
| **Existing FinNews** (`lexicon-v1`) | `0.5667` | `0.5463` (`0.35–0.70`) | `0.4615` | `0.5714` | `0.6061` | `0.4609` | **`0.02 / 0.03`** | `<1 MB` | `N/A` | `₹0` |
| **CardiffNLP RoBERTa** | `0.4000` | `0.3620` (`0.19–0.51`) | `0.1538` | `0.4615` | `0.4706` | `0.1400` | `96.8 / 212.4` | `576 MB` | `N/A` | `₹0` |
| *Siebert RoBERTa-Large (binary `n=20`)* | *`1.0000`* | *`1.0000`* *(no neutral)* | *`1.00`* | *`1.00`* | *`N/A`* | *`1.00`* | *`321.0 / 765.6`* | *`589 MB`* | *`N/A`* | *`₹0`* |

*(Note: `pilot30` has `n=30` so 95% CIs overlap slightly between `gemini-3.5-flash-lite` `[0.79, 1.00]` and `ProsusAI/finbert` `[0.57, 0.87]`. Run `full450` after the daily PT quota reset for definitive statistical separation.)*

### Gemini 3.5 Flash-Lite's Only 3 Errors on `pilot30`
1. `tfns-0216` (`neutral → positive`): *"Google new quantum computer that can perform computations in 200 seconds..."* — genuinely positive product news.
2. `tfns-0112` (`negative → neutral`): *"30-year Treasury yield plumbs key 2% support level"* — factual technical market level.
3. `tfns-0219` (`neutral → negative`): *"Ministers risk NHS pension tax breach in bid to avert pre-poll crisis"* — adverse risk/crisis language.

---

## 3. Real FinNews Production Corpus (`finnews17` — Run `52549446719`, Qualitative Only)

| Doc | Source | `lexicon-v1` | `ProsusAI/finbert` | `finbert-tone` | `cardiff_roberta` | **`gemini-3.5-flash-lite`** |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| **`fn-12`** | **SEBI Defaulter / Market Manipulation Recovery Cert.** | `positive` *(BUG)* | `neutral` | `neutral` | `neutral` | **`negative`** *(exact evidence cited!)* |
| **`fn-2`** | **SEC `$68M` Fraud Enforcement** | `negative` | `negative` | `neutral` *(miss)* | `negative` | **`negative`** |
| `fn-1, 3–11, 13–17` | Routine SEC `10-K`/`8-K`, Fed, ECB, BoE, RBI, BIS | `neutral` | `neutral` | `neutral` | `neutral` | **`neutral` (`15/15`)** |

---

## 4. Phase 16 `full450` Reference Baseline (Preserved in Neon `run_id=1`)

- `ProsusAI/finbert`: `0.6924` Macro F1 (`0.65–0.73`), Acc `0.6933`
- `yiyanghkust/finbert-tone`: `0.6456` Macro F1 (`0.60–0.69`), Acc `0.6467`
- `cardiffnlp/twitter-roberta-base-sentiment-latest`: `0.5868` Macro F1 (`0.54–0.63`), Acc `0.5867`
- `finnews-lexicon-v1`: `0.5163` Macro F1 (`0.47–0.56`), Acc `0.5333`
- `siebert/sentiment-roberta-large-english` (`binary_300` only): `0.9567` Macro F1 (`0.93–0.98`)

---

## 5. Today's Measured Gemini Free-Tier Quota & Cost

- **Total `gemini-3.5-flash-lite` requests used today:** `10` (`smoke10`) + `30` (`pilot30`) + `17` (`finnews17`) = **`57` requests** (`~15,335` observed tokens).
- **Remaining estimated free-tier RPD today:** ~`443 / 500` (just shy of `450`, so `full450` should be run after midnight PT quota reset to complete cleanly in one pass!).
- **Total verified cost:** **`₹0`**.

## 6. Key Conclusion & Updated Recommendation

- **Cloud platform verified end-to-end:** Vercel `/benchmark` + Render coordinator + GitHub Actions cloud worker (4.78 GB HF cache) + Neon `benchmark_*` tables + live Gemini Developer API free tier **all work together seamlessly at `₹0`**.
- **Preliminary scientific finding (`pilot30` + `finnews17`):** **`gemini-3.5-flash-lite`** shows **dramatically stronger contextual accuracy and zero keyword traps** (`0.8982` Macro F1 vs `0.7338` `ProsusAI/finbert`; caught SEBI `fn-12` as `negative` where *every* local 3-class model said `neutral` or `positive`!).
- **Next step:** After midnight PT quota reset (and optionally setting `BENCHMARK_TRIGGER_SECRET` + `GITHUB_DISPATCH_TOKEN` on Render), trigger **`full450`** on `gemini-3.5-flash-lite` directly from `https://finnews-blond.vercel.app/benchmark` for definitive 450-sample statistical significance vs `ProsusAI/finbert`!
