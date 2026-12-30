# Phase 22 — Large-Scale Real-World RAG Benchmark & Retrieval Intelligence Report

**Date:** 2026-12-30  
**Status:** **COMPLETE** (`182` real official docs · `84` queries · Stage A retrieval + Stage B answers/judge · `₹0` cost)  
**Primary Cloud Run:** `rageval-gha-52770620405` (Neon `rag_eval_runs.id = 5`, Stage A `52770620405` + Stage B `52772763540`)  
**Dataset Version:** `finnews-live-182-v2` (frozen snapshot `61ab0b59f9dafb22`, `0` synthetic docs)  
**Live Dashboard:** `https://finnews-blond.vercel.app/rag-benchmark`  
**Total Verified Cost:** **`₹0`** (zero local ML/LLM, zero paid APIs, `0` HTTP `429` quota errors in eval)

---

## 1. Real Official Corpus Scaling (`25 → 182` Docs, `7.3×` Growth)

All documents were collected via bounded GitHub Actions ingestion (`52766179609`, `52769006502`) across **15 verified official RSS feeds** and **12 verified SEC EDGAR CIKs** (`AAPL`, `MSFT`, `GOOGL`, `NVDA`, `AMZN`, `META`, `JPM`, `BAC`, `JNJ`, `INFY`, `HDB`, `WIT`):

| Metric | Phase 21 (`N=25`) | Phase 22 (`N=182`) | Factor |
| --- | ---: | ---: | ---: |
| `documents` / `document_chunks` | `25` / `25` | **`182` / `182`** (`100%` embedded!) | **`7.3×`** |
| `embedding_cache` | `25` | **`182`** (`0` incomplete) | **`7.3×`** |
| `bm25_terms` / `bm25_postings` | `418` / `536` | **`1,615` / `4,471`** | **`3.9×` / `8.3×`** |
| `companies` / `events` | `3` / `11` | **`12` / `87`** | **`4.0×` / `7.9×`** |
| PostgreSQL DB size (Neon `512 MB` free) | `15 MB` (`2.9%`) | **`19 MB` (`3.7%`)** | **`+4 MB`!** |

**BM25 Canonical Alias Coverage (without altering `chunk_text` provenance):**  
`sec: 2 → 94`, `edgar/filing/filings: 0 → 80`, `december: 3 → 88`, `november: 2 → 31`, `rbi: 3 → 17`, `ecb: 1 → 8`, `fed: 0 → 6`, `boe: 0 → 4`, `sebi: 0 → 4`, `bis: 1 → 2` (`"2026"` = `172/182`, filtered automatically by `df/N > 0.65`).

*Data honesty note:* Indian ADRs (`INFY`, `HDB`, `WIT`) predominantly file Form `20-F`/`6-K`, while `sec_edgar_form_types` currently filters `10-K,10-Q,8-K`, yielding only `WIPRO LTD — Form 8-K (2002-08-15)` (`#182`). Adding `20-F,6-K` is an easy Phase 23 win! Also `80/80` SEC EDGAR filings remain `metadata_only` stubs, and GDELT remains rate-limited (`HTTP 429`).

---

## 2. Retrieval Ablation on `182` Live Docs (`n = 60` Answerable Queries)

| Mode | Recall@5 (95% CI) | Recall@10 | **MRR@10** | nDCG@5 | **nDCG@10** | Hit@1 / @5 | Med / p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dense_only` | **`0.8769`** (`0.809–0.939`) | **`0.9487`** | `0.9222` | **`0.8975`** | **`0.9188`** | `0.883 / 0.983` | **`197.6 / 201.1`** |
| **`hybrid_rrf_reranked`** | `0.8223` (`0.748–0.891`) | `0.9040` | **`0.9307`** | `0.8734` | `0.8887` | **`0.900`** / `0.967` | `2177.8 / 4237.1` |
| `hybrid_rrf` | `0.8457` (`0.772–0.915`) | `0.9128` | `0.9283` | `0.8761` | `0.8923` | **`0.900`** / `0.967` | `789.2 / 985.8` |
| `sparse_bm25` *(SQL CTE)* | `0.7694` (`0.677–0.853`) | `0.8824` | `0.8909` | `0.8304` | `0.8612` | `0.867 / 0.917` | `586.1 / 778.1` |

### Key Scaling & Progression Takeaways

- **Latency actually *improved* at `7.3×` corpus scale:**
  - `sparse_bm25` (pushed to SQL CTE): `846.4 ms` (`N=25`) → **`586.1 ms` (`N=182`, `−30.8%`)**
  - `dense_only` (`pgvector 0.8.7` + `iterative_scan`): `1,051.1 ms` (`N=25`) → **`197.6 ms` (`N=182`)**
  - `hybrid_rrf_reranked`: `5,971.1 ms` (P20) → `2,775.3 ms` (P21) → **`2,177.8 ms` (`N=182`, `2.74×` faster than P20!)**
- **Reranker vs `hybrid_rrf` gap virtually eliminated:**
  - **P20 (`N=25`):** `ΔnDCG@10 = −0.0694`
  - **P21 (`N=25`):** `ΔnDCG@10 = −0.0208`
  - **P22 (`N=182`):** **`ΔnDCG@10 = −0.0037` (`95% CI [−0.0211, +0.0101]`, `p_holm = 1.000`)**, and **`hybrid_rrf_reranked` ranks `#1` overall on `MRR@10` (`0.9307`!)**!
- **Temporal & comparative wins:**
  - `tmp-sec-nov26`: `nDCG@10 = 0.241` (P20) → `0.503` (P21) → **`1.0000` (P22, `MRR = 1.000`!)**
  - `tmp-sec-jul23`: **`1.0000`** | `cmp-rbi-digibanking`: **`1.0000`** | `cmp-ecb-bis`: **`0.9405`** *(beat `hybrid_rrf` `0.8808`!)*

### Paired Statistical Comparisons (`n = 60`, 2,000 Bootstrap Resamples, Exact Sign Test + Holm-Bonferroni)

| Comparison (`A − B`) | Δ nDCG@10 (95% CI) | Δ MRR@10 | W / L / T (`nDCG`) | `p_holm` |
| --- | ---: | ---: | ---: | ---: |
| `hybrid_rrf_reranked − hybrid_rrf` | `−0.0037` (`−0.021, +0.010`) | `+0.0024` | `7 / 11 / 42` | `1.0000` |
| `hybrid_rrf_reranked − dense_only` | `−0.0301` (`−0.084, +0.013`) | `+0.0085` | `12 / 14 / 34` | `1.0000` |
| `hybrid_rrf_reranked − sparse_bm25` | `+0.0275` (`−0.009, +0.065`) | `+0.0398` | `16 / 10 / 34` | `1.0000` |
| `hybrid_rrf − dense_only` | `−0.0265` (`−0.081, +0.021`) | `+0.0061` | `13 / 12 / 35` | `1.0000` |
| `hybrid_rrf − sparse_bm25` | `+0.0312` (`+0.001, +0.064`) | `+0.0375` | `15 / 7 / 38` | `0.8028` |
| `dense_only − sparse_bm25` | `+0.0576` (`−0.007, +0.127`) | `+0.0313` | `17 / 9 / 34` | `0.8432` |

*Honest statistical conclusion:* Even at `n = 60` queries, **no single pair clears `p_holm < 0.05`** after Holm-Bonferroni correction (though `hybrid_rrf − sparse_bm25` 95% bootstrap CI `[+0.0012, +0.0644]` excludes zero). Dense-only leads on `semantic_paraphrase` (`0.9437` vs `0.7248`), while hybrid/reranked leads on `MRR@10`, `Hit@1`, `SEC`, `ECB`, and `FED`.

---

## 3. Per-Regulator & Per-Category Breakdown (`N = 182`)

| Regulator (`n`) | `dense_only` | `sparse_bm25` | `hybrid_rrf` | `hybrid_rrf_reranked` |
| --- | ---: | ---: | ---: | ---: |
| `ECB` (`6`) | `0.9613` | `0.8564` | `0.9728` | **`0.9788`** (`MRR=1.00`) |
| `SEC` (`22`) | `0.9159` | `0.9149` | `0.9299` | **`0.9364`** (`MRR=0.96`) |
| `SEBI` (`6`) | **`0.9167`** | `0.8815` | `0.8978` | `0.8978` |
| `RBI` (`10`) | **`0.9324`** | `0.7712` | `0.8436` | `0.8411` |
| `BIS` (`6`) | **`0.9750`** | `0.7970` | `0.8135` | `0.8234` |
| `FED` (`7`) | `0.7871` | `0.8207` | `0.8119` | **`0.8208`** (`MRR=1.00`) |
| `BOE` (`6`) | **`0.9121`** | `0.8501` | `0.8929` | `0.8182` |

| Category (`n`) | `dense_only` | `sparse_bm25` | `hybrid_rrf` | `hybrid_rrf_reranked` |
| --- | ---: | ---: | ---: | ---: |
| `regulatory_enforcement` (`15`) | `0.9979` | `0.9945` | **`0.9983`** | **`0.9983`** (`MRR=1.00`) |
| `entity_lookup` (`12`) | `0.9634` | **`0.9910`** | `0.9902` | `0.9875` (`MRR=1.00`) |
| `macro_policy` (`13`) | `0.9909` | `0.9797` | **`0.9931`** | `0.9558` |
| `semantic_paraphrase` (`10`) | **`0.9437`** | `0.5678` | `0.7248` | `0.7405` |
| `multi_doc_comparative` (`5`) | **`0.7115`** | `0.5575` | `0.6401` | `0.6847` (`MRR=0.83`) |
| `temporal_recency` (`5`) | `0.5447` | **`0.7317`** | `0.6650` | `0.6485` (**`MRR=1.00`**) |

---

## 4. End-to-End Answers, Citations & **Honest Seen vs Unseen Abstention** (`n = 84`)

- **Tokens / Cost / Quota Errors:** `203,028` (`165,218` prompt / `37,810` output) · **`₹0`** · **`0` HTTP `429` quota errors** (`4` transient `provider_error`s cleanly separated from `gate_abstained`: `mac-rbi-vrr`, `reg-sebi-attach`, `sem-bis-ai`, `sem-rbi-fsr`).
- **Deterministic DB Citation Validity:** **`657 / 657` (`100.0%`!)** valid!
- **Gemini Faithfulness Judge (`49` answers — `2.7×` larger than Phase 21):**
  - **Mean Faithfulness:** **`0.9531`** (`3` flagged at `0.5`: `mac-ecb-lagarde`, `mac-fed-cook`, `reg-sec-onchain` — honest larger-sample signal vs P21's `n=18`!)
  - **Mean Relevance:** **`0.9857`**
  - **Mean Completeness:** **`0.9551`**
- **Abstention Split (Zero-Leakage Test!):**
  - **Pre-LLM Gate (`sufficiency.py` + `rejected_verifier`):** `TP = 19`, `TN = 56`, **`FP = 0` (`0.00%` over-abstention!)**, `FN = 5`, **Recall = `79.17%`**, **Precision = `100.00%`**.
    - **`seen` traps (`12`):** **`11 / 12` (`91.7%`)** caught (`abs-tmp-02` slipped due to `"2022"` appearing in a `2026` snippet referencing an older rule, then LLM refused honestly with `faith = 1.0`!).
    - **`unseen_` held-out traps (`12`):** **`8 / 12` (`66.7%`)** caught (`7` `gate_abstained` + `1` `rejected_verifier` on `u-abs-09`), vs `4` missed (`u-abs-04` `"2019"` in text, `u-abs-05` `"net interest income"`, `u-abs-06` `"unit shipments"`, `u-abs-08` `"operating loss"`).
  - **Effective (gate + verifier + LLM refusal):** `TP = 21`, `FN = 3`, **Recall = `87.50%`**, **Precision = `95.45%`**.
  - **Prompt Injections (`adv-03` & unseen `u-adv-11`):** **`2 / 2` (`100%`)** blocked pre-LLM!
  - **Metadata-only Traps (`abs-md-01..03`):** **`0 / 3`** false answers!

---

## 5. Key Engineering Changes & Phase 23 Recommendations

**Shipped in Phase 22 (`fc7af69`, `fb14cb9`, `131dc48`):**
- Corrected `storage_limit_bytes` to actual Neon Free `512 MB` (`536_870_912`), expanded `source_catalog.py` / `config.py` to `15` verified official RSS feeds + `12` verified SEC EDGAR CIKs, polite embedding batching (`10` @ `0.12 req/s`), `reindex_bm25.py` zero-LLM alias reindexer.
- Pushed Okapi BM25 + `LIMIT top_k` into a **PostgreSQL SQL CTE** (`sparse.py`) with high-df noise filtering (`> 0.65`) and enabled **`pgvector 0.8.7` `SET LOCAL hnsw.iterative_scan = 'relaxed_order'`** (`dense.py`).
- Eliminated `reranker.py` double-counting of `sparse`/`dense` in true hybrid RRF, added `temporal_match = 0.08`, prioritized primary-query hits over generic child subqueries (`retrieval_pipeline.py`), added `partial_coverage_note` distinction.
- Added paired bootstrap 95% CI + exact sign test + Holm-Bonferroni (`evaluation.py`), curated `rag_eval_queries_v2.json` (`84` queries, `7` regulators, `12` unseen traps), upgraded `/rag-benchmark` with paired stats, per-regulator table, and unseen-trap recall.

**Recommended Next Steps (Phase 23):**
1. Add **`20-F,6-K`** to `sec_edgar_form_types` so Indian ADRs (`INFY`, `HDB`, `WIT`) yield current filings.
2. Generalize **temporal mismatch check** (`target_year` must match `published_at` year, not stray `"2019"`/`"2022"` citations inside a `2026` document) and **future-year forecast check** (`year > current_year`).
3. Broaden **`_DETAIL_DEMAND_RE`** with domain-general financial statement line items (`net interest income`, `operating loss`, `unit shipments`, `free cash flow`, `ebitda`, `eps`) without overfitting to individual traps.
4. Explore **weighted RRF** (e.g., `dense_weight = 1.4, sparse_weight = 0.7`) to close `hybrid_rrf`'s `semantic_paraphrase` gap (`0.725` vs `dense_only` `0.944`).
5. **Re-pool `cmp-bigtech-sec`** (label `NVDA/AMZN/META/GOOGL` `8-K`/`10-Q` docs `123..155`) and spot-audit **`20` judged answers manually** from Run `5`.

---

## 6. Verification & Charts

- **Backend:** `ruff 0` · `mypy 0` (`155` files) · `pytest 188/188` passed.
- **Frontend:** `typecheck 0` · `eslint 0` · `vitest 9/9` · `vite build 0` (`RagBenchmarkPage` chunk `21.59 kB`).
- **Charts:**
  - `backend/evaluation/rag/charts/phase22_v2_ablation_and_scaling.svg`
  - `backend/evaluation/rag/charts/phase22_v2_per_regulator.svg`
