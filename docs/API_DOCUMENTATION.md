# FinNews API Documentation

> **Status:** Base URL prefix `/api/v1`. Phases 1–6 endpoints below are **implemented**. FinNews has **no automatic paid billing fallback** and **no local LLM inference**.

All endpoints are **public** (no authentication, no login, no API key required by browser users). Abuse protection uses IP-based rate limiting returning HTTP `429 Too Many Requests` with a `Retry-After` header.

Interactive OpenAPI documentation is automatically served by FastAPI at `/docs` and `/redoc` (JSON schema at `/openapi.json`).

---

## Implemented Endpoints (Phase 1)

### `GET /`
Basic root metadata response.

**Response `200 OK`:**
```json
{
  "service": "FinNews API",
  "version": "0.1.0",
  "environment": "development",
  "docs": "/docs",
  "health": "/api/v1/health"
}
```

### `GET /api/v1/health/live`
Liveness probe. Confirms the FastAPI process is running. Never requires the database to be reachable.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "service": "FinNews",
  "version": "0.1.0",
  "environment": "development",
  "timestamp": "2026-12-20T07:18:33.000000+00:00"
}
```

### `GET /api/v1/health/ready`
Readiness probe. Executes a lightweight `SELECT 1` check against PostgreSQL.

- Returns **`200 OK`** when the database is reachable.
- Returns **`503 Service Unavailable`** when the database is unreachable (does not crash the service or expose credentials).

**Response `200 OK` (or `503` with `status: "degraded"`):**
```json
{
  "status": "ok",
  "service": "FinNews",
  "version": "0.1.0",
  "environment": "development",
  "timestamp": "2026-12-20T07:18:33.000000+00:00",
  "checks": {
    "database": {
      "status": "ok",
      "latency_ms": 4.21,
      "detail": "PostgreSQL connection verified."
    }
  }
}
```

### `GET /api/v1/health`
Combined status endpoint used by the frontend shell to display backend version, phase, environment, and database connectivity status (returns HTTP `200` with `status: "degraded"` if only the database is down so browsers can inspect details cleanly without noisy error loops).

**Response `200 OK`:**
```json
{
  "status": "degraded",
  "service": "FinNews",
  "version": "0.1.0",
  "environment": "development",
  "phase": "phase-1-foundation",
  "timestamp": "2026-12-20T07:18:33.000000+00:00",
  "checks": {
    "database": {
      "status": "unavailable",
      "latency_ms": null,
      "detail": "Database connection unavailable."
    }
  }
}
```

---

## Standard Error Format

```json
{
  "error": {
    "code": "rate_limit_exceeded",
    "message": "Too many requests. Please retry after 12 seconds.",
    "status_code": 429
  }
}
```

---

## Implemented Endpoints (Phase 2 — Ingestion & Read APIs)

All list endpoints support `page` (`>=1`) and `page_size` (`1..100`, up to `200` for economic series observations) and never expose API keys or secrets.

- `GET /api/v1/sources` — Registered providers, license posture, polling interval, and `configured` state.
- `GET /api/v1/sources/health` — Aggregate health summary, `database_available` flag, schedule info, and latest run status per provider.
- `GET /api/v1/ingestion/runs` — Paginated audit history (`?source=&status=&page=&page_size=`).
- `GET /api/v1/ingestion/runs/{run_id}` — Single execution audit record (`404` if missing).
- `POST /api/v1/ingestion/trigger` — Manual bounded trigger (`source`, `queries`, `max_records <= 50`, `dry_run`). Enforces strict IP rate limiting (`INGESTION_TRIGGER_RATE_LIMIT_PER_MINUTE`, returns `429`) and overlap lock (returns `409 Conflict` when another run is active).
- `GET /api/v1/news` — Paginated documents (`?source=&document_type=&publisher=&completeness=&q=&since=&until=&page=&page_size=`).
- `GET /api/v1/news/{document_id}` — Full provenance, license metadata, and permitted content (`404` if missing).
- `GET /api/v1/economics/series` — Paginated indicator series (`?source=&country_code=&q=&page=&page_size=`).
- `GET /api/v1/economics/series/{series_id}` — Series metadata with paginated observations (missing values returned as `null`, never `0`).

---

## Implemented Endpoints (Phase 3 — Financial Intelligence APIs)

- `GET /api/v1/companies` — Search, filter (`q`, `sector`, `country_code`, `exchange`), sort (`name`, `ticker`, `updated`), paginate.
- `GET /api/v1/companies/{company_id}` — Canonical profile + all provenance-tagged identifiers/aliases (`404` if missing).
- `GET /api/v1/companies/{company_id}/news` — Paginated resolved documents with entity confidence, relevance, and extractive summary.
- `GET /api/v1/companies/{company_id}/events` — Paginated canonical events (`?event_type=&since=&until=`).
- `GET /api/v1/companies/{company_id}/sentiment` — Company-specific sentiment totals, averages, daily timeline, and disclaimer.
- `GET /api/v1/events` — Paginated clustered events (`?event_type=&company_id=&status=&q=&since=&until=&sort=recent|importance`).
- `GET /api/v1/events/{event_id}` — Event detail with all corroborating/syndicated documents and provenance links.
- `GET /api/v1/sentiment/overview` — Document-level sentiment distribution, daily timeline, model metadata, and disclaimer.
- `GET /api/v1/intelligence/status` — Aggregate counts (documents completed/failed/pending, companies, events, sentiments), active backend, and overlap flag.
- `POST /api/v1/intelligence/process` — Bounded batch trigger (`batch_size <= 50`, `document_ids`, `retry_failed`, `force`), strict IP rate limit (`429`), and overlap lock (`409`).

---

## Implemented Endpoints (Phase 4 — Knowledge Base & Hybrid Retrieval)

- `GET /api/v1/knowledge/status` — Chunk counts, embedding cache size, BM25 vocabulary/postings stats, and embedding provider readiness (no API key exposed).
- `GET /api/v1/knowledge/documents/{document_id}/chunks` — Paginated chunks with offsets, hashes, completeness type, and embedding status (excludes raw float vectors).
- `POST /api/v1/knowledge/index` — Bounded (`batch_size <= 50`), rate-limited (`429`), overlap-locked (`409`) chunking, BM25 indexing, and cache-first cloud embedding trigger.
- `POST /api/v1/retrieval/dense` — `pgvector` cosine-similarity retrieval (`503` if `GEMINI_API_KEY` is missing or quota exhausted; `502` on upstream failure).
- `POST /api/v1/retrieval/sparse` — Genuine SQL-backed Okapi BM25 retrieval (`k1`, `b` configurable; works with zero API keys).
- `POST /api/v1/retrieval/hybrid` — Reciprocal Rank Fusion (`RRF(d) = sum 1 / (k + rank_i(d))`) with transparent `dense_only_fallback` / `sparse_only_fallback` degraded-mode flags and exact component ranks/scores.

---

## Implemented Endpoints (Phase 5 — Advanced RAG, Evidence & Citations)

- `GET /api/v1/rag/status` — Readiness, `llm_answer_generation_enabled: false`, rerank weights, and in-process latency/request counters.
- `POST /api/v1/rag/query/prepare` — Deterministic intent classification, Phase 3 entity/ticker resolution, temporal bounds, and bounded subqueries.
- `POST /api/v1/rag/retrieve` — Full 10-stage evidence pipeline returning reranked & selected evidence, corroboration, contradictions, citation validation, sufficiency status, and stage timings (works without `GEMINI_API_KEY` via `sparse_only_fallback`).
- `POST /api/v1/rag/evidence/select` — Same curated evidence contract emphasizing diversity, company coverage, and dissent preservation.
- `POST /api/v1/rag/citations/validate` — Strict DB verification of `document_id`, `chunk_id`, relationship, HTTP(S) URL, publisher, and `content_type`.
- `POST /api/v1/rag/contradictions/detect` — Pairwise numeric/currency/period/unit/directional conflict checks without deciding which publisher is correct.

---

## Implemented Endpoints (Phase 6 — Grounded AI Research Assistant)

- `GET /api/v1/assistant/status` — Non-sensitive cloud LLM readiness, model ID/verification date (`2026-12-20`), `paid_fallback_enabled: false`, `local_llm_enabled: false`, `provider_context_caching_enabled: false`, cache stats, and observability metrics.
- `GET /api/v1/assistant/quota` — Local conservative RPM/RPD counters, measured token totals, cooldown state, and billing-disable status (never exposes API keys).
- `POST /api/v1/assistant/answer` — Full grounded flow: Phase 5 retrieval → sufficiency gate → injection-hardened context → LRU cache (with citation revalidation) → quota check → Gemini structured generation (`responseSchema` + Pydantic) → strict claim-level citation & numeric grounding verifier. Supports `answer_style` (`concise`, `detailed`, `technical`, `executive_brief`, `comparison`, `timeline`, `risk_analysis`). Gracefully returns `evidence_only_*` status when evidence is insufficient, key is missing, quota is exhausted, or billing is required.

---

## Planned Endpoints (Phases 7–9)

| Route Group | Phase | Description |
| --- | --- | --- |
| `POST /api/v1/research/compare` | 7 | Side-by-side company and competitor analysis |
| `GET /api/v1/reports`, `POST /api/v1/reports` | 7 | Evidence-grounded research reports |
| `GET /api/v1/system/ai-usage`, `GET /api/v1/system/evaluations` | 6 & 9 | Free-tier quota transparency and RAG evaluation metrics |
