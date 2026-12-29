# FinNews — Phase 14 Automated Financial Data Ingestion & Continuous Intelligence Pipeline Report

**Date:** 2026-12-29  
**Project:** FinNews (`E:\project\FinNews`)  
**Repository:** `https://github.com/Yanshuptl18/FinNews` (`main`, commit `d937aa8bd5f5a17afcb94a993c558e311fb3a918`)  
**Render Deploy:** `dep-dcpqpl95efls738mng50` (`live`, `https://finnews-h33t.onrender.com`)  
**GitHub Actions Dry-Run:** `52524518772` (`completed / success`, `workflow_dispatch`, `dry_run=true`)  
**GitHub Actions CI:** `52524487431` (`completed / success`)  
**Neon Database:** `finnews` (`cool-pine-42287016`), branch `production`, database `neondb` (**zero schema changes**)

---

## 1. Existing Architecture Audit

Reused cleanly without duplicating workflows, services, or introducing Redis/Celery:
- Existing standalone CLIs (`app.jobs.ingest`, `app.jobs.process_intelligence`, `app.jobs.build_knowledge_base`).
- Existing incremental deduplication in `IngestionService` (`(source_id, canonical_url)` + `content_hash`, World Bank `(series_code, country_code)` + `(series_id, observation_date)`).
- Existing `DocumentProcessingState` skip/retry tracking in `IntelligencePipeline`.
- Existing `embedding_cache` + chunk idempotency in `KnowledgeBasePipeline`.
- Existing concurrency guards (`global_ingestion_lock`, `global_processing_lock`, `global_knowledge_lock`).

**Gaps closed in Phase 14:**
1. `.github/workflows/ingest.yml` previously ran only `app.jobs.ingest` (no intelligence processing, chunking, BM25, embeddings, or readiness verification).
2. No unified CLI orchestrator chained Stages 1 → 4 incrementally.
3. No operational monitoring endpoint reported per-provider last failure/duration/duplicate counts and pipeline backlogs.

## 2. GitHub Actions Secrets Status

Checked via `gh secret list -R Yanshuptl18/FinNews` (**`0` secrets configured**):

| Secret Name | Purpose | Status |
| --- | --- | --- |
| `DATABASE_URL` | Neon pooled PostgreSQL connection string | **Missing** (required for non-dry-run & cron) |
| `SEC_EDGAR_USER_AGENT` | Compliant SEC EDGAR header (`AppName contact@email`) | **Missing** (required for SEC EDGAR) |
| `GEMINI_API_KEY` | Cloud Gemini embedding generation (`gemini-embedding-001`) | **Missing** (optional; embeddings skip safely if unset) |
| `FRED_API_KEY` | Optional free FRED macroeconomic API key | **Missing** (optional; FRED reports unconfigured) |

**Per Phase 14 policy, recurring `schedule:` cron remains commented out / disabled** until you add `DATABASE_URL`, `SEC_EDGAR_USER_AGENT` (and optionally `GEMINI_API_KEY` / `FRED_API_KEY`) in GitHub **Settings → Secrets and variables → Actions** and verify one persisted `workflow_dispatch` run.

## 3. Changes Implemented (Commit `d937aa8`)

- **Unified incremental pipeline runner:** [run_pipeline.py](file:///e:/project/FinNews/backend/app/jobs/run_pipeline.py)
  - Stage 1: Fault-isolated bounded ingestion (`--source all` or comma-separated subset like `rss,sec_edgar,gdelt`; GDELT failure never stops other providers).
  - Stage 2: Optional targeted `--seed-sec-ciks` + incremental `IntelligencePipeline.process_batch` (`force=False`, skips unchanged documents).
  - Stage 3: Incremental `KnowledgeBasePipeline.run` (`force=False`, uses `embedding_cache`; `--embed` skips safely when `GEMINI_API_KEY` is unconfigured; zero local LLMs, zero paid fallback).
  - Stage 4: Read-only retrieval readiness check (DB counts + 1 BM25 probe, `0` Gemini generation tokens).
- **Operational monitoring endpoint:** `GET /api/v1/sources/pipeline-status` in [sources.py](file:///e:/project/FinNews/backend/app/api/routes/sources.py)
  - Reports per-provider status, last attempt/success/failure timestamps, last error, last duration, cumulative inserts/duplicates/failures, processing & embedding backlogs, full DB record counts, `cron_enabled: false`, and quota safety flags. Zero schema changes and zero paid monitoring services.
- **Schedule metadata:** Updated `INGESTION_SCHEDULE_INFO` in [scheduler.py](file:///e:/project/FinNews/backend/app/ingestion/scheduler.py) with exact UTC schedule and private-repo free-minutes disclosure (`2,000` min/mo on GitHub Free).
- **Upgraded single workflow:** [.github/workflows/ingest.yml](file:///e:/project/FinNews/.github/workflows/ingest.yml)
  - `schedule:` remains **commented out** (`0 6 * * *` daily for `rss,sec_edgar,gdelt`; `30 6 * * 1` weekly Monday for `world_bank`).
  - `workflow_dispatch` inputs: `source`, `max_records` (default `10`), `dry_run` (default `true`), `run_processing`, `run_indexing`, `embed` (default `false`), `seed_sec_ciks` (default `false`).
  - `concurrency: { group: finnews-ingestion, cancel-in-progress: false }`, `timeout-minutes: 15`, `permissions: contents: read`.
  - Secret presence checks never echo credential values.
- **Deterministic tests:** [test_phase14_automation_pipeline.py](file:///e:/project/FinNews/tests/unit/test_phase14_automation_pipeline.py) (`5` tests covering source parsing, incremental idempotency, GDELT isolation, overlap lock rejection, monitoring endpoint, and workflow YAML safety invariants).

## 4. Recommended Conservative Provider Schedule (UTC, Currently Disabled)

| Provider | Execution Host | Recommended Cadence (UTC) | Notes |
| --- | --- | --- | --- |
| `rss` | GitHub Actions | Daily `06:00 UTC` (`0 6 * * *`) | Deduplicated by `(source_id, canonical_url)` & `content_hash` |
| `sec_edgar` | GitHub Actions | Daily `06:00 UTC` (`0 6 * * *`) | Compliant rate limit (≤5 req/s), requires `SEC_EDGAR_USER_AGENT` |
| `gdelt` | GitHub Actions | Daily `06:00 UTC` (`0 6 * * *`) | Preferred over Render shared IP; fault-isolated with `120s` `429` cooldown |
| `world_bank` | GitHub Actions | Weekly Monday `06:30 UTC` (`30 6 * * 1`) | Native `mrv` per country; annual macro series don't require daily polling |
| `fred` | GitHub Actions | Only if `FRED_API_KEY` set | Gracefully reports unconfigured when absent |

*GitHub Actions cron runs are best-effort (not guaranteed to start on the exact minute).*

## 5. Quota, Cost & Failure Recovery

- **Zero paid dependencies:** Render Free, Neon Free, Vercel Hobby, GitHub Free (`2,000` min/mo for private repo `Yanshuptl18/FinNews`), Gemini free tier (`paid_fallback_enabled: false`, `local_llm_enabled: false`, `10` RPM / `200` RPD cap).
- **Embedding & generation safety:** Unchanged chunks stay cached/skipped; missing `GEMINI_API_KEY` skips embeddings safely leaving chunks `pending` (retryable); Phase 13 relevance gate prevents LLM calls on unanswerable queries.
- **Recovery:** Per-provider isolation, per-document fault isolation, `concurrency` lock preventing overlapping workflow dispatches, process locks preventing overlapping API runs, bounded retries with jitter, incomplete runs marked `partially_completed` / `failed` rather than `completed`.

## 6. Test Results

- **Backend:** Ruff **passed (`0`)** · MyPy **0 issues across `147` files** · Pytest **`134/134` passed** (`133` full suite + `5/5` Phase 14 after final assertion update).
- **Frontend:** `tsc -b --noEmit` **`0`** · `eslint .` **`0` warnings** · Vitest **`9/9` passed** · Vite build **`0`** (`5.43s`).

## 7. Live Production Verification

- **Render deploy `dep-dcpqpl95efls738mng50` (`d937aa8`):** **`live`**.
- **Live `GET https://finnews-h33t.onrender.com/api/v1/sources/pipeline-status`:** **`200 OK`**:
  - `cron_enabled: false`, `paid_fallback_enabled: false`, `local_llm_enabled: false`
  - Backlog: `documents_awaiting_processing: 0`, `processing_failures: 0`, `chunks_awaiting_embedding: 0`, `embedding_failures: 0`
  - Counts: `documents: 8`, `document_chunks: 8`, `chunks_embedded: 8`, `embedding_cache: 8`, `bm25_terms: 85`, `bm25_postings: 101`, `companies: 3`, `events: 6`, `sentiment_results: 12`, `economic_series: 18`, `economic_observations: 165`, `research_reports: 0`, `ingestion_runs: 4`.
  - Per-provider durations: `rss` `4.23s` (`completed`), `sec_edgar` `2.71s` (`completed`), `world_bank` `24.44s` (`completed`, `165` inserted, `6` duplicates skipped), `gdelt` (`null`), `fred` (`unconfigured`).
- **Live GitHub Actions manual `workflow_dispatch` (`52524518772`, `dry_run=true`, `source=rss,sec_edgar`, `max_records=5`):**
  - Job concluded **`success`** (`0` DB writes): `rss` **`completed`** (`8` discovered, `5` dry-run inserts, `0` failed, `0` warnings); `sec_edgar` cleanly isolated **`failed`** (`"SEC_EDGAR_USER_AGENT must include an application name and contact email."` — expected until secret is added); `errors: []`.

## 8. Final Persisted Production Verification (Run `52526581007`)

**Execution date:** `2026-12-29T13:04:04Z` → `2026-12-29T13:05:11Z` (**`67s`** total job, **`44.37s`** pipeline)  
**Conclusion:** **`completed / success`** *(zero errors, zero secrets exposed, `cron` still disabled)*

### A. GitHub Secrets Verified (Names Only — Zero Values Read/Printed)
- `DATABASE_URL` (`2026-12-29T13:01:22Z`) — **verified working** (connected to Neon `neondb`).
- `SEC_EDGAR_USER_AGENT` (`2026-12-29T13:01:55Z`) — **verified working** (accepted by `data.sec.gov`; raw format not inspected).
- `GEMINI_API_KEY` (`2026-12-29T13:02:30Z`) — **verified working** (`gemini-embedding-001` generated `3` `768d` embeddings).
- `FRED_API_KEY` — not set *(optional)*.

### B. Workflow Inputs
- `source=rss,sec_edgar`, `max_records=5`, `dry_run=false`, `run_processing=true`, `run_indexing=true`, `embed=true`, `seed_sec_ciks=false`.

### C. Provider & Pipeline Results
| Stage / Provider | Run ID | Status | Details |
| --- | --- | --- | --- |
| `rss` | `5` | `completed` | `8` discovered · **`2` inserted** · **`3` duplicates skipped** · `0` failed (`9.34s`) |
| `sec_edgar` | `6` | `completed` | `6` discovered · **`1` inserted** · **`4` updated** (upgraded bare descriptions to clean Phase 13 snippets) · `0` failed (`3.12s`) |
| Intelligence processing | — | `completed` | Newly ingested docs processed incrementally (Alphabet `8-K` → `current_report`, clean description without double period) |
| Gemini embeddings | — | `completed` | **`3` generated** (`0` historical re-embedded, `0` failed, `11/11` `vector(768)`) |
| BM25 indexing & probe | — | `completed` | `61` terms indexed in run · `bm25_probe_ok: true` |

### D. Neon Before → After Counts (`neondb`, total size **`10 MB`** / `10,747,904` bytes)

| Table | Before | After | Delta |
| --- | ---: | ---: | ---: |
| `documents` | `8` | `11` | `+3` |
| `ingestion_runs` | `4` | `6` | `+2` |
| `document_processing_states` | `8` | `11` | `+3` |
| `document_chunks` | `8` | `11` | `+3` (`11/11` `vector(768)`) |
| `embedding_cache` | `8` | `11` | `+3` |
| `bm25_terms` | `85` | `123` | `+38` |
| `bm25_postings` | `101` | `152` | `+51` |
| `companies` | `3` | `3` | `0` (`GOOGL`, `AAPL`, `MSFT` preserved) |
| `events` | `6` | `7` | `+1` (`event 7`: Alphabet `current_report`) |
| `sentiment_results` | `12` | `16` | `+4` |
| `economic_series` | `18` | `18` | `0` (`165` observations preserved) |

### E. Newly Ingested Documents (Verified Provenance & Timestamps)
- `doc 9` (`rss`, FRB): *Federal Reserve Board invites comment on proposal to update more than 20 fixed-dollar thresholds across its banking regulations to reflect changes in the economy* (`snippet_only`, `published: 2026-12-17T20:30:00Z`)
- `doc 10` (`rss`, SEC): *SEC Rescinds Regulation NMS Rules 611 and 610(e)* (`snippet_only`, `published: 2026-12-18T21:12:39Z`)
- `doc 11` (`sec_edgar`): *Alphabet Inc. — Form 8-K (2026-11-24)* (`metadata_only`, `published: 2026-11-24T00:00:00Z`)

### F. Production API Verification (`7/7` HTTP `200 OK`)
- `/api/v1/health/live` → `200` (`status: ok`)
- `/api/v1/health/ready` → `200` (`status: ok`)
- `/api/v1/sources/pipeline-status` → `200` (`docs=11`, `chunks=11`, `embedded=11`, `bm25_terms=123`, `cron_enabled=False`)
- `/api/v1/news?page=1&page_size=20` → `200` (`total=11`)
- `/api/v1/companies?page=1&page_size=10` → `200` (`total=3`)
- `/api/v1/research/events?page=1&page_size=10` → `200` (`total=7`)
- `/api/v1/economics/series?page=1&page_size=25` → `200` (`total=18`)

### G. Live Frontend Verification (Real Chrome, `https://finnews-blond.vercel.app`)
- `/` (`DOCUMENTS: 11`, `EVENTS: 7`, `COMPANIES: 3`, `MACRO SERIES: 18`, sentiment `Neutral: 10, Negative: 1`)
- `/news` (`11 of 11`, incl. `/news/9`, `/news/10`, `/news/11`)
- `/companies` (`3`: `GOOGL`, `AAPL`, `MSFT`)
- `/events` (`7`, incl. `/events/7` Alphabet `Current Report`)
- `/macro` (`18` series across `DEU, GBR, IND, JPN, USA, WLD`)
- Console errors: **`0`** · Console warnings: **`0`** · DevTools issues: **`0`** · Failed network requests: **`0`**.

### H. Quota, Storage & Cost
- **Gemini embedding requests:** **`3`** new embeddings (`0` generation calls consumed).
- **Neon storage:** **`10 MB`** (~`1%` of `1 GB` free tier).
- **GitHub Actions duration:** **`67s`** (~`1.1` min of `2,000` free monthly minutes on private repo).
- **Paid fallback / local LLM / billing:** **None (`₹0`)**.

### I. Remaining Limitations
1. **Cron intentionally still disabled** — awaiting your explicit approval to uncomment `schedule:` in `.github/workflows/ingest.yml`.
2. Legacy pre-Phase-13 unlinked `/events/2` (`0 linked doc(s)`) remains untouched per non-destructive DB policy.
3. Optional `FRED_API_KEY` not configured; GDELT not yet run through GitHub Actions in persisted mode.
4. Non-blocking GitHub Actions Node 20 deprecation warning on `actions/checkout@v4` / `actions/setup-python@v5`.

## 9. Final Verdict

**Phase 14 Final Verdict: COMPLETE** *(pending your explicit approval before uncommenting `schedule:` cron in `.github/workflows/ingest.yml`)*

