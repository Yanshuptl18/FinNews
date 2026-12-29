# Phase 15 — Global News Expansion, Daily Automation, Public Manual Refresh & Storage Lifecycle Report

**Project:** FinNews — Real-Time Global Financial Intelligence & AI Research Platform  
**Repository:** `https://github.com/Yanshuptl18/FinNews` (`main`)  
**Implementation commit:** `db5ab6c` (`Added global news sources, daily automation, manual refresh, and cleanup`)  
**Production frontend:** `https://finnews-blond.vercel.app` (Vercel Hobby, deploy `dpl_9wHMgiACbwyFQxPYEgQoWAD7Tg19`, `READY`)  
**Production backend:** `https://finnews-h33t.onrender.com` (Render Free, deploy `dep-dcprc795efls738nk67g`, `live`)  
**Production database:** Neon Free (`cool-pine-42287016`, `production` branch, `neondb`, PostgreSQL 18.7, pgvector 0.8.7, Alembic `0005_phase15_lifecycle_tables`, 20 tables)  
**Operating cost:** **₹0** (zero paid APIs, zero billing upgrades, no Ollama/local LLM, no login/auth)

---

## 1. Source Expansion & Licensing Audit

All 23 financial sources are tracked centrally in `backend/app/ingestion/source_catalog.py` and exposed via `GET /api/v1/sources/catalog`. Only verified reachable feeds with `licensing_status == "verified_permitted"` are enabled for automated aggregation.

### Enabled Sources (`13` total: `4` India, `9` Global)

| Source | Region | Type | Status | Notes |
| --- | --- | --- | --- | --- |
| SEBI | IN | RSS | Active (`200 OK`) | Official Indian market regulator RSS; metadata & links only |
| RBI Press Releases | IN | RSS | Active (`200 OK`) | Official RBI RSS; supports `ETag`/`Last-Modified` |
| RBI Notifications | IN | RSS | Active (`200 OK`) | Official RBI notifications RSS |
| RBI Speeches | IN | RSS | Active (`200 OK`) | Official RBI speeches RSS |
| Federal Reserve | US | RSS | Active (`200 OK`) | U.S. Federal Reserve press releases RSS |
| SEC Press Releases | US | RSS | Active (`200 OK`) | U.S. SEC public domain press releases RSS |
| European Central Bank | EU | RSS | Active (`200 OK`) | Official ECB press RSS |
| Bank of England | GB | RSS | Active (`200 OK`) | Official BoE news RSS |
| BIS Press Releases | CH | RSS/RDF | Active (`200 OK`) | Official BIS press releases feed |
| BIS Central Bank Speeches | CH | RSS/RDF | Active (`200 OK`) | Official BIS central bank speeches feed |
| SEC EDGAR | US | API | Active | Public filings (`10-K`/`10-Q`/`8-K`, `<=10 req/s`) |
| World Bank Open Data | GLOBAL | API | Active | CC BY 4.0 macroeconomic series (weekly refresh) |
| GDELT DOC API v2 | GLOBAL | API | Active | Fault-isolated discovery via GitHub Actions |

### Audited & Disabled Sources (`10` total — honestly excluded)

| Source | Category | Reason Disabled |
| --- | --- | --- |
| FRED | `disabled` | Optional free `FRED_API_KEY` not configured yet |
| PIB Ministry of Finance | `disabled` | HTTP `403` to automated HTTP client during probe |
| NSE India Announcements | `disabled` | `ReadTimeout` during probe |
| Ministry of Finance (India) | `disabled` | No verified public RSS feed discovered (no HTML scraping) |
| Business Standard | `license_verification_required` | HTTP `403` + commercial redistribution license required |
| Mint (Livemint) | `license_verification_required` | RSS terms restrict to personal, non-commercial use |
| The Economic Times | `license_verification_required` | Public redistribution restricted |
| CNBC | `license_verification_required` | Feed returns `200`, but ToS limits RSS to personal use |
| Bloomberg | `license_verification_required` | No free public redistribution feed |
| Reuters | `license_verification_required` | Public RSS discontinued June 2020; B2B license required |

### RSS Conditional Fetch Hardening

`backend/app/ingestion/providers/rss.py` now supports:
- `ETag` / `If-None-Match` and `Last-Modified` / `If-Modified-Since` with `HTTP 304 Not Modified` skipping.
- Response body size cap (`5 MB`).
- Proper Indian official document-type classification (`rbi.org.in` → `central_bank_release`, `sebi.gov.in` → `regulatory_filing`).

---

## 2. Automated Daily & Weekly Scheduling

`.github/workflows/ingest.yml` now enables:
- **Daily (`30 2 * * *`, `02:30 UTC` / `08:00 IST`):** bounded incremental `rss,sec_edgar,gdelt` ingestion (`max_records=10`), Phase 3 intelligence processing, Phase 4 chunking + BM25 indexing, Gemini `768d` embeddings, and daily retention cleanup (`--execute`).
- **Weekly (`0 3 * * 1`, Monday `03:00 UTC` / `08:30 IST`):** bounded `world_bank` macroeconomic refresh.
- **Manual `workflow_dispatch`:** preserves `dry_run`, `max_records`, `source`, `run_processing`, `run_indexing`, `embed`, `run_cleanup`, and `seed_sec_ciks`.
- **Safety:** `concurrency.group: finnews-ingestion` (`cancel-in-progress: false`), `timeout-minutes: 15`, `permissions.contents: read`, and `DATABASE_URL` empty check before cleanup.

### Estimated Monthly GitHub Actions Cost
- Daily run duration observed: ~`44 s` (~`1 min` billed/day) × `30` = ~`30 min/month`.
- Weekly macro run: ~`1 min` × `4` = ~`4 min/month`.
- Total: ~`35–60 min/month`, well within GitHub Free private repo quota (**`2,000 min/month`**, ~`2–3%` used).

---

## 3. Public Manual Refresh Button (Global 5/Hour Limit)

Implemented with **no login or authentication**, backed by PostgreSQL table `manual_refresh_requests`:
- **Atomic rolling quota:** `reserve_manual_refresh` uses PostgreSQL `pg_advisory_xact_lock` to serialize reservations across requests and enforce **5 triggers/hour globally across all visitors** plus per-IP rolling throttling using truncated SHA-256 hashes (raw IPs are never stored).
- **Concurrency & stale recovery:** only one active run (`accepted`/`queued`/`running`) is permitted at a time (`HTTP 409 Conflict`); stale locks recover automatically after `15` minutes (`stale_recovered`).
- **Strict request validation:** `POST /api/v1/sources/refresh` enforces `extra="forbid"` empty payload schema and returns `HTTP 429` with `Retry-After` when exhausted.
- **Execution backend honesty:** `GITHUB_DISPATCH_TOKEN` is currently **unset** on Render, so `execution_backend` reports `"backend_bounded_best_effort"` and executes `rss,sec_edgar` (`max_records=5`, `embed=True`) in a bounded Render daemon thread. Setting an optional fine-grained `actions:write` token switches automatically to durable GitHub Actions dispatch.
- **Frontend UI:** `ManualRefreshCard.tsx` on `DashboardPage.tsx` displays `Ready`/`Updating`/`Limit Reached`, remaining quota (`5/5`), daily `02:30 UTC` schedule note, DB storage badge, and `"Update Latest Financial Data"` button. Auto-refreshes dashboard queries on completion.

---

## 4. Data Retention Policy & Storage Monitoring

Implemented in `backend/app/jobs/cleanup_expired_data.py` with audit table `cleanup_runs`:
- **General RSS & GDELT news:** `90` days.
- **SEC EDGAR filings:** `730` days (`2` years).
- **Unreferenced financial events:** `180` days.
- **Non-running `ingestion_runs`:** `30` days.
- **Always preserved:** `companies`, `company_identifiers`, `economic_series`, `economic_observations`, `research_reports`, and any document or event referenced inside saved `ResearchReport` payloads.
- **Dependency-aware cleanup:** removes `sentiment_results`, `document_entities`, `event_documents`, `document_processing_states`, `bm25_postings` + orphan `bm25_terms` (reusing `remove_chunk_bm25_postings`), `document_chunks`, and `documents` in safe order. Defaults to `--dry-run`.
- **Storage monitoring:** `GET /api/v1/sources/storage-status` queries `pg_database_size` and top `pg_total_relation_size` tables against Neon's `1,073,741,824` byte (`1 GB`) logical limit with `info` (`60%`), `warning` (`75%`), and `critical` (`90%`) thresholds.

### Live Production Dry-Run Cleanup (Before Enabling Live Schedule)
Executed directly against Neon production after migration `0005_phase15_lifecycle_tables`:
- `mode`: `"dry_run"`, `status`: `"completed"`
- Expired candidates: `0` news docs, `0` SEC docs, `0` protected docs skipped, `0` chunks, `0` embeddings, `0` BM25 postings/terms, `0` events, `0` ingestion runs.

---

## 5. Verification Results

### Database Migration (`0005_phase15_lifecycle_tables`)
- SQLite round-trip: `0001 → 0005 → 0004 → 0005` passed (`UP1=0`, `DOWN=0`, `UP2=0`).
- Neon production upgrade: `0004_create_research_reports → 0005_phase15_lifecycle_tables` passed (`UPGRADE=0`).
- Neon read-only MCP verification: `alembic_rev = 0005_phase15_lifecycle_tables`, `table_count = 20`, `phase15_tables = 2`, `emb_type = vector(768)`, `hnsw_ok = true`, `db_bytes = 11,108,352` (`1.03%` of `1 GB` limit).

### Automated Tests & Static Checks
- **Backend Ruff:** `0` issues.
- **Backend MyPy:** `0` issues on all modified/created files (`sources.py`, `source_catalog.py`, `lifecycle.py`, `manual_refresh.py`, `cleanup_expired_data.py`, `scheduler.py`, `rss.py`).
- **Backend Pytest:** `142/142` passing (including `8/8` new Phase 15 tests covering catalog licensing, RSS `304`/size cap, Indian doc types, global `5/hr` cap across distinct IPs, concurrent lock & stale recovery, API routes, retention dry-run/execute, protected report refs, orphan BM25 term cleanup, idempotency, and post-cleanup BM25 retrieval).
- **Frontend:** `typecheck` (`0`), `eslint` (`0`), `vitest` (`9/9` passed), production `build` (`0`).

### Live GitHub Actions Ingestion Run (`52531337485`)
- Parameters: `source=rss`, `max_records=10`, `dry_run=false`, `run_processing=true`, `run_indexing=true`, `embed=true`, `run_cleanup=false`.
- Result: **`completed` / `success` in `44.11 s`**, `0` errors, `0` warnings.
- Feeds fetched: all 10 enabled feeds succeeded (including `SEBI`, `RBI Press`, `RBI Notifications`, `RBI Speeches`, `BIS Press`, `BIS Speeches`).
- Counts: `records_discovered: 10`, `records_inserted: 6`, `records_skipped: 4`, `records_failed: 0`, `chunks_created: 6`, `embeddings_generated: 6`, `embeddings_failed: 0`, `bm25_probe_error: null`.

### Live Production Counts (`/api/v1/sources/pipeline-status`)
- `documents`: `17` (`rss: 12`, `sec_edgar: 5`)
- `document_chunks`: `17` (`17/17` embedded `vector(768)`)
- `embedding_cache`: `17`
- `bm25_terms`: `318`, `bm25_postings`: `389`
- `companies`: `3` (`GOOGL`, `AAPL`, `MSFT`), `events`: `7`, `sentiment_results`: `22`
- `economic_series`: `18`, `economic_observations`: `165`
- `research_reports`: `0`, `ingestion_runs`: `7`
- `backlog`: `0` awaiting processing, `0` processing failures, `0` awaiting embedding, `0` embedding failures.

### Live Hybrid RAG Verification (Newly Ingested Indian Content)
- `POST /api/v1/retrieval/hybrid` (`"RBI digital banking co-operative banks"`): `mode: "hybrid_rrf"`, `degraded: null`, `dense_rank: 1`, `sparse_rank: 1`, `5` hits.
- `POST /api/v1/retrieval/sparse`: top hit `#1` = `NOTIFICATIONS FROM RBI` — *"Reserve Bank of India (Rural Co-operative Banks – Digital Banking Channels Authorisation) Amendment Directions, 2026"* (BM25 score `12.55`).
- Render app logs confirmed `gemini-embedding-001:batchEmbedContents "HTTP/1.1 200 OK"` and zero errors.

### Live Chrome Browser Verification (`https://finnews-blond.vercel.app`)
- Checked read-only (did **not** click `"Update Latest Financial Data"` to preserve the live `5/5` quota).
- Dashboard displays `Public Financial Data Refresh` (`Ready`, `5/5 updates left this hour`, `02:30 UTC` schedule note, `DB 10.59 MB / 1024.00 MB (1.03%)`), `Global & Indian Source Coverage` (`13 enabled`, `4 India`, `9 Global`, `6 license-restricted`), and newly ingested SEBI & RBI items.
- **Console errors:** `0`, **Console warnings:** `0`, **DevTools issues:** `0`, **Failed network requests:** `0` (`27/27` returned `200`/`304`), **Horizontal overflow:** none.

---

## 6. Remaining Honest Limitations & Deferred Items

1. **Render Free background refresh:** Without optional `GITHUB_DISPATCH_TOKEN`, public manual refresh runs on a best-effort Render daemon thread. Process restarts or sleep recover cleanly via `lock_expires_at`.
2. **SEBI RSS publish dates:** SEBI's RSS XML omits standard `pubDate` tags on some entries, so the UI honestly renders `Unavailable` rather than inventing a timestamp.
3. **FRED API:** Remains disabled until an optional free `FRED_API_KEY` is added.
4. **Restricted Indian/global media:** `Mint`, `Economic Times`, `Business Standard`, `CNBC`, `Bloomberg`, and `Reuters` remain disabled pending explicit redistribution licensing.
5. **Minor UI note:** On the initial screenshot capture, the `Observed News Sentiment` Recharts bar animation was mid-transition (legend counts rendered accurately: Positive `1`, Neutral `15`, Negative `1`).
6. **GitHub Actions Node.js 20 warning:** `actions/checkout@v4` and `actions/setup-python@v5` emit a runner deprecation notice for Node 20 → Node 24 (non-blocking).
