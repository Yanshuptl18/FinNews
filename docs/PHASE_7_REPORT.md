# FinNews — Phase 7 Final Report

**Phase:** Phase 7 — Advanced Financial Research Engine  
**Version:** `0.7.0` (`phase-7-research-engine`)  
**Date:** 2026-12-20  
**Branch:** `main`  
**Baseline Commit (Phase 6):** `f768c1f` (`Added Gemini integration and grounded research answers`)  
**Phase 7 Commit Message:** `Added advanced financial research engine`

---

## 1. Executive Summary

Phase 7 transforms FinNews from an evidence-retrieval and single-query assistant backend into a modular, evidence-grounded **Advanced Financial Research Engine** with zero new paid dependencies, zero local LLM inference, and zero authentication walls.

Seven cohesive backend modules were added under `backend/app/research/`, exposed via **13 public `/api/v1/research/*` FastAPI endpoints**, backed by one minimal reversible Alembic migration (`0004_create_research_reports`), and verified offline with mocked LLM providers, isolated SQLite databases, PostgreSQL static DDL generation, static analysis, and frontend regression checks.

---

## 2. Repository Baseline

- Branch `main`, clean working tree at commit `f768c1f`.
- Phases 1–6 present: FastAPI core, 5 ingestion connectors, Phase 3 intelligence (companies, entities, 21-category events, clustering, lexicon sentiment, extractive summaries), Phase 4 knowledge base (`pgvector` `VECTOR(768)` + HNSW + SQL Okapi BM25 + RRF), Phase 5 advanced RAG (query understanding, reranking, corroboration, contradictions, citations, sufficiency), and Phase 6 cloud Gemini provider (`gemini-3.5-flash-lite`, `QuotaManager`, `LLMResponseCache`, `AssistantService`).
- Baseline checks: `78` passing Pytest tests, Alembic head `0003_create_knowledge_base_schema` (`17` tables), `125` MyPy-checked source files, frontend TypeScript/ESLint/Vitest/Vite green.

---

## 3. Existing Components Reused

| Existing Component | Reused By |
| --- | --- |
| `Company`, `CompanyIdentifier`, `CompanyEntityIndex` (Phase 3) | `research/common.py`, Company Intelligence, Competitor Comparison, Orchestrator |
| `Document`, `DocumentEntity`, `DocumentProcessingState` (Phases 2–3) | Company Intelligence, Risk/Opportunity, Reports |
| `Event`, `EventDocument`, `SentimentResult`, `SENTIMENT_DISCLAIMER` (Phase 3) | Company Intelligence, Event Analysis, Risk/Opportunity |
| `EconomicSeries`, `EconomicObservation`, `DataSource` (Phase 2) | Macroeconomic Intelligence, Reports |
| `DocumentChunk`, `validate_citations` (Phases 4–5) | `build_doc_evidence_references`, Reports |
| `detect_contradictions`, `ClaimDocument` (Phase 5) | Company Intelligence, Event Analysis, Risk/Opportunity |
| `AssistantService`, `build_llm_provider`, `get_quota_manager`, `get_response_cache` (Phase 6) | Competitor Comparison, Event Analysis, Macro Analysis, Reports, Orchestrator |
| `SlidingWindowLimiter`, `extract_client_ip` (Phase 1) | `api/routes/research.py` (`RESEARCH_RATE_LIMIT_PER_MINUTE`) |

No duplicate Gemini provider, retrieval engine, or company resolver was created.

---

## 4. Architecture Implemented

```text
backend/app/
  models/research.py                   # ResearchReport ORM model
  alembic/versions/0004_create_research_reports.py
  schemas/research.py                  # Pydantic v2 request/response contracts
  api/routes/research.py               # 13 public endpoints + rate limiting
  research/
    common.py                          # Periods, resolver, metrics, citations, sentiment
    company_intelligence/service.py    # Module A
    competitor_intelligence/service.py # Module B
    event_analysis/service.py          # Module C
    risk_opportunity/service.py        # Module D
    macro_intelligence/service.py      # Module E
    reports/service.py                 # Module F
    orchestrator/service.py            # Module G
```

**Bug fix discovered during Phase 7 testing:**  
In `backend/app/rag/evidence/contradictions.py`, the numeric-claim period window (`m_hit.start() - 25`) could clip `"Q3 "` off `"Q3 2026"`, turning `Q32026` into bare year `2026` and mislabeling same-period conflicts as `different_reporting_period`. Widened lookback to `40` characters and preserved more-specific `default_period` values when the local window captures only the matching 4-digit year.

---

## 5. Company Intelligence Implementation — **Implemented and tested**

- Module: `backend/app/research/company_intelligence/service.py`
- Endpoint: `GET /api/v1/research/companies/{company_id}/profile`
- Supports `last_24_hours`, `last_7_days`, `last_30_days`, `last_90_days`, and `custom` (`since`/`until`) windows.
- Ambiguity-aware company resolution (`resolve_company_query`) supports ID, CIK, ticker (+ exchange hint), canonical/alias/legal names, and returns candidate matches rather than silently merging collisions.
- Extracts `revenue`, `net_income`, `operating_income`, `eps`, `cash_flow`, `debt`, `guidance`, `gross_margin`, and `operating_margin` strictly from permitted document text while preserving currency, unit, reporting period, `value_basis` (`actual`, `estimated`, `guidance`), and source provenance.
- Integrates sentiment snapshot, clustered events, contradictions, risk/opportunity findings, coverage metadata, and explicit market-price disclaimer.

---

## 6. Competitor Intelligence Implementation — **Implemented and tested**

- Module: `backend/app/research/competitor_intelligence/service.py`
- Endpoint: `POST /api/v1/research/companies/compare`
- Supports user-specified comparisons bounded by `RESEARCH_MAX_COMPARE_COMPANIES` (default `4`, configurable up to `5`) and optional same-sector candidate discovery (explicitly labeled as shared sector tag only, never asserted as direct rivalry).
- Covers all 13 requested dimensions.
- Strict compatibility checks keep incompatible currencies, units, reporting periods, or value bases separated with explicit explanations. No unsupported winner rankings are emitted.

---

## 7. Event Impact Analysis Implementation — **Implemented and tested**

- Module: `backend/app/research/event_analysis/service.py`
- Endpoints: `GET /api/v1/research/events`, `GET /api/v1/research/events/{event_id}`, `POST /api/v1/research/events/{event_id}/analyze`
- Reuses Phase 3 events, taxonomy, clustering, and sentiment plus Phase 5 contradiction checks.
- Classifies impact strictly qualitatively (`potentially_positive`, `potentially_negative`, `mixed`, `unclear`, `insufficient_evidence`) with zero arbitrary numeric impact scores.
- Answers all 8 analytical questions and explicitly emits:  
  `Market-price impact was not evaluated because verified market-price data was unavailable.`

---

## 8. Risk and Opportunity Engine — **Implemented and tested**

- Module: `backend/app/research/risk_opportunity/service.py`
- Endpoints: `POST /api/v1/research/companies/{company_id}/risks`, `POST /api/v1/research/companies/{company_id}/opportunities`, `GET /api/v1/research/companies/{company_id}/findings`
- 12 evidence-backed risk categories and 10 opportunity categories.
- Deduplicates findings at the canonical event-cluster level; excludes `syndicated_duplicate` links from `independent_source_count`.
- Produces deterministic `finding_id`, confidence classification (`strong_evidence`, `moderate_evidence`, `limited_evidence`, `unverified`), contradictions, limitations, and suggested monitoring indicators.

---

## 9. Macroeconomic Intelligence — **Implemented and tested**

- Module: `backend/app/research/macro_intelligence/service.py`
- Endpoint: `POST /api/v1/research/macro/analyze`
- Uses persisted World Bank & FRED `EconomicSeries` / `EconomicObservation` rows exclusively.
- Preserves `null` observations (zero interpolation/zero-filling), verifies unit consistency before computing period-over-period changes, calculates trend direction, freshness in days, cross-series directional tensions (e.g., rising inflation vs falling rates), and clearly reports missing series IDs.

---

## 10. Automated Report Generation — **Implemented and tested**

- Module: `backend/app/research/reports/service.py`
- Endpoints: `POST /api/v1/research/reports/generate`, `GET /api/v1/research/reports`, `GET /api/v1/research/reports/{report_id}`
- Generates structured JSON reports for all 7 required report types:
  1. `company_intelligence`
  2. `company_financial_news`
  3. `competitor_comparison`
  4. `financial_event_analysis`
  5. `risk_and_opportunity`
  6. `macroeconomic_intelligence`
  7. `sector_intelligence`
- Every report contains `cover` (FinNews branding), `executive_summary`, `key_findings`, `detailed_analysis`, `historical_context`, `contradictions_and_uncertainty`, `data_coverage`, `limitations`, optional `llm_synthesis`, `conclusion`, validated DB `references`, and `disclaimer`.
- **Persistence decision:** Added compact `research_reports` table because `GET /reports` and `GET /reports/{report_id}` genuinely require lookup of previously generated reports. Article bodies, raw prompts, and personal data are never duplicated. `RESEARCH_MAX_REPORT_BYTES` (`256,000`) and `RESEARCH_MAX_REPORTS_STORED` (`500`) protect Neon Free's 1 GB cap.

---

## 11. Unified Research Orchestrator — **Implemented and tested**

- Module: `backend/app/research/orchestrator/service.py`
- Endpoint: `POST /api/v1/research/execute`
- Routes all 8 intents (`company_intelligence`, `competitor_comparison`, `event_analysis`, `risk_analysis`, `opportunity_analysis`, `macro_research`, `sector_research`, `research_report`) through input validation → entity/event resolution → transparent `ResearchPlan` → domain module execution → optional Phase 6 `AssistantService` grounded synthesis (reusing global `QuotaManager` and `LLMResponseCache`) → typed `ResearchExecuteResponse`.
- Skips LLM calls automatically on ambiguous companies, missing records, or zero evidence. Degrades cleanly to evidence-only mode on quota exhaustion or `paid_billing_required`.

---

## 12. New API Endpoints

Total OpenAPI paths: **51** (**13** new Phase 7 routes under `/api/v1/research`):

1. `GET /api/v1/research/companies/{company_id}/profile`
2. `POST /api/v1/research/companies/compare`
3. `GET /api/v1/research/events`
4. `GET /api/v1/research/events/{event_id}`
5. `POST /api/v1/research/events/{event_id}/analyze`
6. `POST /api/v1/research/companies/{company_id}/risks`
7. `POST /api/v1/research/companies/{company_id}/opportunities`
8. `GET /api/v1/research/companies/{company_id}/findings`
9. `POST /api/v1/research/macro/analyze`
10. `POST /api/v1/research/reports/generate`
11. `GET /api/v1/research/reports`
12. `GET /api/v1/research/reports/{report_id}`
13. `POST /api/v1/research/execute`

---

## 13. Database Changes and Migration Details

- Migration: `backend/alembic/versions/0004_create_research_reports.py`
- Revises: `0003_create_knowledge_base_schema`
- Adds 1 table: `research_reports` (4 check constraints, 1 unique `report_uid`, 4 lookup indexes).
- Total tables at head: `18` (including `alembic_version`).
- Verified SQLite `upgrade head` and `downgrade 0003_create_knowledge_base_schema` in `test_alembic_0004_upgrade_and_downgrade_sqlite`.
- Verified PostgreSQL offline static DDL (`alembic upgrade head --sql`, `18,092` bytes).
- **Not verified:** Live PostgreSQL execution (no live database configured in this environment).

---

## 14. Testing Commands and Actual Outputs

| Command | Result |
| --- | --- |
| `backend\.venv\Scripts\ruff.exe check backend tests` | `All checks passed!` |
| `backend\.venv\Scripts\mypy.exe backend/app` | `Success: no issues found in 144 source files` |
| `backend\.venv\Scripts\pytest.exe` (Phase 7 + Phases 1–6) | `90 passed` (78 existing + 6 unit + 6 integration; re-verified after final test edit) |
| `alembic heads` | `0004_create_research_reports (head)` |
| `alembic upgrade head --sql` | `18092 bytes`, `18 CREATE TABLE` statements |
| OpenAPI registration check | `TOTAL_PATHS: 51`, `RESEARCH_PATHS: 13` |
| Frontend `npm run typecheck` | Exit `0` |
| Frontend `npm run lint` | Exit `0` |
| Frontend `npm test` (Vitest 3.2.7) | `1 passed (1)`, `2 passed (2)` |
| Frontend `npm run build` | Exit `0` (`dist/index.html` 0.57 kB, CSS 16.77 kB, JS 303.50 kB) |

---

## 15. Regression Test Results

All **78** existing Phase 1–6 tests remain intact and passing alongside **12** new Phase 7 tests (**90** total). Only `tests/integration/test_health_api.py` was updated to expect `phase == "phase-7-research-engine"`. Frontend remains untouched (Phase 8 scope) and passes typecheck, lint, test, and build.

---

## 16. Mocked Versus Live Verification

| Area | Verification Type | Status |
| --- | --- | --- |
| Research modules, APIs, report generation, orchestrator | Automated unit + SQLite integration + mocked LLM | **Passed** |
| Alembic `0004` upgrade/downgrade | Isolated SQLite database round-trip | **Passed** |
| PostgreSQL DDL generation (`0001`–`0004`) | Offline `alembic upgrade head --sql` | **Passed** |
| Live PostgreSQL / Neon Free Tier migrations & queries | Live DB | **Not verified** (no `.env` / DB provisioned) |
| Live Google Gemini free-tier synthesis (`gemini-3.5-flash-lite`) | Live cloud API | **Not verified** (no `GEMINI_API_KEY` provisioned) |

---

## 17. Git Commit Hash

Baseline commit: `f768c1f` (`Added Gemini integration and grounded research answers`).  
Phase 7 is committed with plain English message: **`Added advanced financial research engine`** (exact hash reported in the final response right after committing).

---

## 18. Known Limitations

1. Live PostgreSQL (Neon Free) and live Gemini API calls remain untested until `.env` credentials are supplied.
2. Metric extraction uses deterministic regex patterns over permitted document text (`metadata_only` / `snippet_only` / `permitted_full_text`); it does not parse full XBRL financial statements yet.
3. No verified market-price feed is integrated; every profile, comparison, and event analysis explicitly states that market-price impact was not evaluated.
4. Sector grouping relies strictly on stored `companies.sector` labels and does not prove direct product rivalry.
5. In-memory rate limits, LLM quota counters, and LRU cache reset on process restart/spin-down on single-instance free tiers (Render Free).
6. PDF export is intentionally deferred; structured JSON reports are complete and browser-renderable for Phase 8.

---

## 19. Security and Cost Safeguards

- **₹0 budget:** Zero paid APIs, paid LLMs, paid datasets, or billing upgrades added.
- **Zero paid fallback:** `QuotaManager` permanently disables generation on `paid_billing_required` (`paid_fallback_enabled: False`, `estimated_cost_inr: 0`).
- **Cloud-only LLM:** Zero Ollama, zero local generative models, zero hybrid local/cloud LLM.
- **Public no-login design:** Zero auth/JWT/user tables/personal data collection; IP sliding-window rate limits enforced (`RESEARCH_RATE_LIMIT_PER_MINUTE=15`).
- **Prompt injection & citation integrity:** All LLM synthesis routes through Phase 6 `<untrusted_evidence>` delimiter escaping and server-side DB citation verification.
- **Secrets:** No `.env` files or API keys tracked.

---

## 20. Phase 8 Readiness

FinNews backend APIs (`51` OpenAPI paths) are ready for **Phase 8 — Frontend Product Development** to consume directly without mock data:
- Company Intelligence Profiles, 13-dimension Comparisons, Qualitative Event Analysis, Risk & Opportunity Findings, Macroeconomic Series Trends, Automated Structured JSON Reports (view/list/generate), and Unified Research Execution.
- Recommended Phase 8 priorities: wire real TanStack Query hooks against `/api/v1/*`, render honest empty/degraded/quota-exhausted states, add `localStorage` watchlists/saved report bookmarks, and display verified source links + disclaimers inline.
