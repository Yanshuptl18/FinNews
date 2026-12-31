# FinNews Architecture

FinNews uses a **modular monolith** architecture so the full platform stays easy to understand, test, and run on free-tier cloud infrastructure—without Redis, Celery, RabbitMQ, or local LLM servers.

## High-Level Flow

```mermaid
flowchart LR
    User["User / Browser"] -->|HTTPS| FE["React + Vite Frontend\n(Vercel Hobby)"]
    FE -->|REST /api/v1| BE["FastAPI Backend\n(Render Free)"]
    BE -->|SQL + pgvector| DB[("Neon PostgreSQL 18.7\npgvector 0.8.7")]
    BE -->|Cloud Embeddings & Generation| Gemini["Google Gemini API\n(Free Tier)"]
    GHA["GitHub Actions\n(Ingestion & Benchmarks)"] -->|Fetch Public Feeds| Sources["SEBI · RBI · Fed · SEC · ECB · BoE · BIS\nSEC EDGAR · World Bank · GDELT"]
    GHA -->|Persist & Index| DB
    User ---|Watchlist & Theme| LS["Browser localStorage"]
```

## Core Layers (`backend/app/`)

| Module | Responsibility |
| --- | --- |
| `core/` | Typed Pydantic settings, structured logging, exception handlers, IP rate limiting, SSRF URL safety |
| `db/` & `models/` | SQLAlchemy 2.0 ORM, lazy pooled engine, Alembic migrations (`0001`–`0008`), `30` tables |
| `ingestion/` | Official RSS/Atom & API connectors, normalization, deduplication, source catalog, `5/hr` manual refresh lock |
| `intelligence/` | Company resolution (SEC CIK seeding), lexicon sentiment, deterministic event classification & clustering |
| `knowledge/` | `chunk-v1` chunker, `gemini-embedding-001` (`768d`) with hash cache, SQL Okapi BM25, pgvector cosine search, RRF |
| `rag/` | Intent/temporal parsing, adaptive RRF weights, constraint-preserving decomposition, reranking, evidence selection, corroboration, contradiction detection, citation validation, pre-LLM sufficiency gate |
| `llm/` | Cloud-only Gemini provider (`gemini-3.5-flash-lite`), quota manager, response cache, claim verifier, abstention fallback |
| `research/` | Company profiles, competitor comparison, event impact, risk/opportunity, macro analysis, JSON report storage |
| `jobs/` | CLI entry points for ingestion, processing, indexing, BM25 reindexing, and retention cleanup |
| `api/` | FastAPI router exposing **57** public endpoints with OpenAPI docs at `/docs` |

## Key Design Decisions

- **Cloud-only LLM inference:** Uses Google Gemini Developer API free tier (`paid_fallback_enabled: false`, `local_llm_enabled: false`). No Ollama or local generative models.
- **No user authentication:** Publicly accessible with no login, passwords, JWTs, or user tables. Watchlists and UI preferences live in browser `localStorage`; abuse protection uses backend rate limiting and a global PostgreSQL-serialized `5/hr` manual refresh limit.
- **Graceful degradation:** If embeddings are unavailable, hybrid retrieval transparently falls back to `sparse_only_fallback` (SQL Okapi BM25). If evidence is weak or free quota is exhausted, the assistant returns an evidence-only response without calling Gemini.
- **Offloaded cloud evaluation:** Heavy sentiment and RAG benchmarks run on GitHub Actions workers rather than the Render Free web service (`512 MB` RAM).
- **Safe retention lifecycle:** Scheduled cleanup expires old news (`90d`), old SEC filings (`730d`), unreferenced events (`180d`), and old run logs (`30d`) while preserving companies, macro history, and research reports—and defers deletions while an evaluation run holds an active lock.
