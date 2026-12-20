# FinNews Testing Strategy

> **Status:** Foundation test suites (Pytest + Vitest) and CI checks are **implemented** in Phase 1. Data ingestion, RAG evaluation, and LLM failure tests are **planned** for Phases 2–9.

## 1. Test Pyramid

| Layer | Tooling | Scope | Status |
| --- | --- | --- | --- |
| Backend unit tests | Pytest | Config parsing, rate limiter, helpers, validation | Implemented (Phase 1) |
| Backend integration tests | Pytest + FastAPI `TestClient` | HTTP routes, CORS, error formatting, health/readiness probes | Implemented (Phase 1) |
| Frontend component tests | Vitest + React Testing Library + jsdom | Shell rendering, navigation, honest planned-module states | Implemented (Phase 1) |
| Static analysis & typing | Ruff, TypeScript (`tsc --noEmit`), ESLint | Style, lint rules, type safety | Implemented (Phase 1) |
| Backend strict typing | MyPy | Critical core/service/RAG modules | Planned (Phase 2+) |
| Connector & ingestion tests | Pytest + recorded fixtures (no live flakiness) | GDELT/RSS/SEC/World Bank/FRED parsing, deduplication, idempotency, fault isolation, rate-limit backoff, missing API keys | Implemented (Phase 2) |
| Intelligence & NLP tests | Pytest + deterministic fixtures (no downloads) | Company normalization, SEC tickers parsing, ambiguous ticker handling, lexicon sentiment, 21-type events & exclusions, clustering, summarization, idempotent pipeline & retries, Phase 3 APIs | Implemented (Phase 3) |
| Knowledge base & retrieval tests | Pytest + mocked embeddings + Alembic SQLite round-trip | Chunking boundaries/overlap/permissions, Gemini REST provider validation/429/timeout/cache, exact Okapi BM25 math, RRF formula & fallbacks, Alembic upgrade/downgrade, synthetic eval metrics, Phase 4 APIs | Implemented (Phase 4) |
| Advanced RAG & citation tests | Pytest + deterministic fixtures | Intent/temporal/decomposition, reranker weights & missing signals, corroboration, contradiction categories, evidence diversity/dissent preservation, strict citation validation, sufficiency, `nDCG@K` & rerank ablation, Phase 5 APIs | Implemented (Phase 5) |
| Cloud LLM & grounding tests | Pytest + mocked HTTP (`httpx.MockTransport`) | Gemini error taxonomy (`paid_billing_required`, 429 RPM/RPD/TPM, free tier unavailable, timeout, truncation, invalid JSON), QuotaManager, prompt-injection escaping, LRU cache invalidation/eviction, sufficiency gating, fabricated IDs/ungrounded numbers, `/assistant/*` APIs | Implemented (Phase 6) |
| RAG & citation tests | Pytest + curated golden dataset | Recall@k, RRF fusion, URL/title citation faithfulness, insufficient-evidence detection | Planned (Phases 5 & 9) |
| Financial research engine tests | Pytest + isolated SQLite + Alembic round-trip + mocked LLM | Company resolution/ambiguity, metric currency/period/unit compatibility, event impact & market-price disclaimer, risk/opportunity event dedup & syndication exclusion, macro null/unit checks, all 7 report types & persistence, orchestrator cache/quota/billing-block fallback, Alembic `0004` upgrade/downgrade | Implemented (Phase 7) |
| Frontend full product tests | Vitest + React Testing Library + jsdom + `ResizeObserver` polyfill | Overview no-login + API online, theme persistence, corrupted watchlist recovery, metadata-only news enforcement, company profile metrics/disclaimer, macro `Missing (null)`, assistant `paid_billing_required` notice, event qualitative analysis, 404 & unsafe URL blocking | Implemented (Phase 8) |
| Security, SSRF, resilience & RAG eval | Pytest + `httpx.MockTransport` + isolated SQLite | SSRF URL/DNS/redirect blocking, HTTP security headers, 1 MiB body limit, SQLi parameterization, prompt-injection escaping, reproducible Okapi BM25 RAG eval (`Recall@5`, `MRR`, `nDCG@10`, citation validity, fabricated claim rejection), Gemini 429/400/403/503/timeout/malformed-JSON matrix | Implemented (Phase 9) |

## 2. Phase 1 Test Coverage

- `tests/unit/test_config.py`: verifies default settings, CORS origin parsing, and environment flag handling.
- `tests/unit/test_rate_limit.py`: verifies sliding-window allowance, `429` enforcement, and `Retry-After` header.
- `tests/integration/test_health_api.py`: verifies `/`, `/api/v1/health/live`, `/api/v1/health/ready` (both mocked-healthy `200` and unavailable `503`), and `/api/v1/health` degraded reporting.
- `frontend/src/App.test.tsx`: verifies dashboard opens directly without a login screen, displays FinNews branding, marks future modules clearly as planned, and renders no fabricated financial metrics.

## 3. Continuous Integration (GitHub Actions)

`.github/workflows/ci.yml` runs on pushes and pull requests to `main`:
1. **Backend job (Python 3.11):** installs `backend/requirements.txt`, runs `ruff check backend tests`, runs `pytest`.
2. **Frontend job (Node 22):** runs `npm ci`, `npm run typecheck`, `npm run lint`, `npm test`, and `npm run build`.

## 4. Reporting Integrity Rule

- Never report a check as passing unless it was actually executed and exited with code `0`.
- Clearly distinguish mocked DB readiness tests from live PostgreSQL connectivity checks.
