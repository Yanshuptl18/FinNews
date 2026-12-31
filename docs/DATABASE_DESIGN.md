# FinNews Database Design

FinNews uses **PostgreSQL 18.7** with **pgvector 0.8.7** hosted on **Neon Free Tier** (`neondb`). Local development uses `infra/docker-compose.yml` (`pgvector/pgvector:pg16`).

Current schema head: Alembic revision **`0008_phase21_abstention_source`** (**`30` public tables**, **`21 MB`** currently used).

## Schema Groups

### 1. Ingestion & Macroeconomic Data
- `data_sources` — Enabled and disabled source registry, metadata, and health tracking.
- `ingestion_runs` — Per-run fetch, insert, dedup, and error audit history.
- `documents` — Normalized financial documents with `published_at` vs. `ingested_at`, `content_completeness` (`metadata_only`, `snippet_only`, `permitted_full_text`), canonical URL, content hash, and provenance.
- `economic_series` & `economic_observations` — World Bank (and optional FRED) macroeconomic time series; missing observations are stored as `NULL`, never converted to `0`.

### 2. Financial Intelligence
- `companies` & `company_identifiers` — Canonical company profiles and authoritative identifiers (tickers, CIKs, aliases).
- `document_entities` — Resolved/ambiguous entity mentions per document.
- `sentiment_results` — Financial sentiment scores and labels per document.
- `events` & `event_documents` — Detected financial events and cross-source clustering links.
- `document_processing_states` — Idempotent processing checkpoints and retry tracking.

### 3. Knowledge Base & Hybrid Retrieval
- `document_chunks` — Provenance-preserving chunks (`chunk-v1`) with character offsets and `embedding vector(768)` indexed by HNSW **`ix_document_chunks_embedding_hnsw`** (`vector_cosine_ops`).
- `embedding_cache` — Content-hash cache avoiding duplicate Gemini embedding API calls.
- `bm25_terms` & `bm25_postings` — Exact SQL-backed Okapi BM25 inverted index (`k1=1.5`, `b=0.75`).

### 4. Research & Lifecycle
- `research_reports` — Compact structured JSON reports (byte-capped at `256 KB` and retention-capped at `500` reports).
- `manual_refresh_requests` & `cleanup_runs` — Public `5/hr` manual refresh quota/locking and retention cleanup audit logs.

### 5. Evaluation Tracking (Isolated from Production RAG Tables)
- Sentiment benchmarking: `benchmark_runs`, `benchmark_metrics`, `benchmark_predictions`, `benchmark_models` (cloud benchmark results served at `/benchmark`).
- RAG evaluation: `rag_eval_runs`, `rag_eval_queries`, `rag_eval_retrieval_results`, `rag_eval_answer_results`, `rag_eval_metrics` (served at `/rag-benchmark`).

### 6. No User / Auth Tables
By design, FinNews has no `users`, `sessions`, `roles`, or `watchlists` tables. Watchlists and UI preferences live in browser `localStorage`.

## Storage Discipline
- Uses `768`-dimensional vectors (`gemini-embedding-001` via MRL) instead of `3072`-dim vectors to stay well inside free-tier database storage.
- Stores permitted metadata/snippets rather than bloated restricted full text.
- Retention cleanup (`backend/app/jobs/cleanup_expired_data.py`) removes expired news (`90d`), SEC filings (`730d`), unreferenced events (`180d`), and non-running logs (`30d`), while preserving companies, macro history, and research reports.
