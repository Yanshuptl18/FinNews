# Phase 19 — Full Cloud Sentiment Benchmark Report

**Date:** 2026-12-29  
**Live Dashboard:** `https://finnews-blond.vercel.app/benchmark`  
**Backend Coordinator:** `https://finnews-h33t.onrender.com`  
**Primary Cloud Run:** `bench-gha-52557693438` (Neon Run ID `7`, GitHub Actions `52557693438`, duration `3,645.5 s` / `1h 2m 41s`)  
**Total Verified Cost:** **`₹0`** (zero paid APIs, zero billing enabled, zero local PC inference, zero Transformers on Render Free)  
**Production Sentiment Changes:** **`NONE`**

> [!IMPORTANT]
> **Honest Completion Status (Acceptance Criteria #1 & #2):**
> - All **5 local models** (`existing_lexicon`, `prosus_finbert`, `finbert_tone`, `cardiff_roberta`, `siebert_roberta`) completed **`450 / 450`** on GitHub Actions cloud runners and **reproduced Phase 16 to 4 decimal places**.
> - **`gemini-3.5-flash-lite`** completed **`392 / 450` (`87.1%`)** (`dev: 315/315`, `val: 66/66`, `test: 11/69`) with **`0` failures** before hitting the exact **`500 RPD`** free-tier daily quota (`HTTP 429 daily_quota_exhausted`) on sample #393. All `392` valid predictions are safely persisted in Neon Run `7`. **`58` test-split samples remain** for the next PT midnight quota reset (`2026-12-30T08:00Z` / `13:30 IST`).
> - **`gemini-3.8-flash`** hit `HTTP 429` on request #1 in Stage A (`52554653386`); **`gemini-4-hydrogen`** completed `6/10` (`100%` accurate on returned samples, `3` HTTP `503`s + `1` `60 s` timeout, `10.6–54.2 s` latency).

---

## 1. All Cloud Benchmark Runs Persisted in Neon PostgreSQL

| Neon Run ID | Run UID | Stage | Status | Completed / Total | Failures | 429s | Notes |
| ---: | --- | --- | --- | ---: | ---: | ---: | --- |
| `1` | `phase16-baseline-tfns450` | `full450` | `completed` | `2,100 / 2,100` | `0` | `0` | Imported Phase 16 CPU baseline |
| `2` | `bench-gha-52546877376` | `smoke10` | `partially_completed` | `59 / 60` | `1` | `0` | Initial GH Actions smoke + `4.78 GB` HF cache |
| `3` | `bench-gha-52547859563` | `pilot30` | `completed` | `180 / 180` | `0` | `0` | Balanced `10/10/10` pilot (`gemini-3.5-flash-lite` `0.8982`) |
| `4` | `bench-gha-52549446719` | `finnews17` | `completed` | `17 / 17` | `0` | `0` | Qualitative real FinNews corpus (`gemini-3.5-flash-lite`) |
| `5` | `bench-gha-52549477115` | `smoke10` | `stale_recovered` | `0 / 20` | `4` | `0` | Cancelled Phase 18 attempt; auto-recovered by Render fix `cb4a176` |
| `6` | `bench-gha-52554653386` | `smoke10` | `failed` | `6 / 20` | `5` | `0` | Stage A repair smoke (`3.8-flash` HTTP `429` mislabelled `billing_required` prior to `270a705`; `4-hydrogen` `6/6` w/ `3×503` + `1×60s timeout`) |
| **`7`** | **`bench-gha-52557693438`** | **`full450`** | **`partially_completed`** | **`2,642 / 2,700`** | **`1`** | **`1`** | **5 local models `450/450` complete; `gemini-3.5-flash-lite` `392/450` (reused 30 from Run `3`, hit `500 RPD` cap on #393)** |

---

## 2. Full `450 / 450` Cloud Reproduction — Local Models (Run `7`)

Dataset: `backend/evaluation/sentiment/data/tfns_splits_450.json` (`zeroshot/twitter-financial-news-sentiment`, MIT, `150/150/150`, `dev=315`, `val=66`, `test=69`, `0` duplicates, `0` cross-split leakage, SHA-256 prefix `e94385c09e838978`).

| Model | Split | n | Acc | Macro P | Macro R | Macro F1 (95% CI, 2k bootstrap) | MCC | Med / p95 ms | License | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| **ProsusAI FinBERT** | `full450` | `450` | `0.6933` | `0.7044` | `0.6933` | **`0.6924`** (`[0.6499, 0.7332]`) | `0.5450` | `98.38 / 127.15` | `cc-by-nc-sa-4.0` | `₹0` |
| **FinBERT Tone** | `full450` | `450` | `0.6467` | `0.7128` | `0.6467` | `0.6456` (`[0.6007, 0.6881]`) | `0.4995` | `102.02 / 122.88` | See HF repo | `₹0` |
| **CardiffNLP RoBERTa** | `full450` | `450` | `0.5867` | `0.6947` | `0.5867` | `0.5868` (`[0.5401, 0.6299]`) | `0.4233` | `92.29 / 120.55` | `cc-by-4.0` | `₹0` |
| **Existing FinNews (`lexicon-v1`)** | `full450` | `450` | `0.5333` | `0.6737` | `0.5333` | `0.5163` (`[0.4712, 0.5622]`) | `0.3622` | **`0.02 / 0.04`** | FinNews internal | `₹0` |
| *Siebert RoBERTa-Large (binary)* | *`binary_subset`* | *`300`* | *`0.9567`* | *`0.9567`* | *`0.9567`* | *`0.9567` (`[0.9333, 0.9767]`)* | *`0.9134`* | *`327.01 / 448.54`* | *See HF repo* | *`₹0`* |

### Strict Held-Out Test Split (`test_69`) — Completed Local Models

| Model | n | Test Acc | Test Macro F1 (95% CI) | Test MCC |
| --- | ---: | ---: | ---: | ---: |
| ProsusAI FinBERT | `69` | `0.6232` | `0.6157` (`[0.4985, 0.7337]`) | `0.4468` |
| FinBERT Tone | `69` | `0.6087` | `0.6018` (`[0.4868, 0.7115]`) | `0.4284` |
| CardiffNLP RoBERTa | `69` | `0.5942` | `0.5868` (`[0.4637, 0.6910]`) | `0.4456` |
| Existing FinNews (`lexicon-v1`) | `69` | `0.5217` | `0.4955` (`[0.3726, 0.6072]`) | `0.3367` |
| `gemini-3.5-flash-lite` | `11 / 69` | *Pending* | *Pending 58 remaining test samples after PT reset* | *Pending* |

---

## 3. Matched-Subset `n = 392 / 450` Comparison Including Gemini 3.5 Flash-Lite (Interim)

Exact identical sample IDs (`dev=315`, `val=66`, `test=11`; labels `pos=138`, `neg=127`, `neu=127`):

| Model (3-Class) | Acc | Macro F1 (95% CI, 2k bootstrap) | MCC | Pos F1 | Neg F1 | Neu F1 | Med / p95 ms | Tokens | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`gemini-3.5-flash-lite`** | **`0.8750`** | **`0.8744`** (`[0.8409, 0.9052]`) | **`0.8124`** | **`0.8817`** | **`0.9255`** | **`0.8160`** | `1726.4 / 8615.2` | `101,355` (`76,530` in / `24,825` out) | `₹0` |
| `prosus_finbert` | `0.7041` | `0.7048` (`[0.6572, 0.7479]`) | `0.5617` | `0.6748` | `0.7704` | `0.6690` | `98.38 / 127.15` | `N/A` | `₹0` |
| `finbert_tone` | `0.6454` | `0.6449` (`[0.5974, 0.6898]`) | `0.5029` | `0.6780` | `0.6169` | `0.6398` | `102.02 / 122.88` | `N/A` | `₹0` |
| `cardiff_roberta` | `0.5842` | `0.5888` (`[0.5396, 0.6334]`) | `0.4229` | `0.5403` | `0.6569` | `0.5691` | `92.29 / 120.55` | `N/A` | `₹0` |
| `existing_lexicon` | `0.5281` | `0.5145` (`[0.4642, 0.5631]`) | `0.3616` | `0.4876` | `0.4916` | `0.5644` | **`0.02 / 0.04`** | `N/A` | `₹0` |

**Charts generated (earlier 7 Phase 16 PNGs preserved untouched):**
- `backend/evaluation/sentiment/charts/phase19_matched_392_macro_f1.svg`
- `backend/evaluation/sentiment/charts/phase19_per_class_f1_392.svg`

---

## 4. One-Command Resume After Midnight PT Quota Reset (`2026-12-30T08:00Z` / `13:30 IST`)

```powershell
gh workflow run sentiment-benchmark.yml -R Yanshuptl18/FinNews --ref main `
  -f stage=full450 `
  -f models=existing_lexicon,prosus_finbert,finbert_tone,cardiff_roberta,siebert_roberta,gemini-3.5-flash-lite `
  -f resume_run_uid=bench-gha-52557693438 `
  -f pacing_seconds=4.2
```

Reuses all **`392`** verified `gemini-3.5-flash-lite` checkpoints from Neon Run `7`, executes only the final **`58` `test_69` samples** (~`6 min` Gemini + ~`3 min` local models), completes `450/450`, persists full `test_69` + all 10 Holm-Bonferroni comparisons in Neon, and finishes at **`₹0`**.
