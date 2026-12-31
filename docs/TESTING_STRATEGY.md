# FinNews Testing Strategy

FinNews uses automated unit, integration, static analysis, and build checks on both backend and frontend, plus isolated cloud evaluation workers for real-world RAG and sentiment benchmarking.

## Test Layers

| Layer | Tools | Coverage |
| --- | --- | --- |
| Backend unit tests | Pytest | Config, rate limiting, normalization, dedup, entity resolution, BM25/RRF math, adaptive RRF routing, query decomposition constraints, reranking, evidence sufficiency, abstention rules, citation/claim checks, SSRF protection, retention lock deferral |
| Backend integration tests | Pytest + FastAPI `TestClient` | Health/readiness probes, ingestion/intelligence/knowledge/RAG/assistant/research routes, CORS, error formatting, Alembic SQLite migration round-trips |
| Static analysis & typing | Ruff, MyPy | Python lint rules and static type checking across `backend/app` (`156` files) |
| Frontend tests | Vitest + React Testing Library | No-login overview shell, theme toggle, watchlist recovery, metadata-only news enforcement, macro `null` handling, assistant quota/billing messaging, unsafe URL blocking |
| Frontend checks | `tsc -b`, ESLint, Vite build | Type safety, lint rules, and production bundle verification |
| Cloud evaluation | GitHub Actions | Real-corpus RAG evaluation (`rag-evaluation.yml`) and sentiment model benchmark (`sentiment-benchmark.yml`) |

## Running Checks Locally

### Backend (from repository root)

```powershell
backend\.venv\Scripts\python.exe -m ruff check backend tests
backend\.venv\Scripts\python.exe -m mypy --config-file pyproject.toml backend\app
backend\.venv\Scripts\python.exe -m pytest -q
```

### Frontend (from `frontend/`)

```powershell
npm run typecheck
npm run lint
npm test -- --run
npm run build
```

## Latest Verified Results
- **Backend:** `ruff check` `0` errors · `mypy` `0` issues (`156` files) · `pytest` **`202/202` passed**
- **Frontend:** `typecheck` `0` errors · `eslint` `0` errors · `vitest` **`9/9` passed** · `vite build` succeeded

## Continuous Integration
`.github/workflows/ci.yml` runs on pushes and pull requests to `main`:
1. **Backend (Python 3.11):** installs `backend/requirements.txt`, runs `ruff check backend tests`, runs `pytest`.
2. **Frontend (Node 22):** runs `npm ci`, `npm run typecheck`, `npm run lint`, `npm test`, and `npm run build`.
