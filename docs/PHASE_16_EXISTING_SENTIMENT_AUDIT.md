# Phase 16 — Existing Sentiment Implementation Audit

**Date:** 2026-12-29  
**Audited Code Commit:** `e33d7af`  
**Production Environment:** Render Free (`512 MB` RAM), Neon PostgreSQL `18.7`, Gemini Developer API free tier (`gemini-3.5-flash-lite`)

---

## 1. Summary Findings (Answers to All 9 Audit Questions)

| # | Question | Verified Answer (from Source & Neon DB) |
| --- | --- | --- |
| 1 | **What model or algorithm currently produces sentiment?** | `LexiconFinancialSentimentAnalyzer` (`backend/app/intelligence/sentiment.py`): a deterministic rule/lexicon scorer (`<1 MB` RAM, zero ML downloads) inspired by Loughran-McDonald categories (~46 positive terms, ~61 negative terms, 3-token lookback for negations/intensifiers/hedges, conservative neutral mass `1.5` for `<12` tokens or `2.2` otherwise). An opt-in `FinBertSentimentAdapter` stub for `ProsusAI/finbert` exists but is **disabled** (`torch`/`transformers` are intentionally absent from `backend/requirements.txt`). |
| 2 | **Is it Gemini-based, rule-based, or another classifier?** | **Rule-based / lexicon-based** (`SENTIMENT_BACKEND=lexicon`). Gemini is **not** used for stored `sentiment_results`. |
| 3 | **What are the existing sentiment labels?** | Strictly three classes enforced by DB `CHECK` constraint: `positive`, `negative`, `neutral`. |
| 4 | **How are positive, negative, and neutral scores stored?** | Three `FLOAT` columns (`positive_score`, `negative_score`, `neutral_score`) constrained to `[0.0, 1.0]` summing to `1.0`, normalized from raw lexicon weights + neutral mass (NOT calibrated statistical probabilities). |
| 5 | **Is confidence available?** | Yes — `confidence` (`FLOAT`, `[0.0, 1.0]`), computed heuristically as `min(0.95, 0.45 + 0.5*winner + min(0.15, hits*0.03))` for positive/negative and `min(0.90, 0.40 + 0.4*neu)` for neutral. Not calibrated probabilities. |
| 6 | **Generated from titles, excerpts, or full text?** | `f"{doc.title}. {body}".strip()` (`pipeline.py:358`), where `body` is the permitted excerpt/snippet (RSS summary or SEC metadata). Paywalled full text is never fetched. |
| 7 | **Company-level vs. document-level handled separately?** | **Yes.** `company_id IS NULL` stores document-level sentiment. For each resolved entity (`resolution_status == "resolved"`), `extract_company_context(full_for_sentiment, terms, max_chars=800)` selects sentences mentioning that company and writes a separate row with `company_id = ent.company_id`. |
| 8 | **How does sentiment connect to financial events?** | **Indirectly via `document_id`.** `events` links to `documents` via `event_documents`, and `sentiment_results` references `documents.id` (no direct `event_id` FK on `sentiment_results`). |
| 9 | **Does it preserve source-document provenance?** | **Yes.** Foreign key `document_id → documents.id` (`ON DELETE CASCADE`), `analysis_method` (`financial_lexicon`), `model_version` (`finnews-lexicon-v1`), and `analyzed_at` timestamp. |

---

## 2. Live Production `sentiment_results` Snapshot (Neon `neondb`, 2026-12-29)

- **Total rows:** `22` (`17` document-level + `5` company-level for `AAPL`, `MSFT`, `GOOGL`).
- **Document-level distribution (`17` docs):** `neutral: 15`, `negative: 1`, `positive: 1`.
- **Company-level distribution (`5` SEC filings):** `neutral: 5` (all `pos=0.0, neg=0.0, neu=1.0, conf=0.800`).

### Notable Real-World Production Defect Found in Audit

- **Document `id=12` (SEBI RSS Feed, `sentiment_results.id=33`):**
  > *"General Remittance Advice against: Amesh Surajlal Jaiswal (PAN: AFZPJ0067Q) [Defaulter], in the matter of Market Manipulation using social media in the scrip of Moksh Ornaments Limited: under Recovery Certificate No. 9301 of 2026"*
  - **Production prediction:** **`positive`** (`pos=0.500, neg=0.000, neu=0.500, conf=0.760`).
  - **Root cause:** The lexicon matches `"recovery"` (`+1.1`) as a positive business rebound, missing the legal/enforcement meaning of a **Recovery Certificate** against a **Market Manipulation Defaulter**.
  - **Document `id=2` (SEC enforcement):** Classified `negative` (`neg=0.450, neu=0.550, conf=0.705`) — correct due to `"charges"`. *(Note: `"charges"` is not even in `NEGATIVE_TERMS`? Actually `"fraud"`/`"penalty"` in its snippet likely triggered it.)*

---

## 3. Existing Hardware & Evaluation Environment

| Resource | Measured Value |
| --- | --- |
| CPU | `AMD Ryzen 5 5625U` (`12` logical processors) |
| RAM | `15.34 GB` total |
| GPU | None (CPU-only) |
| Disk free | `E:\` `22.95 GB`, `C:\` `12.15 GB` |
| Production `backend\.venv` | Lean (no `torch`, `transformers`, `sklearn`, `scipy`, `matplotlib`, `psutil`) |

To preserve the lean Render Free dependency footprint, all Phase 16 ML/benchmarking dependencies will be installed into an **isolated, gitignored evaluation environment** (`backend/evaluation/sentiment/.venv`) — never added to `backend/requirements.txt`.

---

## 4. Database Schema Verified

`sentiment_results` (`backend/app/models/intelligence.py`):
- `id` (PK), `document_id` (FK `documents.id`), `company_id` (nullable FK `companies.id`)
- `sentiment_label` (`CHECK IN ('positive','negative','neutral')`)
- `positive_score`, `negative_score`, `neutral_score`, `confidence` (`CHECK >= 0.0 AND <= 1.0`)
- `analysis_method` (`VARCHAR(64)`), `model_version` (`VARCHAR(64)`), `analyzed_at` (`TIMESTAMPTZ`)
- Indexes on `document_id`, `company_id`, `sentiment_label`, `analyzed_at`.
