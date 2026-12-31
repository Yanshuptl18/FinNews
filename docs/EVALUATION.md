# FinNews Evaluation Summary

This document consolidates the verified final evaluation results for both the **real-world RAG pipeline** and the **financial sentiment model benchmark**. All benchmarks ran on cloud infrastructure at **₹0.00 cost** using free tiers only, with no local LLM inference and no paid fallbacks.

Live interactive views:
- RAG evaluation dashboard: https://finnews-blond.vercel.app/rag-benchmark
- Sentiment benchmark dashboard: https://finnews-blond.vercel.app/benchmark

---

## 1. Real-World RAG Evaluation

Evaluated against **`200` live official documents** in Neon PostgreSQL (SEC, RBI, SEBI, Federal Reserve, ECB, Bank of England, BIS—zero synthetic documents) using **`133` frozen real-world queries** (`backend/evaluation/rag/data/rag_eval_queries_v5.json`): `87` answerable queries across 6 categories and `46` unanswerable/adversarial traps.

Corpus snapshot integrity: `corpus_snapshot_hash = 31e58f2d399449e3`, `corpus_drift_detected = false`.

### Retrieval Mode Comparison (`n = 87` answerable queries)

| Mode | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | Hit@1 | Med / p95 Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `adaptive_dynamic` RRF (`rrf_sweep`) | 0.8838 | **0.9439** | **0.9706** | **0.9309** | — | sweep (cached vectors) |
| `dense_only` (pgvector cosine) | 0.8991 | 0.9543 | 0.9483 | 0.9295 | 0.9195 | 199.9 / 392.1 ms |
| `hybrid_rrf_reranked` (full pipeline) | 0.8587 | 0.9241 | 0.9636 | 0.9245 | 0.9425 | 2,210.7 / 3,702.3 ms |
| `hybrid_rrf` (static `1.0:1.0`) | 0.8838 | 0.9324 | 0.9636 | 0.9213 | 0.9425 | 799.2 / 1,181.8 ms |
| `sparse_bm25` (SQL Okapi BM25) | 0.7914 | 0.9023 | 0.9043 | 0.8700 | 0.8736 | 591.3 / 595.1 ms |

- **Statistical comparison (paired bootstrap 95% CI, Holm-Bonferroni):** `hybrid_rrf` significantly outperforms `sparse_bm25` (`ΔnDCG@10 = +0.0514`, `p_holm = 0.0176`).
- **Adaptive Dynamic RRF:** Routes pure semantic paraphrases to `2.0:0.5` (dense:sparse) and keeps entity, temporal, form-specific, and mixed queries at `1.0:1.0`. Improved `semantic_paraphrase` `nDCG@10` from `0.8087` to **`0.8669` (`+0.0582`)** with **zero regression** across all 6 query categories.
- **Multi-Company Filing Preservation:** Preserving SEC form codes (`20-F`, `6-K`, `10-K`, `10-Q`, `8-K`, `S-1`, `DEF 14A`, `/A`) and period constraints during decomposition raised `cmp-adr-20f` (`hybrid_rrf_reranked`) from **`0.1310` to `0.9419`** (`Recall@10 = 1.0000`, `MRR@10 = 1.0000`).

### Grounding, Citations & Abstention (`133` queries)

| Metric | Final Result |
| --- | --- |
| Pre-LLM Abstention Gate (TP / TN / FP / FN) | **`44 / 87 / 0 / 2`** |
| Gate Recall / Precision / Over-abstention | **`95.65%` / `100.00%` / `0.00%`** |
| Held-Out Trap Recall (`seen` / `unseen` / newer sets) | `12/12` · `12/12` · `11/12` · `4/4` · `5/6` |
| Valid Database-Verified Citations | **`1,034 / 1,034` (`100.0%`)** |
| Avg Faithfulness / Relevance / Completeness (`n = 89` judged) | **`0.9910` / `0.9966` / `0.9764`** (`0/89` scored `< 0.8`) |
| Quota / Provider Errors | **`0` / `0`** |

- Both queries missed by the pre-LLM gate (`v3-abs-01` `TCS` and `v5-abs-01` `Microsoft gross margin`) were honestly refused by Gemini (`faithfulness = 1.0`).
- **Judge note:** Faithfulness, relevance, and completeness scores come from a single-family automated Gemini free-tier judge rather than independent human evaluation.

---

## 2. Cloud Financial Sentiment Benchmark

Evaluated on `450` balanced labeled financial-news examples (`zeroshot/twitter-financial-news-sentiment`, MIT, `150` positive / `150` negative / `150` neutral, strict held-out `test_69` = `23/23/23`). Raw data and charts are preserved in `backend/evaluation/sentiment/`.

| Model | `full450` Macro F1 (95% CI) | `test_69` Macro F1 | Med / p95 ms | Peak RAM | Cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| **`gemini-3.5-flash-lite`** | **`0.8755`** (`[0.8450, 0.9052]`) | **`0.8990`** | 1,549.3 / 8,532.8 | Cloud API | ₹0 |
| `ProsusAI/finbert` | 0.6924 (`[0.6499, 0.7332]`) | 0.6157 | 96.2 / 126.4 | 536.8 MB | ₹0 |
| `yiyanghkust/finbert-tone` | 0.6456 (`[0.6007, 0.6881]`) | 0.6018 | 98.0 / 127.3 | 584.5 MB | ₹0 |
| `cardiffnlp/twitter-roberta` | 0.5868 (`[0.5401, 0.6299]`) | 0.5868 | 96.1 / 119.8 | 588.6 MB | ₹0 |
| `finnews-lexicon-v1` (current default) | 0.5163 (`[0.4712, 0.5622]`) | 0.4955 | **0.02 / 0.05** | **<1 MB** | ₹0 |
| *`siebert/roberta-large` (binary `n=300`)* | *0.9567 (no neutral class)* | *—* | *325.3 / 432.8* | *609.5 MB* | *₹0* |

**Key takeaway:** `gemini-3.5-flash-lite` outperformed `ProsusAI/finbert` by **`+0.1831` Macro F1** (`full450`) and **`+0.2833`** (`test_69`), while avoiding Render Free's `512 MB` RAM limit and `ProsusAI/finbert`'s non-commercial (`cc-by-nc-sa-4.0`) license restriction. FinNews retains `finnews-lexicon-v1` as its fast, deterministic production sentiment default; switching ingestion sentiment to Gemini with lexicon fallback is documented as future scope.

---

## 3. Reproducibility & Preserved Artifacts

All benchmark datasets, evaluation worker scripts, raw prediction exports, and charts remain intact in:
- `backend/evaluation/rag/` (`rag_eval_worker.py`, `data/`, `charts/`)
- `backend/evaluation/sentiment/` (`cloud_worker.py`, `gemini_benchmark.py`, `data/`, `charts/`, result JSONs)

---

## 4. Known Evaluation Limitations
- SEC filings are currently indexed as `metadata_only` (no full financial tables or footnotes), so exact numeric filing questions are abstained rather than fabricated.
- 3-letter all-caps tickers (e.g., `TCS`) fall below the 4-character subject-extraction regex and rely on LLM refusal.
- Financial phrases absent from metadata titles (e.g., `"gross margin"`) can bypass pre-LLM gating when a snippet document appears in top-`k`; the LLM still refused cleanly.
- `cmp-bigtech-10q` scored `0.7502` on `hybrid_rrf_reranked` vs `1.0000` on `hybrid_rrf` (`Recall@10 = 0.60`, still `sufficient`).
- RAG judge scores come from a single model family (Gemini free tier); spot-audit samples manually before external citation.
