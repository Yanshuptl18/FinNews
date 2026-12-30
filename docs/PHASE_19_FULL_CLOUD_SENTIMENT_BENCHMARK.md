# Phase 19 — Full Cloud Sentiment Benchmark Report (COMPLETE)

**Date:** 2026-12-30  
**Status:** **COMPLETE** (all required `450/450` and `test_69` `69/69` evaluations verified in Neon)  
**Live Dashboard:** `https://finnews-blond.vercel.app/benchmark`  
**Backend Coordinator:** `https://finnews-h33t.onrender.com`  
**Final Authoritative Run:** `bench-gha-52713882850` (Neon Run ID **`8`**, GitHub Actions **`52713882850`**, duration `1,249.9 s` / `23m 1s`)  
**Total Verified Cost:** **`₹0`** (zero paid APIs, zero billing enabled, zero local PC inference, zero Transformers on Render Free)  
**Production Sentiment Changes:** **`NONE`**

---

## 1. All Cloud Benchmark Runs Preserved in Neon PostgreSQL

| Neon Run ID | Run UID | Stage | Status | Completed / Total | Failures | 429s | Notes |
| ---: | --- | --- | --- | ---: | ---: | ---: | --- |
| `1` | `phase16-baseline-tfns450` | `full450` | `completed` | `2,100 / 2,100` | `0` | `0` | Imported Phase 16 CPU baseline |
| `2` | `bench-gha-52546877376` | `smoke10` | `partially_completed` | `59 / 60` | `1` | `0` | Initial GH Actions smoke + `4.78 GB` HF cache |
| `3` | `bench-gha-52547859563` | `pilot30` | `completed` | `180 / 180` | `0` | `0` | Balanced `10/10/10` pilot (`gemini-3.5-flash-lite` `0.8982`) |
| `4` | `bench-gha-52549446719` | `finnews17` | `completed` | `17 / 17` | `0` | `0` | Qualitative real FinNews corpus (`gemini-3.5-flash-lite`) |
| `5` | `bench-gha-52549477115` | `smoke10` | `stale_recovered` | `0 / 20` | `4` | `0` | Cancelled Phase 18 attempt; auto-recovered (`cb4a176`) |
| `6` | `bench-gha-52554653386` | `smoke10` | `failed` | `6 / 20` | `5` | `0` | Stage A repair smoke (`3.8-flash` HTTP `429`; `4-hydrogen` `6/6` w/ `3×503` + `1×60s timeout`) |
| `7` | `bench-gha-52557693438` | `full450` | `partially_completed` | `2,642 / 2,700` | `1` | `1` | Checkpoint source: 5 local `450/450` + `gemini-3.5-flash-lite` `392/450` (hit `500 RPD` cap on #393) |
| **`8`** | **`bench-gha-52713882850`** | **`full450`** | **`completed`** | **`2,700 / 2,700`** | **`0`** | **`0`** | **Final complete run: reused `392` Gemini predictions from Run `7` + evaluated final `58` post-reset; `0` failures, `0` duplicates** |

---

## 2. Final `450 / 450` Full Benchmark Results (Neon Run `8`)

Dataset: `backend/evaluation/sentiment/data/tfns_splits_450.json` (`zeroshot/twitter-financial-news-sentiment`, MIT, `150/150/150`, `dev=315`, `val=66`, `test=69`, `0` duplicates, `0` cross-split leakage, SHA-256 prefix `e94385c09e838978`).  
Duplicate & ID audit: **all 6 models verified `total=450, unique=450, dup=0, missing=0, test_69=69/69, status=success`**.

| Model | Split | n | Acc | Macro P | Macro R | **Macro F1 (95% CI, 2k bootstrap)** | Bal Acc | MCC | Pos / Neg / Neu F1 | Med / p95 ms | Peak RAM | Tokens | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`gemini-3.5-flash-lite`** | `full450` | `450` | **`0.8756`** | **`0.8755`** | **`0.8756`** | **`0.8755`** (`[0.8450, 0.9052]`) | **`0.8756`** | **`0.8134`** | **`0.88 / 0.92 / 0.83`** | `1549.3 / 8532.8` | Cloud API | `116,195` (`87,614` in / `28,581` out) | `₹0` |
| **ProsusAI FinBERT** | `full450` | `450` | `0.6933` | `0.7044` | `0.6933` | `0.6924` (`[0.6499, 0.7332]`) | `0.6933` | `0.5450` | `0.65 / 0.76 / 0.67` | `96.2 / 126.4` | `536.8 MB` | `N/A` | `₹0` |
| **FinBERT Tone** | `full450` | `450` | `0.6467` | `0.7128` | `0.6467` | `0.6456` (`[0.6007, 0.6881]`) | `0.6467` | `0.4995` | `0.67 / 0.62 / 0.65` | `98.0 / 127.3` | `584.5 MB` | `N/A` | `₹0` |
| **CardiffNLP RoBERTa** | `full450` | `450` | `0.5867` | `0.6947` | `0.5867` | `0.5868` (`[0.5401, 0.6299]`) | `0.5867` | `0.4233` | `0.53 / 0.64 / 0.58` | `96.1 / 119.8` | `588.6 MB` | `N/A` | `₹0` |
| **Existing FinNews (`lexicon-v1`)** | `full450` | `450` | `0.5333` | `0.6737` | `0.5333` | `0.5163` (`[0.4712, 0.5622]`) | `0.5333` | `0.3622` | `0.49 / 0.48 / 0.58` | **`0.02 / 0.05`** | `<1 MB` | `N/A` | `₹0` |
| *Siebert RoBERTa-Large (binary)* | *`binary_subset`* | *`300`* | *`0.9567`* | *`0.9567`* | *`0.9567`* | *`0.9567` (`[0.9333, 0.9767]`)* | *`0.9567`* | *`0.9134`* | *`0.96 / 0.96 / N/A`* | *`325.3 / 432.8`* | *`609.5 MB`* | *`N/A`* | *`₹0`* |

*(Model cold load times on GH Actions with cached `4.78 GB` HF weights: `prosus_finbert 0.776 s`, `finbert_tone 0.844 s`, `cardiff_roberta 0.575 s`, `siebert_roberta 0.755 s`.)*

---

## 3. Final Strict Held-Out Test Split (`test_69`, `n = 69`, `23/23/23`)

Zero prompt tuning or training was performed on `test_69`.

| Model | n | Test Acc | **Test Macro F1 (95% CI)** | Test MCC | Pos / Neg / Neu F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **`gemini-3.5-flash-lite`** | **`69`** | **`0.8986`** | **`0.8990`** (`[0.8254, 0.9570]`) | **`0.8489`** | **`0.9130 / 0.9091 / 0.8750`** |
| ProsusAI FinBERT | `69` | `0.6232` | `0.6157` (`[0.4985, 0.7337]`) | `0.4468` | `0.5556 / 0.6250 / 0.6667` |
| FinBERT Tone | `69` | `0.6087` | `0.6018` (`[0.4868, 0.7115]`) | `0.4284` | `0.5789 / 0.5714 / 0.6552` |
| CardiffNLP RoBERTa | `69` | `0.5942` | `0.5868` (`[0.4637, 0.6910]`) | `0.4456` | `0.5714 / 0.5714 / 0.6176` |
| Existing FinNews (`lexicon-v1`) | `69` | `0.5217` | `0.4955` (`[0.3726, 0.6072]`) | `0.3367` | `0.4706 / 0.4242 / 0.5915` |

---

## 4. Charts & Preserved Artifacts

Final Phase 19 SVG charts (all 7 earlier Phase 16 PNGs and 2 interim Phase 19 SVGs preserved untouched):
- `backend/evaluation/sentiment/charts/phase19_final_450_macro_f1.svg`
- `backend/evaluation/sentiment/charts/phase19_final_450_per_class_f1.svg`
- `backend/evaluation/sentiment/charts/phase19_final_test_69_macro_f1.svg`

---

## 5. Acceptance Criteria Checklist

1. All eligible models completed full `450/450` cloud evaluation: **PASS** (Run `8`: `2,700/2,700`, `0` failures).
2. `gemini-3.5-flash-lite` completed `450/450` & `test_69` `69/69`: **PASS** (`392` reused + `58` post-reset, `0` duplicates).
3. Unavailable/impractical Gemini candidates honestly documented: **PASS** (`gemini-3.8-flash` HTTP `429`; `gemini-4-hydrogen` `6/10`, `3×503` + `1×timeout`, `~20 RPD`).
4. All predictions persisted in Neon: **PASS** (`benchmark_predictions` Run `8`, `2,700` rows).
5. Results visible on deployed `/benchmark` dashboard: **PASS** (`https://finnews-blond.vercel.app/benchmark`).
6. Paired statistical comparisons & Holm-Bonferroni corrections complete: **PASS** (see `PHASE_19_STATISTICAL_EVALUATION.md`).
7. Qualitative `finnews17` corpus evaluated across all 3-class models: **PASS** (Run `4` + Phase 16).
8. Actual verified cost: **`₹0`**: **PASS**.
9. Production sentiment code & rows untouched: **PASS**.
10. Reports, charts, and code committed and pushed: **PASS**.
