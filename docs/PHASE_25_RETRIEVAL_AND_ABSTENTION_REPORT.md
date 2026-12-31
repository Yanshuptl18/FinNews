# FinNews Phase 25 — Multi-Company Retrieval Preservation, Abstention Generalization & Evidence Consistency Report

**Date:** 2026-12-31  
**Verdict:** **COMPLETE**  
**Cost:** **₹0.00** (Gemini Developer API free tier + GitHub Actions + Neon Free + Render Free + Vercel Hobby; zero paid APIs, zero Ollama, zero local LLM/ML)  
**Neon Evaluation Run:** `8` (`rageval-gha-52946267253`) — immutable baseline preserved at Run `7` (`rageval-gha-52936367274`)  
**Dataset:** `finnews-live-200-v5` (`133` real-world queries: `87` answerable, `46` traps over `200` live official SEC/RBI/SEBI/Fed/ECB/BoE/BIS documents)  
**Code Commit:** `26db7f6` (Render deploy `dep-dcr2m67f3r2c73852el0` live)

![Phase 25 RAG progression, cmp-adr-20f fix, and abstention metrics](../backend/evaluation/rag/charts/phase25_progression_and_constraints.svg)

---

## 1. Executive Summary

Phase 25 resolved all three verified defects from Phase 24 Run `7` and validated them end-to-end on a clean, drift-free `133`-query real-corpus benchmark (Run `8`, `532/532` retrieval rows, `133/133` answer rows, `89/89` judged rows, `0` quota errors, `0` provider errors, `corpus_drift_detected = false`):

1. **Task A — Multi-company filing constraint preservation (`decomposer.py`):** Eliminated the `cmp-adr-20f` reranking regression, lifting `hybrid_rrf_reranked` `nDCG@10` from **`0.1310` to `0.9419` (`+0.8109`)** with `Recall@10 = 1.0000` and `MRR@10 = 1.0000`. Overall **`hybrid_rrf_reranked` (`0.9245`) beat `hybrid_rrf` (`0.9213`) for the first time across Phases 20–25**.
2. **Task B — Abstention generalization (`retrieval_pipeline.py`, `sufficiency.py`):** Fixed all three Phase 24 misses (`v4-abs-01`, `v4-abs-02`, `v4-abs-03`), achieving **`TP=44, TN=87, FP=0, FN=2`** (`Recall = 95.65%`, `Precision = 100.00%`, `0.00%` over-abstention). Fresh frozen held-out **`v5_unseen`** traps scored **`5/6` (`83.33%`)** pre-LLM; both remaining gate FNs (`v3-abs-01`, `v5-abs-01`) were honestly refused by the LLM (`faithfulness = 1.0`).
3. **Task C — Forensic root cause of `tmp-sec-jul23` (`FP=1` in Run 7):** Proved from exact Neon UTC timestamps that Run 7's sole false positive was **not** caused by `evidence_limit=8` vs `10`. Scheduled retention cleanup (`cleanup_runs #2`) executed **mid-run** between Stage A and Stage B, deleting the 7 July 2023 SEC litigation releases (`#66–#72`) and 1 expired 2002 SEC 8-K (`#182`). Added an active-evaluation deferral lock in `cleanup_expired_data.py` and `corpus_drift_detected` tracking in `rag_eval_worker.py`.

---

## 2. Phase 24 (Run 7) vs Phase 25 (Run 8) Summary

| Metric | Phase 24 Run `7` (`v4`, `n=122`) | Phase 25 Run `8` (`v5`, `n=133`) | Delta |
|---|---:|---:|---:|
| Corpus Docs (snapshot hash) | 200 (`da668bc6fe9569ac`) | 200 (`31e58f2d399449e3`) | 0 (drift: `false`) |
| `hybrid_rrf_reranked` `nDCG@10` | 0.9103 | **0.9245** | **+0.0142** |
| `hybrid_rrf_reranked` `MRR@10` | 0.9489 | **0.9636** | **+0.0147** |
| `hybrid_rrf_reranked` `Hit@1` / `Hit@5` | 0.9268 / 0.9756 | **0.9425 / 0.9885** | **+0.0157 / +0.0129** |
| `hybrid_rrf_reranked` `p95` Latency | 4,314.57 ms | **3,702.32 ms** | **-612.25 ms (-14.2%)** |
| `hybrid_rrf` (`1:1`) `nDCG@10` | 0.9188 | 0.9213 | +0.0025 |
| `adaptive_dynamic` RRF (`rrf_sweep`) `nDCG@10` | 0.9322 | **0.9309** (`#1` overall) | -0.0013 |
| `dense_only` `nDCG@10` | 0.9227 | 0.9295 | +0.0068 |
| `sparse_bm25` `nDCG@10` | 0.8726 | 0.8700 | -0.0026 |
| `cmp-adr-20f` reranked `nDCG@10` | 0.1310 | **0.9419** | **+0.8109** |
| Pre-LLM Gate TP / TN / FP / FN | 37 / 81 / 1 / 3 | **44 / 87 / 0 / 2** | **FP → 0, FN → 2** |
| Pre-LLM Gate Recall / Precision | 92.50% / 97.37% | **95.65% / 100.00%** | **+3.15 pp / +2.63 pp** |
| Citation Validity | 948 / 948 (100.0%) | **1,034 / 1,034 (100.0%)** | +86 valid citations |
| Avg Faithfulness / Relevance / Completeness | 0.9952 / 0.9867 / 0.9711 | **0.9910 / 0.9966 / 0.9764** | 0/89 `< 0.8` |
| Quota / Provider Errors | 0 / 0 | **0 / 0** | Clean one-shot |
| Total Tokens / Cost | 301,852 / ₹0 | 333,045 / **₹0** | ₹0 |

---

## 3. Task A — Multi-Company Filing Constraint Preservation

### Root Cause
In `backend/app/rag/query_understanding/decomposer.py`, multi-company decomposition discarded explicit SEC filing forms and period constraints, rewriting `"Compare Form 20-F annual reports from Infosys, HDFC Bank, and Wipro"` into generic `"<company> financial developments"` subqueries. Newer Form `6-K` filings (`#188–#194`) therefore outranked the Form `20-F` annual reports (`#195–#200`).

### Fix
Added `extract_preserved_constraints()` matching `Form 20-F`, `6-K`, `10-K`, `10-Q`, `8-K`, `S-1`, `DEF 14A` (including `/A` amendments), report qualifiers (`annual/quarterly/current reports?`), and explicit period tokens (`FY2026`, `Q1–Q4 2026`, month-year, bare year). Unconstrained multi-company queries remain unchanged (`"<company> financial developments"`).

### Measured Impact (Run `8`)
| Query | `hybrid_rrf` `nDCG@10` | `hybrid_rrf_reranked` `nDCG@10` | `Recall@10` | `MRR@10` |
|---|---:|---:|---:|---:|
| **`cmp-adr-20f`** (Form 20-F) | 0.8573 | **0.9419** (was `0.1310`) | **1.0000** | **1.0000** |
| `cmp-indian-adrs` (Form 6-K) | 0.7334 | **0.8760** | 0.8000 | 1.0000 |
| `cmp-bigtech-sec` (8-K / 10-K) | 0.7084 | **0.9364** | 0.2143 | 1.0000 |
| `cmp-us-banks-10q` (Form 10-Q) | 0.8592 | **0.8592** | 1.0000 | 1.0000 |
| `cmp-us-banks` (soft recency) | 0.6491 | **0.6491** (`sufficient`) | 0.6000 | 1.0000 |
| `cmp-bigtech-10q` (note below) | 1.0000 | 0.7502 | 0.6000 | 1.0000 |

Category `multi_doc_comparative` (`n = 12`): `hybrid_rrf_reranked = 0.8541` vs `hybrid_rrf = 0.8314` (`+0.0227`).  
End-to-end `cmp-adr-20f` answer: `grounded_with_limitations`, `faithfulness = 1.0`, `relevance = 1.0`, `completeness = 1.0`.

---

## 4. Task B — Abstention Generalization

### Root Causes & Fixes
1. `v4-abs-01` (`loan loss provision`): Extended `_DETAIL_DEMAND_RE` with `loan loss provisions?`, `credit loss provisions?`, `provisions? for (?:credit|loan) losses?`.
2. `v4-abs-02` (`attrition rate`): Extended `_DETAIL_DEMAND_RE` with workforce metrics (`attrition(?:\s+rate)?`, `employee turnover`, `turnover rate`, `headcount`, `employee count`, `workforce size`, `utilization rate`, `churn rate`) plus financial ratios (`net/gross profit`, `gross margin`, `operating cash flow`, `book value`, `cet1 ratio`, `tier 1 capital`, `roe`, `roa`, `nim`).
3. `v4-abs-03` (`ICICI Bank`): Verified `doc #197` achieved dense cosine `0.722953 >= 0.72`, silently overriding `missing_key_subjects = ('ICICI', 'FY2026')`. Added:
   - `_FISCAL_TOKEN_RE` skipping `FY2026` / `Q1–Q4` from missing-subject noise.
   - Accent folding (`_fold_ascii`) so `"Vujcic"` matches `"Vujčić"` (`doc #85`).
   - `_filter_strict_missing_entities()` enforcing `strict_entity_dense_override = 0.92` for all-caps acronyms (`ICICI`, `KOTAK`) and CamelCase brands (`SpaceX`, `NebulaVault`) while keeping TitleCase descriptive words (`Frankfurt`, `Governor`) at `0.72` (zero false positives on `sem-ecb-wage` or `mac-fed-cook`).
   - Ordered entity checks **before** `metadata_only_detail_trap` in `sufficiency.py` to distinguish missing entities from missing metrics.
4. Tightened `_LLM_REFUSAL_RE` in `rag_eval_worker.py` to match `"are not provided."`, `"cannot be retrieved"`, and `"no documents or data related to"`.

### Recall Breakdown by Split (Run `8`, `FP = 0/87`)
| Split | Pre-LLM TP / Total | Recall | Notes |
|---|---:|---:|---|
| `seen` | 12 / 12 | **100.0%** | Zero regressions |
| `unseen` (P22) | 12 / 12 | **100.0%** | Zero regressions |
| `v3_unseen` (P23) | 11 / 12 | **91.7%** | `v3-abs-01` (`TCS`) LLM refused honestly (`faith=1.0`) |
| `v4_unseen` (P24) | 4 / 4 | **100.0%** | `v4-abs-01/02/03/04` all caught pre-LLM |
| `v5_unseen` (P25 frozen) | 5 / 6 | **83.3%** | `v5-abs-01` (`gross margin`) `llm_abstained` (`faith=1.0`) |
| **All Traps** | **44 / 46** | **95.65%** | **0/87 false positives; 46/46 non-hallucinated** |

---

## 5. Task C — Forensic Retention Timeline & Evidence-Limit Consistency

Exact Neon UTC timeline explaining Phase 24 Run `7`'s lone false positive (`tmp-sec-jul23`):
- `2026-12-31T09:14:56Z` — Run `7` Stage A (`tmp-sec-jul23`): `hybrid_rrf`, `hybrid_rrf_reranked`, and `sparse_bm25` returned `nDCG@10 = 1.0`, `Recall@10 = 1.0` (`docs #66–#72`).
- `2026-12-31T09:41:57Z` — Delayed daily ingestion cron (`52941566048`) inserted 8 new official docs (`#201–#208`).
- `2026-12-31T09:43:07Z–09:43:23Z` — Retention cleanup (`cleanup_runs #2`) purged 7 expired news/RSS docs (`#66–#72`, July 2023 SEC litigation releases >90 days old) and 1 expired SEC doc (`#182`, Wipro 2002 Form 8-K >730 days old). Net row count stayed `208 − 8 = 200`.
- `2026-12-31T09:51:29Z` — Run `7` Stage B ran `tmp-sec-jul23` 8 minutes after `#66–#72` were deleted and honestly returned `gate_abstained` (`evidence_only_insufficient`).

**Fixes applied & verified:**
- `backend/app/jobs/cleanup_expired_data.py` defers deletion while any `rag_eval_runs` row has `status = 'running'` and an unexpired `lock_expires_at` (unit-tested in `test_retention_cleanup_defers_while_rag_eval_lock_is_active`).
- `backend/evaluation/rag/rag_eval_worker.py` logs and persists `corpus_drift_detected` on resume (Run `8` confirmed `false`, identical hash `31e58f2d399449e3`).
- `evidence_limit` in `(6, 8, 10, 12)` tested deterministically in `test_evidence_limit_consistency_across_6_8_10_12` (consistent `sufficient` across all four limits).
- In `finnews-live-200-v5`, the 3 expired-doc queries (`ent-wit-8k`, `reg-sec-lit23`, `tmp-sec-jul23`) were removed honestly and replaced with 8 live queries over `#201–#208` and multi-company Form `10-Q` sets plus 6 fresh `v5_unseen_` traps.

---

## 6. Adaptive RRF Validation (`rrf_sweep`, `n = 87`) & Paired Statistics

Phase 24's validated `rrf_dynamic_enabled = True` (`2.0:0.5` for pure semantic paraphrases, `1.0:1.0` otherwise) remained unchanged and generalized cleanly to `v5`:

| Config | Overall `nDCG@10` | `MRR@10` | `Recall@10` | `semantic_paraphrase` | `entity_lookup` | `temporal_recency` | `multi_doc_comp` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `1.0:1.0` | 0.9213 | 0.9636 | 0.9324 | 0.8087 | 0.9843 | 0.7537 | 0.8314 |
| `1.4:0.7` | 0.9192 | 0.9636 | 0.9280 | 0.8468 | 0.9638 | 0.7072 | 0.8284 |
| `1.6:0.6` | 0.9178 | 0.9636 | 0.9280 | 0.8474 | 0.9624 | 0.7055 | 0.8205 |
| `2.0:0.5` | 0.9190 | 0.9630 | 0.9395 | 0.8669 | 0.9607 | 0.7063 | 0.8089 |
| **`adaptive_dynamic`** | **0.9309** | **0.9706** | **0.9439** | **0.8669 (+0.0582)** | **0.9843** | **0.7537** | **0.8314** |

Paired bootstrap comparisons (`n = 87`, Holm-Bonferroni adjusted):
- `hybrid_rrf` vs `sparse_bm25`: `ΔnDCG@10 = +0.0514`, 95% CI `[0.0242, 0.0822]`, **`p_raw = 0.0029`, `p_holm = 0.0176`** (statistically significant).
- `hybrid_rrf_reranked` vs `sparse_bm25`: `ΔMRR@10 = +0.0593`, 95% CI `[0.0194, 0.1054]`, `p_raw = 0.0117`; `ΔnDCG@10 = +0.0545`, 95% CI `[0.0207, 0.0915]`.
- `hybrid_rrf_reranked` vs `hybrid_rrf`: `ΔnDCG@10 = +0.0032` (`9` wins / `12` losses / `66` ties, `p_holm = 1.0`).
- `hybrid_rrf_reranked` vs `dense_only`: `ΔnDCG@10 = -0.0050` (`18` wins / `14` losses / `55` ties, `p_holm = 1.0`).

---

## 7. Grounding Quality & New-Document Checks

- **Citations:** `1,034 / 1,034` (`100.0%` DB-verified valid).
- **Judge (`89/89` scored):** `avg_faithfulness = 0.9910`, `avg_relevance = 0.9966`, `avg_completeness = 0.9764`. Zero answers scored `< 0.8`. The four `0.8` scores (`mac-ecb-macropru`, `sem-boe-lev`, `sem-boe-wage`, `sem-ecb-prudential`) are minor contextual/paraphrase wording notes with core facts fully supported.
- **New corpus docs (`#201–#208`):** `reg-sebi-lodr26 = 1.0`, `reg-rbi-fdi = 1.0`, `reg-rbi-fxcs = 1.0`, `mac-fed-fomc26 = 1.0`, `mac-bis-agentic = 1.0`, `reg-sebi-icdr26 = 0.9828`.

---

## 8. Remaining Honest Limitations (Candidates for Phase 26)

1. **`v3-abs-01` (`TCS`):** `_PROPER_NOUN_TOKEN_RE` requires `4+` characters (`[A-Za-z][A-Za-z0-9&-]{3,}`), missing 3-letter all-caps tickers such as `TCS`, `SBI`, `ITC`, `IBM`, `AMD`. Allowing 3-letter all-caps tokens outside known stop-acronyms would catch these cleanly.
2. **`v5-abs-01` (`Microsoft gross margin`):** Metadata-only Form `10-Q` chunks did not contain the phrase `"gross margin"`, so `meta_only_hits` stayed empty when snippet doc `#45` appeared at rank 9 (`evidence_limit=10`). The LLM still refused cleanly (`llm_abstained`, `faithfulness = 1.0`).
3. **`cmp-bigtech-10q`:** `hybrid_rrf` scored `1.0000`, while `hybrid_rrf_reranked` scored `0.7502` (`R@10 = 0.60`), likely because 3-company decomposition vs `AMAZON COM INC` alias matching diluted Amazon's `10-Q` (`#139`) rank.
4. **Single-family LLM judge:** All `89` faithfulness scores came from Gemini free tier (`single-family`); spot-audit 20 samples manually before citing absolute numbers externally.
5. **Metadata-only SEC filings:** Full SEC filing text (financial statements, footnotes, tables) is not ingested under the current ₹0 Render/Neon storage footprint; numerical filing questions are properly abstained rather than fabricated.

---

## 9. Verification Checklist

- `ruff check` (modified files + `test_phase25_retrieval_and_abstention.py`): **0 errors**
- `mypy` (`pyproject.toml`, 4 modified backend modules): **0 errors**
- `pytest` (full backend suite): **202/202 passed**
- Frontend `typecheck`, `eslint`, `vitest` (`9/9`), `vite build`: **all passed**
- GitHub Actions Stage A (`52946267253`) & Stage B (`52949093658`): **both `success`**
- Render deploy `dep-dcr2m67f3r2c73852el0` (`26db7f6`): **`live`, `HTTP 200`**
- Vercel `/rag-benchmark`: **`HTTP 200`**
- Neon Run `8` corpus drift: **`false`** (`31e58f2d399449e3`, `200` docs)
- Total cost: **₹0.00**
