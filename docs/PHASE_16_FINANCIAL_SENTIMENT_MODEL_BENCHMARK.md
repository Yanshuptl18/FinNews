# Phase 16 — Financial Sentiment Model Benchmark Report

**Date:** 2026-12-29  
**Audited Code Commit:** `e33d7af`  
**Primary Benchmark Dataset:** `zeroshot/twitter-financial-news-sentiment` (MIT License, official `validation` split, deduplicated balanced stratified sample `n=450`: `150` positive / `150` negative / `150` neutral; `70/15/15` splits `dev=315`, `val=66`, `test=69`; `0` duplicates, `0` cross-split leakage).  
**Evaluation Hardware:** `AMD Ryzen 5 5625U` (`12` logical cores), `15.34 GB` RAM, CPU-only (no GPU), isolated `backend/evaluation/sentiment/.venv` (`torch 2.16.0+cpu`, `transformers 5.27.1`).  
**Production Impact:** **NONE** — existing `finnews-lexicon-v1` production pipeline remains completely untouched pending separate review.

---

## 1. Main 3-Class Comparison Table (`n=450`, MIT Dataset)

| Model | Accuracy | Macro F1 (95% CI) | Weighted F1 | Balanced Acc | MCC | OvR ROC-AUC | Log Loss | Brier | ECE | Median Latency (b=1) | Peak RSS RAM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **ProsusAI FinBERT** (`ProsusAI/finbert`) | **`0.6933`** | **`0.6924`** (`0.6499–0.7332`) | **`0.6924`** | **`0.6933`** | **`0.5450`** | **`0.8760`** | **`0.7556`** | **`0.4355`** | **`0.1396`** | `57.04 ms` | `858.7 MB` |
| **FinBERT Tone** (`yiyanghkust/finbert-tone`) | `0.6467` | `0.6456` (`0.6007–0.6881`) | `0.6456` | `0.6467` | `0.4995` | `0.8395` | `2.6887` | `0.6417` | `0.3150` | `52.48 ms` | `1178.2 MB` |
| **CardiffNLP RoBERTa** (`twitter-roberta-base-sentiment-latest`) | `0.5867` | `0.5868` (`0.5401–0.6299`) | `0.5868` | `0.5867` | `0.4233` | `0.8331` | `0.9257` | `0.5683` | `0.1591` | `52.85 ms` | `832.0 MB` |
| **Existing FinNews** (`finnews-lexicon-v1`) | `0.5333` | `0.5163` (`0.4712–0.5622`) | `0.5163` | `0.5333` | `0.3622` | `0.6607` | `11.6757` | `1.0026` | `0.4964` | **`0.017 ms`** | **`74.3 MB`** |
| **Gemini** (`gemini-3.5-flash-lite`) | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | Cloud API |

*Gemini status:* `blocked_no_api_key` — `GEMINI_API_KEY` is not present in the local evaluation environment. Controlled structured-JSON evaluator (`models.py`) is implemented and unit-tested; **no scores were fabricated**.

### Strict 15% Held-Out `test` Split Check (`n=69`, `23` per class)
| Model | Macro F1 (`n=69`) | Accuracy (`n=69`) | MCC (`n=69`) |
| --- | ---: | ---: | ---: |
| ProsusAI FinBERT | **`0.6157`** | **`0.6232`** | **`0.4468`** |
| FinBERT Tone | `0.6018` | — | — |
| CardiffNLP RoBERTa | `0.5868` | `0.5942` | `0.4456` |
| Existing FinNews (`lexicon-v1`) | `0.4955` | `0.5217` | `0.3367` |

*(No fine-tuning or prompt tuning occurred on `dev`/`val`; full `n=450` gives tighter uncertainty bounds while confirming the same ranking as `n=69`.)*

### Per-Class F1 Comparison (`n=450`)
| Model | Positive F1 | Negative F1 | Neutral F1 |
| --- | ---: | ---: | ---: |
| ProsusAI FinBERT | `0.6515` | **`0.7550`** | **`0.6707`** |
| FinBERT Tone | **`0.6718`** | `0.6167` | `0.6484` |
| CardiffNLP RoBERTa | `0.5328` | `0.6444` | `0.5833` |
| Existing FinNews (`lexicon-v1`) | `0.4887` | `0.4834` | `0.5769` |

### Incompatible Binary-Only Baseline (`siebert/sentiment-roberta-large-english`)
`Siebert` has **no neutral class** (`0: NEGATIVE`, `1: POSITIVE`). Neutral probabilities were **not** fabricated. Evaluated strictly on the binary (`positive` vs `negative`, `n=300`) subset:
- **Binary Macro F1:** **`0.9567`** (`95% CI [0.9333, 0.9767]`), Accuracy `0.9567`, MCC `0.9134`, OvR ROC-AUC `0.9794`, Log Loss `0.2267`, Brier `0.0850`, ECE `0.0406`.
- **Why unsuitable standalone for FinNews:** Forces routine factual central-bank/regulatory releases (`RBI`, `ECB`, `Fed`, `BIS`, `10-K`) into `positive` or `negative` (classified `15/17` live official FinNews docs as `positive`!), requires **`1,676.2 MB` peak RAM**, **`1,357 MB` download**, and **`210.7 ms`** CPU latency/sample.

---

## 2. Statistical Significance (`2,000` Paired Stratified Bootstrap Resamples + Exact McNemar w/ Holm-Bonferroni)

| Model A vs. Model B | `Δ Macro F1 (A − B)` (95% CI) | Sig. at 95% (Bootstrap)? | McNemar (A only / B only) | `p` (raw) | `p` (Holm-Bonferroni) |
| --- | ---: | :---: | :---: | ---: | ---: |
| `existing_lexicon` vs `prosus_finbert` | **`−0.1760`** (`−0.2289`, `−0.1198`) | **Yes** | `51 / 123` | `<0.000001` | **`<0.000001`** |
| `existing_lexicon` vs `finbert_tone` | **`−0.1293`** (`−0.1833`, `−0.0765`) | **Yes** | `40 / 91` | `0.000010` | **`0.000050`** |
| `existing_lexicon` vs `cardiff_roberta` | `−0.0705` (`−0.1256`, `−0.0135`) | Yes | `61 / 85` | `0.0566` | `0.1166` (NS) |
| `prosus_finbert` vs `cardiff_roberta` | **`+0.1056`** (`+0.0541`, `+0.1621`) | **Yes** | `103 / 55` | `0.000166` | **`0.000664`** |
| `prosus_finbert` vs `finbert_tone` | `+0.0468` (`+0.0008`, `+0.0971`) | Marginal | `74 / 53` | `0.0755` | `0.1166` (NS) |
| `finbert_tone` vs `cardiff_roberta` | `+0.0588` (`+0.0016`, `+0.1162`) | Marginal | `93 / 66` | `0.0389` | `0.1166` (NS) |

**Key takeaway:** Both financial-domain FinBERT models significantly outperform FinNews's existing lexicon baseline (`p_holm <= 0.00005`), and `ProsusAI/finbert` significantly outperforms general-purpose `CardiffNLP RoBERTa` (`+0.1056` F1, `p_holm = 0.000664`). Between `ProsusAI/finbert` and `yiyanghkust/finbert-tone`, `ProsusAI/finbert` leads on Macro F1 (`+0.0468`), **calibration (`ECE 0.1396` vs `0.3150`)**, **negative F1 (`0.7550` vs `0.6167`)**, and RAM (`858.7 MB` vs `1178.2 MB`), though the accuracy McNemar test is not significant at `α=0.05` after Holm correction.

---

## 3. CPU Performance, Memory & Deployment Feasibility

| Model | Params | Disk Size (approx.) | Load Time (warm cache) | b=1 Median / p95 | b=8 Mean | b=16 Mean | Throughput (b=16) | Peak RSS | Fits Render Free `512 MB`? |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `existing_lexicon` | `0` | `0 MB` | `0.00 s` | `0.017 / 0.032 ms` | `0.021 ms` | `0.020 ms` | `49,860 /s` | `74.3 MB` | **Yes** |
| `ProsusAI/finbert` | `109.5M` | `417.9 MB` | `1.78 s` | `57.04 / 65.52 ms` | `37.65 ms` | `40.04 ms` | `24.98 /s` | `858.7 MB` | **No** |
| `yiyanghkust/finbert-tone` | `109.8M` | `418.8 MB` | `26.41 s`* | `52.48 / 68.31 ms` | `37.74 ms` | `39.47 ms` | `25.33 /s` | `1178.2 MB` | **No** |
| `cardiff_roberta` | `124.6M` | `~479 MB` | `1.84 s` | `52.85 / 64.79 ms` | `37.32 ms` | `39.52 ms` | `25.30 /s` | `832.0 MB` | **No** |
| `siebert_roberta` | `355.4M` | `1,357 MB` | `1.79 s` | `210.67 / 249.79 ms` | `126.23 ms` | `134.94 ms` | `7.41 /s` | `1676.2 MB` | **No** |

*\*`finbert-tone` first-load included download from HF hub during rerun; warm-cache load time will match `ProsusAI/finbert` (~2 s).*

**Determinism check:** `10/10` identical repeated predictions for every Transformer model (`determinism_10_repeat: true`).

**Hosted free inference check (2026):** Hugging Face **Inference Providers** gives free accounts **`$0.00` monthly credits** (`HTTP 402` without paid credits or PRO `$9/mo`). Free hosted HF inference is **not** viable at `₹0`.

---

## 4. Charts (Generated in `backend/evaluation/sentiment/charts/`)

![Macro F1 Comparison](../backend/evaluation/sentiment/charts/macro_f1_comparison.png)
![Accuracy Comparison](../backend/evaluation/sentiment/charts/accuracy_comparison.png)
![Per-Class F1](../backend/evaluation/sentiment/charts/per_class_f1.png)
![Confusion Matrices](../backend/evaluation/sentiment/charts/confusion_matrices.png)
![CPU Latency](../backend/evaluation/sentiment/charts/latency_comparison.png)
![Memory Footprint](../backend/evaluation/sentiment/charts/memory_comparison.png)
![Macro F1 vs Latency Trade-off](../backend/evaluation/sentiment/charts/f1_vs_latency_tradeoff.png)

---

## 5. Final Winner & Production Architecture Recommendation

| Category | Winner | Evidence |
| --- | --- | --- |
| **Best overall 3-class model** | **`ProsusAI/finbert`** | Macro F1 `0.6924`, MCC `0.5450`, ROC-AUC `0.8760`, ECE `0.1396` |
| **Best financial-domain classifier** | **`ProsusAI/finbert`** | Outperforms `finbert-tone` on F1, negative F1, calibration, & RAM |
| **Best CPU-efficient classifier** | **`existing_lexicon`** | `0.017 ms`, `74.3 MB` RAM, fits Render Free |
| **Best positive-class F1** | `yiyanghkust/finbert-tone` | `0.6718` vs `0.6515` (`ProsusAI/finbert`) |
| **Best negative-class F1** | **`ProsusAI/finbert`** | `0.7550` (strongest on enforcement/risk detection!) |
| **Best neutral-class F1** | **`ProsusAI/finbert`** | `0.6707` |
| **Best binary polarity signal** | `siebert/sentiment-roberta-large-english` | `0.9567` on pos/neg only (unusable standalone due to no neutral class) |

### Recommended Architecture: **Option C — Offline Batch `ProsusAI/finbert` (GitHub Actions) + Lexicon Fallback + Gemini for Research/Explanations**

- **Do NOT load FinBERT on Render Free** (`858.7 MB` RSS exceeds Render's `512 MB` limit).
- **Run `ProsusAI/finbert` inside GitHub Actions `ingest.yml` batch step** (standard runner provides `16 GB` RAM, CPU inference on `10` daily documents takes `<1 s`, well within the `2,000 min/mo` free quota — **`₹0`**!).
- Keep `finnews-lexicon-v1` as the lightweight zero-dependency fallback on Render Free manual refreshes.
- Keep **Gemini Developer API** strictly for RAG synthesis, research reports, and optional human-readable sentiment explanations (never replaced by FinBERT).
- **License action before deployment:** `ProsusAI/finbert` lists **`cc-by-nc-sa-4.0`** on Hugging Face (non-commercial ShareAlike). Confirm FinNews remains strictly non-commercial/educational OR review commercial-friendly Apache-2.0/MIT alternatives (`yiyanghkust/finbert-tone` repo license / fine-tuned `cardiffnlp` `cc-by-4.0`). Correct the stale `Apache-2.0` comment in `backend/app/intelligence/sentiment.py` during implementation.

### Proposed Future Implementation Plan (Pending Separate Approval)
1. Add optional `backend/requirements-eval.txt` (`torch` CPU + `transformers`) cached in GitHub Actions `ingest.yml` only.
2. Add a batch `sentiment_backend="finbert"` flag to `run_pipeline.py` with fallback to `lexicon` if unavailable.
3. Update `sentiment.py` docstring license note (`Apache-2.0` → `CC-BY-NC-SA-4.0` per HF model card).
4. Re-score the existing `17` live documents (fixing SEBI `doc 12`) and verify `model_version="ProsusAI/finbert"` in `sentiment_results`.
5. Run Gemini baseline evaluation on the same `tfns_splits_450.json` once `GEMINI_API_KEY` is provided in a controlled run.
