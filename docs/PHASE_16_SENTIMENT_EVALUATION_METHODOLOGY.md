# Phase 16 — Financial Sentiment Evaluation Methodology & Annotation Guide

**Date:** 2026-12-29  
**Objective:** Fair, reproducible, zero-cost (`₹0`) comparison of financial-domain classifiers, general-purpose sentiment baselines, the existing FinNews lexicon classifier, and the Gemini cloud baseline on identical inputs.

---

## 1. Model Candidates & Verified Label Mappings

| Key | Model | Architecture | Verified `id2label` (from `config.json`) | License (HF cardData) | 3-Class Compatible |
| --- | --- | --- | --- | --- | --- |
| `existing_lexicon` | `finnews-lexicon-v1` | Deterministic rule/lexicon | Native `positive` / `negative` / `neutral` | FinNews internal | Yes |
| `prosus_finbert` | `ProsusAI/finbert` | `BertForSequenceClassification` (max 512) | `0: positive`, `1: negative`, `2: neutral` | `cc-by-nc-sa-4.0` | Yes |
| `finbert_tone` | `yiyanghkust/finbert-tone` | `BertForSequenceClassification` (max 512) | `0: Neutral`, `1: Positive`, `2: Negative` | Not set in cardData *(see repo)* | Yes |
| `cardiff_roberta` | `cardiffnlp/twitter-roberta-base-sentiment-latest` | `RobertaForSequenceClassification` (max 514) | `0: negative`, `1: neutral`, `2: positive` | `cc-by-4.0` | Yes |
| `siebert_roberta` | `siebert/sentiment-roberta-large-english` | `RobertaForSequenceClassification` (max 514) | `0: NEGATIVE`, `1: POSITIVE` | Not set in cardData *(see repo)* | **No (binary only)** |
| `gemini_cloud` | `gemini-3.5-flash-lite` | Cloud generative LLM (structured JSON) | Strict JSON enum (`positive`/`negative`/`neutral`) | Google Gemini API free tier | Yes *(API key required)* |

**Critical compatibility rules:**
- `yiyanghkust/finbert-tone` and `cardiffnlp/twitter-roberta-base-sentiment-latest` use **different index orders** from `ProsusAI/finbert`. Each adapter normalizes strictly by label string from `model.config.id2label`.
- `siebert/sentiment-roberta-large-english` has **no neutral class**. We do **not** fabricate neutral probabilities or force it into 3-class Macro F1; it is evaluated separately on the binary (`positive` vs `negative`) subset only.
- `ProsusAI/finbert` was fine-tuned on Financial PhraseBank (`takala/financial_phrasebank`), so we deliberately avoided using Financial PhraseBank as the primary benchmark to prevent train/test leakage.

---

## 2. Evaluation Datasets

### Primary Quantitative Benchmark (Independent, Human-Annotated, MIT License)
- **Source:** `zeroshot/twitter-financial-news-sentiment` (official `validation` split, `2,388` rows, MIT License).
- **Label mapping:** `LABEL_0` (Bearish) → `negative`, `LABEL_1` (Bullish) → `positive`, `LABEL_2` (Neutral) → `neutral`.
- **Deduplication & sampling:** Exact/normalized SHA-256 text fingerprinting removes duplicates prior to splitting. Deterministic balanced stratified sample (`seed=42`): **`450` examples** (`150` positive, `150` negative, `150` neutral).
- **Splits (`70% / 15% / 15%`):**
  - `dev`: `315` (`105` per class)
  - `val`: `67`
  - `test`: `68`
- **Zero-tuning evaluation:** Because **no** model is fine-tuned or prompt-tuned on `dev`/`val`, all pretrained models are evaluated identically on the full `450`-sample deduplicated set for tighter 95% bootstrap confidence intervals **and** separately on the strict `15%` held-out `test` split.

### Separate Real FinNews Corpus (`17` Live Official Documents)
- Stored in `backend/evaluation/sentiment/data/finnews_corpus_17.json` (`SEBI`, `RBI`, `BIS`, `Federal Reserve`, `SEC`, `ECB`, `BoE`).
- Marked `review_status: "requires_human_owner_review"` — **excluded** from primary F1 metrics so no unreviewed labels contaminate model selection.
- Used strictly to measure **headline-only vs. headline + excerpt** prediction shifts and inspect real regulatory/central-bank behavior.

---

## 3. Financial Sentiment Annotation Rubric

- **Positive:** Clear favourable financial development, earnings beat, profit growth, upgrade, or improving financial condition for the primary subject.
- **Negative:** Clear adverse financial development, loss, fraud/enforcement charge, defaulter recovery certificate, downgrade, layoff, or deteriorating financial condition.
- **Neutral:** Routine regulatory filings (`10-K`/`8-K`), factual announcements, public comment invitations, speeches/podcasts, or policy notices without clear directional financial impact.

*Domain guardrails:* Financial sentiment ≠ personal emotion. A central bank rate decision, stock price tick, or regulatory consultation is not automatically positive or negative. Ambiguous cases default to `neutral` rather than forced polarity.

---

## 4. Standardized Input & Determinism Policy

- Every model receives the **exact same text string** per sample in identical order.
- Each Transformer uses its native tokenizer with `padding=True, truncation=True, max_length=512`.
- Gemini prompt (`phase16-v1`) sets `temperature=0.0`, `responseMimeType="application/json"`, `maxOutputTokens=200`, requiring keys `sentiment`, `subject`, `evidence_phrase`, and `rationale` (no fabricated confidence scores).
- Repeat determinism is verified on the first `10` samples per Transformer model.

---

## 5. Metrics & Statistical Rigor

- **Primary metric:** **Macro F1-score** (prevents majority-class accuracy inflation).
- **Secondary metrics:** Accuracy, Macro Precision/Recall, Weighted F1, Per-class P/R/F1, Balanced Accuracy, multi-class MCC, Confusion Matrix.
- **Probability/calibration metrics (only for models outputting true class probabilities):** OvR ROC-AUC, Log Loss, Brier Score, 10-bin Expected Calibration Error (ECE). Omitted (`null`) for Gemini.
- **Uncertainty & significance:**
  - Stratified bootstrap **95% CIs** (`2,000` resamples, `seed=42`) for Macro F1.
  - **Paired bootstrap** 95% CIs for `MacroF1(A) - MacroF1(B)`.
  - Exact two-sided binomial **McNemar's test** with **Holm-Bonferroni** family-wise error correction across all pairs.

---

## 6. Resource Benchmarking & Hosted Inference Assessment

- Measured on **AMD Ryzen 5 5625U (12 logical cores), `15.34 GB` RAM, CPU-only (no GPU)** inside isolated `backend/evaluation/sentiment/.venv` (`torch 2.16.0+cpu`, `transformers 5.27.1`).
- Warm-up (`2` samples) excluded from steady-state measurements. Measures batch `1` median/p95 latency, batch `8`/`16` per-sample latency, throughput (`samples/sec`), peak process RSS (`psutil`), cold-start load time, download size, and parameter count.
- **Hugging Face Inference Providers (verified 2026):** Free accounts receive **`$0.00` monthly credits** and calls return **`HTTP 402`** without paid credits or PRO (`$9/mo`). Therefore free hosted HF inference is **not** viable under FinNews's `₹0` target.
