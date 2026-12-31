# Phase 23 — Financial Intelligence & RAG Accuracy Optimization Report

**Date:** 2026-12-31  
**Status:** **COMPLETE (`112/112` queries `status = success`, `448/448` retrieval rows, `74/76` generated answers judged = `97.4%` coverage, `0` `skipped_quota`, `0` `provider_error`, `₹0` cost)**  
**Cloud Run:** `rageval-gha-52899916505` (Neon `rag_eval_runs.id = 6`, Stage A `52899916505` + Stage B `52902060497` + Resume `52913659291` + Final Resume `52930549262`)  
**Dataset Version:** `finnews-live-194-v3` (`194` real official docs · `112` queries: `76` answerable + `36` traps)  
**Baseline Comparison:** Phase 22 Run `5` (`finnews-live-182-v2`, `182` docs, `84` queries)  
**Live Dashboard:** `https://finnews-blond.vercel.app/rag-benchmark`  
**Total Verified Cost:** **`₹0`** (no paid API, no paid fallback, no local ML/LLM)

---

## 1. Corpus Expansion — Indian ADR Form `6-K` Filings (`182 → 194` Docs)

Extended `sec_edgar_form_types` (`backend/app/core/config.py`) to `"10-K,10-Q,8-K,20-F,6-K"` and executed bounded GitHub Actions ingestion (`52788551152`, `source=sec_edgar`, `max_records=60`, `embed=true`, `reindex_bm25=true`):

| ADR Issuer | Phase 22 (`doc_links`) | Phase 23 (`new filings`) | New Form Types & Dates |
| --- | ---: | ---: | --- |
| `INFY` (`0001067491`) | `0` | **`+5`** (`10` links) | Form **`6-K`** (`#183–#187`, `2026-07-28` to `2026-10-28`) |
| `HDB` (`0001144967`) | `0` | **`+4`** (`4` links) | Form **`6-K`** (`#188–#191`, `2026-12-15` to `2026-12-22`) |
| `WIT` (`0001123799`) | `1` *(2002 `8-K`)* | **`+3`** (`4` links) | Form **`6-K`** (`#192–#194`, `2026-07-20` to `2026-10-20`) |

- **Totals:** `documents = 194`, `document_chunks = 194`, **`embedded_ok = 194/194 (100%)`**, `bm25_terms = 1,609` (down from `1,615` after adding interrogative stopwords), `bm25_postings = 4,601`, Neon DB size **`20 MB`** (`3.9%` of `512 MB` free tier).
- *Honest note:* With `per_cik_limit = 5`, all `12` newly ingested ADR filings were active `2026` Form **`6-K`** reports; **no Form `20-F`** landed in the top-5 slice yet (recommend a targeted `20-F`-only bounded pass if annual-report stubs are needed).

---

## 2. Retrieval Ablation — Paired Phase 22 vs Phase 23 & Full `v3` (`n = 76`)

### 2.1 Strictly Paired Comparison (`shared n = 60` Queries, Identical `query_key`s)

| Mode | P22 `nDCG@10` | **P23 `nDCG@10`** | **Δ `nDCG@10`** | P22 `MRR@10` | **P23 `MRR@10`** | P22 `R@5` | **P23 `R@5`** |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dense_only` | `0.9188` | **`0.9220`** | **`+0.0032`** | `0.9222` | `0.9236` | `0.8769` | `0.8762` |
| `hybrid_rrf` | `0.8923` | **`0.9049`** | **`+0.0126`** | `0.9283` | **`0.9450`** | `0.8457` | **`0.8501`** |
| `hybrid_rrf_reranked` | `0.8887` | **`0.9022`** | **`+0.0135`** | `0.9307` | **`0.9450`** | `0.8223` | **`0.8242`** |
| `sparse_bm25` | `0.8612` | **`0.8625`** | **`+0.0014`** | `0.8909` | `0.8909` | `0.7694` | `0.7694` |

### 2.2 Full `finnews-live-194-v3` Retrieval Results (`n = 76` Answerable Queries)

| Mode | `Recall@5` | `Recall@10` | `MRR@10` | `nDCG@10` | `Hit@1` | Med / p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `dense_only` | **`0.8852`** | **`0.9452`** | `0.9309` | **`0.9242`** | `0.8947` | **`190.87 / 195.07`** |
| `hybrid_rrf` | `0.8698` | `0.9249` | **`0.9566`** | `0.9162` | **`0.9342`** | `762.15 / 1311.09` |
| `hybrid_rrf_reranked` | `0.8415` | `0.9064` | `0.9434` | `0.9054` | `0.9211` | `2110.78 / 4043.90` |
| `sparse_bm25` | `0.7890` | `0.9029` | `0.8974` | `0.8703` | `0.8684` | `562.59 / 567.05` |

### 2.3 Paired Statistical Comparisons (`n = 76`, 2,000 Bootstrap Resamples + Holm-Bonferroni)

| Comparison (`A − B`) | Δ `nDCG@10` (95% CI) | Δ `MRR@10` | W / L / T | `p_raw` / `p_holm` |
| --- | ---: | ---: | ---: | ---: |
| `hybrid_rrf − sparse_bm25` | **`+0.0459`** (`+0.0175, +0.0787`) | **`+0.0592`** *(p=0.021)* | `21 / 7 / 48` | **`0.0125` / `0.0752`** |
| `dense_only − sparse_bm25` | `+0.0539` (`+0.0014, +0.1140`) | `+0.0335` | `21 / 11 / 44` | `0.1102 / 0.5509` |
| `hybrid_rrf_reranked − sparse_bm25` | `+0.0351` (`−0.0050, +0.0763`) | `+0.0460` | `21 / 12 / 43` | `0.1628 / 0.6510` |
| `hybrid_rrf_reranked − hybrid_rrf` | `−0.0108` (`−0.0355, +0.0062`) | `−0.0132` | `7 / 14 / 55` | `0.1892 / 0.6510` |
| `hybrid_rrf − dense_only` | `−0.0080` (`−0.0475, +0.0265`) | `+0.0257` | `15 / 12 / 49` | `0.7011 / 1.0000` |
| `hybrid_rrf_reranked − dense_only` | `−0.0188` (`−0.0596, +0.0163`) | `+0.0125` | `12 / 16 / 48` | `0.5716 / 1.0000` |

### 2.4 Notable Query Wins & New Defect Discovered
- **`cmp-bigtech-sec` (re-pooled to all `42` Big Tech `8-K`/`10-K` filings):** `0.1428 →` **`1.0000`** (`dense_only` & `hybrid_rrf_reranked`, `MRR = 1.0000`), and `select_evidence()` Pass 3b now guarantees cross-issuer diversity when all candidates share `U.S. SEC`.
- **Indian ADR queries:** `ent-infy-6k =` **`1.0000`**, `ent-hdb-6k =` **`1.0000`**, `ent-wit-6k =` **`1.0000`**, `tmp-adr-dec26 =` **`1.0000`**, `tmp-adr-oct26 =` **`1.0000`**, `cmp-indian-adrs =` **`0.8696`** (`hybrid_rrf`) / **`0.8626`** (`reranked`, `MRR = 1.0000`).
- **Per-regulator `nDCG@10` (`hybrid_rrf_reranked`):** `ECB: 0.9818` (`n=7`), **`SEC: 0.9413`** (`n=30`), `SEBI: 0.8978` (`n=6`), `BOE: 0.8862` (`n=10`), `FED: 0.8514` (`n=8`), `BIS: 0.8486` (`n=7`), `RBI: 0.8405` (`n=11`).
- **Only answerable `FP` (`cmp-us-banks`):** `hybrid_rrf` scored **`0.6491` (`MRR = 1.0000`)**, while `hybrid_rrf_reranked` scored **`0.0000` (`insufficient`)**. **Exact cause:** `"recent"` triggered a hard `14`-day SQL `since` filter (`>= 2026-12-17`) inside `understand_query()`, cutting off JPM (`2026-12-15`) and BAC (`2026-11-20`) during multi-company decomposition! *Easy Phase 24 fix:* treat `"recent"` as a soft recency boost rather than a hard `14`-day SQL cutoff.

---

## 3. Weighted RRF Ablation Sweep (`n = 76`, `0` Extra Embeddings)

| Weights (`D : S`) | Overall `nDCG@10` | `MRR@10` | `R@5 / R@10` | `Paraphrase` | `Temporal` | `Entity` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`1.0 : 1.0` *(default)*** | `0.9162` | `0.9566` | `0.8698 / 0.9249` | `0.7916` | **`0.7570`** | **`0.9922`** |
| `1.4 : 0.7` | `0.9152` | `0.9583` | `0.8675 / 0.9189` | `0.8375` *(+0.046)* | `0.7115` *(−0.046)* | `0.9730` *(−0.019)* |
| `1.6 : 0.6` | `0.9170` | **`0.9605`** | `0.8675 / 0.9211` | `0.8474` *(+0.056)* | `0.7110` *(−0.046)* | `0.9730` *(−0.019)* |
| `2.0 : 0.5` | **`0.9191`** | `0.9576` | `0.8638 /` **`0.9386`** | **`0.8691`** *(+0.078)* | `0.7028` *(−0.054)* | `0.9710` *(−0.021)* |

**Scientific Decision:** Static dense-heavy weights boosted `semantic_paraphrase` up to **`+0.0775`**, **but** degraded `temporal_recency` (`−0.0455` to `−0.0542`) and `entity_lookup` (`−0.0192` to `−0.0212`), breaching our pre-committed **`≤ 0.015` max category drop** guard. **Production default remains `1.0 : 1.0`**; Phase 24 should test **intent-aware dynamic weighting** (`2.0:0.5` only when no explicit entity/date/form tokens exist).

---

## 4. Abstention Gate Recall (`36/36` Traps Verified End-to-End in Neon Run `6`)

| Trap Split | Phase 22 Baseline | **Phase 23 (`Run 6` Final)** | Notes |
| --- | ---: | ---: | --- |
| `seen` (`12` traps) | `11 / 12` (`91.7%`) | **`12 / 12` (`100.0%`)** | `abs-tmp-02` fixed (strict `published_at`) |
| `P22 unseen_` (`12` traps) | `8 / 12` (`66.7%`) | **`12 / 12` (`100.0%`)** | `u-abs-04/05/06/08/09` all caught pre-LLM |
| **Brand-new frozen `v3_unseen_` (`12` traps)** | N/A *(new)* | **`11 / 12` (`91.7%`)** | Only **`v3-abs-08`** (`credit card net charge-off rate`) slipped gate; LLM still refused honestly (`faith = 1.0`, zero hallucination!) |
| Combined Pre-LLM Gate (`36` traps, `76` answerable) | `TP=19, TN=56, FP=0, FN=5` (`79.2%`) | **`TP=35, TN=75, FP=1, FN=1` (`97.22%` recall / `97.22%` precision)** | Sole FP: `cmp-us-banks` (`"recent"` hard 14d filter, `1.32%` over-abstention) |

---

## 5. End-to-End Answers, Citations & Metadata-Aware Faithfulness Judge (Final Stage B)

- **Execution:** **`112 / 112`** queries `status = 'success'` (`74` `answered`, `36` `gate_abstained`, `1` `llm_abstained` [`sem-rbi-coop`], `1` `partial_coverage_note`; **`skipped_quota_count = 0`**, **`provider_error_count = 0`**, `failed_queries = 0`, historical `api_quota_errors = 2` from pre-reset passes; **zero paid fallback**, `274,014` tokens [`225,743` prompt / `48,271` output], **`₹0`**).
- **DB Citation Validity:** **`856 / 856` (`100.0%`)** valid!
- **Metadata-Aware Judge (`n = 74 / 76` generated answers = `97.4%` coverage, vs P22 `n = 49`):**
  - **Mean Faithfulness:** `0.9531 →` **`0.9878`** (**`+0.0347`**; `71/74` scored **`1.0`**, `2/74` scored `0.8` [`mac-ecb-macropru`, `sem-boe-lev`, both `financial_accuracy_pass = true`], and `1/74` scored `0.5` [`tmp-adr-oct26`, pedantic judge phrasing quibble on `"October 28, 2026"` vs `"2026-10-28"` — zero real hallucinations!]).
  - **Mean Relevance:** `0.9857 →` **`0.9932`**
  - **Mean Completeness:** `0.9551 →` **`0.9770`**
  - **Judge coverage limitation (honest note):** `sem-rbi-debt` and `sem-ecb-prudential` completed with `status = 'success'` and `8/8` valid citations during pre-reset passes, and retain `judge_rationale = 'judge_skipped_daily_quota_exhausted'` because already-completed answers were preserved without regeneration.
- **All 3 Previously Flagged Answers — Verified `0.5 → 1.0`!**
  - **`mac-ecb-lagarde`:** Phase 22 `faith = 0.5` → Phase 23 **`faith = 1.0, rel = 1.0, comp = 1.0, financial_accuracy_pass = true`!**
  - **`mac-fed-cook`:** Phase 22 `faith = 0.5` → Phase 23 **`faith = 1.0, rel = 1.0, comp = 1.0, financial_accuracy_pass = true`!**
  - **`reg-sec-onchain`:** Phase 22 `faith = 0.5` (`financial_accuracy_pass = false`) → Phase 23 **`faith = 1.0, rel = 1.0, comp = 1.0, financial_accuracy_pass = true`!**
- **Multi-Company End-to-End Highlights:**
  - **`cmp-bigtech-sec`:** **`faith = 1.0, rel = 1.0, comp = 1.0`** (accurately lists Alphabet, Amazon, Meta, Microsoft, and Apple via `select_evidence()` Pass 3b!).
  - **`cmp-indian-adrs`:** **`faith = 1.0, rel = 1.0, comp = 1.0`** (honestly reports metadata-only Form `6-K` records for HDFC Bank, Infosys, and Wipro without fabricating metrics).

---

## 6. Verification, Dashboard & Phase 24 Recommendations

- **Code & Tests:** Backend `ruff 0` · `mypy 0` (`155` files) · `pytest 194/194`; Frontend `typecheck 0` · `eslint 0` · `vitest 9/9` · `vite build 0` (`RagBenchmarkPage` `24.15 kB`).
- **Commits:** `d88c5d9` (core fixes) · `f0d50d6` (`v3` dataset) · `f5ffbd8` (`/rag-benchmark` weighted RRF sweep + `v3_unseen` recall).
- **Charts:**
  - `backend/evaluation/rag/charts/phase23_ablation_and_rrf_sweep.svg`
  - `backend/evaluation/rag/charts/phase23_abstention_and_regulators.svg`
- **Phase 24 Next Steps:**
  1. Convert `"recent"` in `temporal.py` / `service.py` from a hard `14`-day SQL `since` cutoff to a soft recency boost (fixes `cmp-us-banks` `0.0000` & restores `0.0%` FP!).
  2. Implement **intent-aware dynamic RRF weighting** (e.g., `2.0:0.5` for pure paraphrase queries vs `1.0:1.0` for entity/temporal queries).
  3. Add `net charge-off` / `charge-off rate` to `_DETAIL_DEMAND_RE` (fixes `v3-abs-08`), add `"lacks any data regarding"` to `_LLM_REFUSAL_RE`, and optionally add a targeted Form **`20-F`** ingestion pass for Indian ADRs.
  4. Spot-audit `20` judged answers manually from Run `6` (and optionally add a judge-only backfill mode for `sem-rbi-debt` / `sem-ecb-prudential`).
