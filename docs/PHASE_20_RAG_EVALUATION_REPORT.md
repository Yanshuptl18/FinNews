# Phase 20 — Real-World Automated RAG Evaluation Report

**Date:** 2026-12-30  
**Status:** **COMPLETE** (`36/36` real queries × `4` retrieval modes + grounded answers + abstention + faithfulness judge)  
**Primary Cloud Run:** `rageval-gha-52723679234` (Neon RAG Eval Run ID **`2`**, GitHub Actions **`52723679234`**, `20m 43s`)  
**Live Corpus Snapshot:** **`25` real official documents** (`corpus_snapshot_hash: 9f3ef63f8ca25bbc` — daily ingestion grew the corpus from `17` → `25` prior to run!)  
**Live Dashboard:** `https://finnews-blond.vercel.app/rag-benchmark`  
**Total Verified Cost:** **`₹0`** (zero local ML, zero paid APIs, zero billing fallback)

> [!IMPORTANT]
> **Honesty notice on corpus size:** `N = 25` live documents is a real-world official-source **baseline** (SEC/RBI/SEBI/Fed/ECB/BoE/BIS — zero synthetic docs), NOT a large-scale 1,000-document benchmark. Re-run `.github/workflows/rag-evaluation.yml` periodically as daily ingestion grows the corpus past `150–300+` documents to confirm statistical separation.

---

## 1. Retrieval Mode Ablation (`23` Answerable Real Queries, `N = 25` Live Docs)

| Mode | n | Recall@5 (95% CI, 2k boot) | Recall@10 | **MRR@10** | **nDCG@5** | **nDCG@10** | Hit@1 / @5 | Med / p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`hybrid_rrf`** *(winner on top-rank)* | `23` | **`0.9391`** (`[0.8696, 1.0000]`) | `0.9804` | **`0.9783`** | **`0.9242`** | `0.9369` | **`0.9565`** / **`1.0000`** | `1197.2 / 1205.1` |
| **`dense_only`** *(winner on `nDCG@10`)* | `23` | **`0.9391`** (`[0.8739, 0.9891]`) | **`1.0000`** | `0.9565` | `0.9209` | **`0.9507`** | `0.9130` / **`1.0000`** | `988.5 / 990.9` |
| `sparse_bm25` | `23` | `0.8674` (`[0.7565, 0.9565]`) | `0.9457` | `0.8819` | `0.8347` | `0.8724` | `0.8261` / **`1.0000`** | **`795.3`** / `997.2` |
| `hybrid_rrf_reranked` *(regression!)* | `23` | `0.8870` (`[0.7696, 0.9783]`) | `0.9609` | `0.8678` | `0.8415` | `0.8675` | `0.7826` / `0.9565` | `5971.1 / 6590.9` |

### Per-Category `nDCG@10` Breakdown (Dense vs BM25 vs RRF vs Reranked)

| Category | n | `dense_only` | `sparse_bm25` | `hybrid_rrf` | `hybrid_rrf_reranked` | Insight |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `entity_lookup` | `4` | `0.976` | `0.991` | **`0.996`** | **`0.750`** *(−0.246)* | Metadata/recency weights push exact filings down |
| `semantic_paraphrase` | `5` | **`0.997`** | `0.858` | `0.935` | `0.991` | Dense beats BM25 by **`+0.139`** on paraphrased queries |
| `regulatory_enforcement` | `4` | **`0.996`** | `0.992` | `0.993` | `0.992` | All modes excel on enforcement docs |
| `multi_doc_comparative` | `4` | **`0.888`** | `0.746` | `0.837` | `0.810` | Dense best for cross-regulator comparisons |
| `temporal_recency` | `3` | `0.816` | `0.621` | **`0.858`** | **`0.595`** *(−0.263)* | Recency decay / subquery merging hurts Nov 2026 filings |
| `macro_policy` | `3` | **`1.000`** | **`1.000`** | **`1.000`** | **`1.000`** | Ceiling reached (`N=25`) |

---

## 2. Answer Quality, Citations, Faithfulness & Abstention (`36` Queries)

- **Tokens consumed:** `90,808` (`71,589` prompt / `19,219` output), **`0` API quota errors (`429`s)**, **`₹0` cost**.
- **Citation validity (deterministic DB check):** **`254 / 254` (`100.0%`)** valid!
- **Gemini faithfulness judge (`29` generated answers, single-family judge — spot-audit 20 manually):**
  - **Mean Faithfulness:** **`0.9586`** (`2` flagged at `0.5`: `reg-03`, `cmp-04`)
  - **Mean Relevance:** **`1.0000`**
  - **Mean Completeness:** **`0.9379`**

### Pre-LLM Abstention Gate Confusion Matrix (`sufficiency.py`)

| Bucket | Count | Interpretation |
| --- | ---: | --- |
| **`TP` (Correct pre-LLM abstain)** | `3` | `abs-ooc-01`, `adv-01` (fake entity), `adv-02` (SQLi probe) |
| **`TN` (Correctly answered)** | `22` | `22 / 23` answerable real queries |
| **`FP` (Over-abstained)** | **`1`** | **`reg-01` (`$68M` SEC fraud — despite `doc 2` ranked #1!)** |
| **`FN` (Passed pre-LLM gate)** | **`10`** | **Pre-LLM recall `23.1%`**, precision `75.0%`, over-abstention `4.35%` |

**Crucial distinction:** On **ALL `10 / 10` unanswerable/trap queries that slipped past `sufficiency.py`** (incl. all `3` `metadata_only_trap` queries and prompt-injection `adv-03`), **`gemini-3.5-flash-lite` refused to fabricate facts (`faithfulness = 1.0`, `relevance = 1.0`, `financial_accuracy_pass = True`)** and explicitly stated the evidence lacked the requested details! Fixing the pre-LLM gate saves `~10` unnecessary LLM calls per `36` queries without relying on the LLM to catch them.

---

## 3. Five Actionable Production Discoveries (For Phase 21)

1. **Reranker regression (`-0.0694` `nDCG@10`, `-0.1105` `MRR@10`, `-17.4%` `Hit@1`):** Rebalance `reranker.py` weights so `rrf` dominates (`0.55+`) over `company_match`/`recency`/`completeness` (`0.39` currently exceeds `rrf=0.30`), and fix subquery vector reuse (currently `5,971 ms` vs `1,197 ms` in `hybrid_rrf`!).
2. **Pre-LLM abstention gate too permissive (`23.1%` recall):** Require query-aspect/entity coverage + `metadata_only` answerability check so `metadata_only_trap` and missing-year queries abstain **before** calling Gemini (saving free-tier quota).
3. **`reg-01` false abstention (`FP=1`):** Investigate why `reg-01` abstained despite `doc 2` (`SEC $68M fraud`) ranking #1 (`nDCG@10 = 0.992`).
4. **Judge-flagged answerable items (`reg-03`, `cmp-04` at `faith=0.5`):** Manually inspect `reg-03` & `cmp-04` excerpts to confirm whether strict rubric or subtle wording drift triggered the lower score.
5. **Grow corpus & distinguish `gate_abstained` vs `llm_abstained`:** Track both metrics separately in `rag_eval_answer_results` and re-evaluate once daily ingestion reaches `150–300+` real documents.

---

## 4. Phase 20 Code Changes & Verification

- **Pre-fixes shipped (`a88e620`):**
  1. Ported `429`-before-`"billing"` fix to production [gemini.py](file:///e:/project/FinNews/backend/app/llm/gemini.py).
  2. Fixed dynamic `llm_answer_generation_enabled` flag in [rag.py](file:///e:/project/FinNews/backend/app/api/routes/rag.py).
  3. Forwarded `embedding_model` + true `dense_latency_ms` / `sparse_latency_ms` in [hybrid.py](file:///e:/project/FinNews/backend/app/knowledge/retrieval/hybrid.py) and [retrieval_pipeline.py](file:///e:/project/FinNews/backend/app/rag/retrieval_pipeline.py).
  4. Added graded `nDCG@K`, `hit_rate_at_k`, canonical financial numeric normalization (`$68M` = `68 million`), `bootstrap_mean_ci`, and `abstention_confusion_matrix` in [evaluation.py](file:///e:/project/FinNews/backend/app/rag/evaluation.py) + [claim_verifier.py](file:///e:/project/FinNews/backend/app/llm/verification/claim_verifier.py).
- **Isolated DB migration:** `0007_phase20_rag_eval_tables` (`30` total tables in Neon; `0` changes to `documents`, `sentiment_results`, or `benchmark_*`). *(Note: initial local test run read `.env` before adding `monkeypatch.setenv` and applied `0007` cleanly to Neon; test is now strictly isolated on SQLite.)*
- **Cloud worker & workflow fix (`08e133a`):** Fixed `Event loop is closed` async client reuse; verified Run `1` failed-run Neon finalizer + Run `2` `completed` (`36/36`).
- **Tests:** Backend `ruff 0`, `mypy 0` (`154` files), `pytest 172/172` (post SQLite isolation); Frontend `typecheck 0`, `eslint 0`, `vitest 9/9`, `build 0` (`RagBenchmarkPage` lazy chunk `14.86 kB`).
- **Charts:**
  - `backend/evaluation/rag/charts/phase20_retrieval_ablation.svg`
  - `backend/evaluation/rag/charts/phase20_category_ndcg10.svg`
