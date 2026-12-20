# FinNews API Documentation

> **Status:** Base URL prefix `/api/v1`. In Phase 1, only the health and service metadata endpoints below are **implemented**. All other routes are **planned** and will return `404` until implemented in their respective phase.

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

## Planned Endpoints (Phases 2–9)

| Route Group | Phase | Description |
| --- | --- | --- |
| `GET /api/v1/sources`, `GET /api/v1/ingestion/runs` | 2 | Connector health, coverage metadata, and ingestion run history |
| `GET /api/v1/news`, `GET /api/v1/news/{id}` | 2 | Paginated, filterable financial news with provenance & access level |
| `GET /api/v1/companies`, `GET /api/v1/companies/{ticker}` | 3 | Company directory, mentions, sentiment, and events |
| `GET /api/v1/events`, `GET /api/v1/events/{id}` | 3 | Clustered financial events and supporting sources |
| `GET /api/v1/economics/series`, `GET /api/v1/economics/series/{id}` | 2–3 | World Bank and FRED macroeconomic indicators |
| `POST /api/v1/search` | 4–5 | Hybrid dense + sparse search with RRF scoring |
| `POST /api/v1/research/ask` | 5–6 | Citation-grounded AI research query (returns `503` when free LLM quota is exhausted) |
| `POST /api/v1/research/compare` | 7 | Side-by-side company and competitor analysis |
| `GET /api/v1/reports`, `POST /api/v1/reports` | 7 | Evidence-grounded research reports |
| `GET /api/v1/system/ai-usage`, `GET /api/v1/system/evaluations` | 6 & 9 | Free-tier quota transparency and RAG evaluation metrics |
