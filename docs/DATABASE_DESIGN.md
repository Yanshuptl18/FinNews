# FinNews Database Design

> **Status:** Phases 1–4 and Phase 7 schemas (`0001`–`0004`, `18` tables including `alembic_version`) are current head. Phases 5 and 6 intentionally add **no new tables**. Phase 7 adds only `research_reports` (compact structured JSON payloads, no duplicated article bodies, no personal data, retention & byte caps enforced for Neon Free's 1 GB limit).

## 1. Database Choice & Free-Tier Verification

- **Engine:** PostgreSQL 16+ with `pgvector` extension.
- **Cloud Provider (Free Tier):** **Neon Postgres Free Tier** (verified no credit card, no 30-day expiry, 1 GB storage per project, 100 CU-hours/month, `pgvector` built in, scale-to-zero after 5 min with ~1–2s cold start).
- **Why not Render Free Postgres?** Render's free PostgreSQL databases expire after **30 days** (+ 14-day grace period), making them unsuitable for a persistent platform.
- **Local Development:** `infra/docker-compose.yml` provides `pgvector/pgvector:pg16`.

## 2. Storage Budget Planning (1 GB Neon Cap)

| Data Category | Strategy |
| --- | --- |
| Raw full text | Store only when licensing permits; prefer metadata + short snippet for restricted publishers. |
| Embeddings (`vector(768)`) | Use `gemini-embedding-001` truncated via MRL to 768 dims (~3 KB/row raw, plus HNSW index overhead) instead of 3072 dims (12 KB/row). |
| Retention policy | Planned Phase 9 archival/pruning for low-value duplicate/stale snippets while preserving core metadata, filings, and URLs. |

## 3. Phase 1 Foundation (Implemented)

- `backend/app/db/base.py` — `DeclarativeBase` with deterministic Alembic naming conventions (`ix_`, `uq_`, `ck_`, `fk_`, `pk_`).
- `backend/app/db/session.py` — Lazy engine/session initialization so imports and liveness probes do not crash if PostgreSQL is offline. Uses `pool_pre_ping=True`, configurable pool size, and connection timeout (`connect_timeout`).
- `backend/alembic/` — Configured to read `DATABASE_URL` from `app.core.config.get_settings()` and inspect `Base.metadata`.

## 4. Planned Schema Overview (Phases 2–7)

### Phase 2 — Ingestion & Provenance
- `data_sources` — Connector registry (`id`, `slug`, `name`, `source_type`, `base_url`, `poll_interval_min`, `is_enabled`, `license_notes`, `last_success_at`, `last_error`, `status`).
- `ingestion_runs` — Audit log per run (`id`, `source_id`, `started_at`, `finished_at`, `status`, `items_fetched`, `items_inserted`, `items_deduplicated`, `error_summary`).
- `documents` — Normalized financial items (`id`, `source_id`, `external_id`, `canonical_url`, `url_hash`, `content_hash`, `title`, `publisher`, `language`, `country`, `access_level` [`metadata_only` | `snippet_only` | `permitted_full_text`], `snippet`, `full_text`, `published_at`, `ingested_at`, `raw_metadata` JSONB).
  - *Constraint:* Separate `published_at` (publisher timestamp) and `ingested_at` (FinNews fetch timestamp).
  - *Idempotency:* Unique index on `url_hash` and `(source_id, external_id)`.
- `economic_series` & `economic_observations` — World Bank / FRED series metadata and `(series_id, observation_date, value)` unique rows.

### Phase 3 — Financial Intelligence
- `companies` — Canonical entity directory (`id`, `name`, `ticker`, `exchange`, `cik`, `sector`, `industry`, `country`, `aliases` JSONB).
- `document_entities` — Many-to-many links (`document_id`, `company_id`, `mention_count`, `relevance_score`, `sentiment_label`, `sentiment_score`).
- `events` — Detected financial event clusters (`id`, `event_type`, `title`, `summary`, `occurred_at`, `confidence`, `cluster_key`).
- `event_documents` — Mapping between events and supporting documents.

### Phase 4 — Knowledge Base & Retrieval
- `document_chunks` — Chunked text with provenance (`id`, `document_id`, `chunk_index`, `content`, `token_count`, `embedding` `vector(768)`, `fts_vector` `tsvector`, `created_at`).
  - *Note on sparse retrieval:* `tsvector` supports PostgreSQL full-text matching (`ts_rank` is **not** BM25). A dedicated BM25 scoring component will be added in Phase 4/5.
  - *Vector index:* HNSW (`vector_cosine_ops`) added once initial chunk volume warrants it.

### Phase 6 — Cloud LLM Operations & Caching
- `llm_usage_logs` — Request/token accounting per provider/model (`id`, `provider`, `model`, `operation`, `prompt_tokens`, `completion_tokens`, `status`, `latency_ms`, `created_at`).
- `llm_response_cache` — Deterministic cache (`cache_key` PK, `provider`, `model`, `response_json`, `expires_at`, `created_at`) to conserve free-tier quota.

### Phase 7 — Research Reports (`0004_create_research_reports`, Implemented)
- `research_reports` — Persists compact structured JSON reports (`id`, `report_uid` unique, `report_type` check constraint over 7 types, `title`, `subject_label`, `primary_company_id`, `event_id`, `sector`, `period_label`, `period_start`, `period_end`, `status` check constraint, `evidence_count`, `citation_count`, `source_count`, `llm_used` 0/1, `model_name`, `executive_summary`, `payload` JSON/JSONB, `size_bytes` non-negative check, `generated_at`, `created_at`).
  - *Indexes:* `report_type`, `primary_company_id`, `event_id`, `generated_at`.
  - *Storage decision & retention:* Raw article bodies, raw LLM prompts, and personal data are never stored. Writes enforce `RESEARCH_MAX_REPORT_BYTES` (`256,000` bytes default) and prune oldest reports past `RESEARCH_MAX_REPORTS_STORED` (`500` default) to protect Neon Free's 1 GB storage cap.
  - *Live status:* Reversible SQLite round-trip (`upgrade head` + `downgrade 0003`) and PostgreSQL offline `--sql` verified; live PostgreSQL execution pending database provisioning.
- `rag_evaluations` — Offline benchmark runs tracking retrieval recall, citation faithfulness, contradiction flags, and insufficient-evidence precision *(planned Phase 9)*.

> **No user/auth tables:** By design, FinNews has no `users`, `sessions`, `roles`, or `watchlists` tables in PostgreSQL. Watchlists and saved research live in browser `localStorage`.
