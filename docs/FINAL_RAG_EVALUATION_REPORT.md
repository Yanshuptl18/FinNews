# FinNews — Final RAG, Citation & AI Reliability Evaluation Report

**Date:** 2026-12-29  
**Branch / Audited Commit:** `main` (codebase `db5ab6c`, `0005` Ruff import fix pending final commit)  
**Production Backend:** `https://finnews-h33t.onrender.com`  
**LLM / Embedding Stack:** Google Gemini Developer API free tier (`gemini-3.5-flash-lite`, `gemini-embedding-001` `768`-dim). **No Ollama, no local LLM, no paid fallback.**

> **Honesty notice:** This report strictly separates **synthetic deterministic fixture metrics** from **live production observations**. Synthetic scores confirm algorithm correctness, NOT general real-world financial retrieval benchmarks across thousands of documents.

---

## 1. Retrieval Architecture Verified in Source

| Stage | Module | Verification |
| --- | --- | --- |
| Document chunking | `backend/app/knowledge/chunking.py` | Offset-preserving, versioned (`chunk-v1`, target `400`, overlap `50`, max `500` tokens) |
| Cloud embeddings | `backend/app/knowledge/embeddings/` | `gemini-embedding-001`, `768` dimensions, cache-first (`embedding_cache`) |
| Dense retrieval | `backend/app/knowledge/retrieval/dense.py` | Native pgvector `vector(768)` cosine distance (`VECTOR_TYPE` base flipped in `9b8efb3`) + HNSW index `ix_document_chunks_embedding_hnsw` |
| Sparse retrieval | `backend/app/knowledge/retrieval/sparse.py` | Genuine SQL-backed Okapi BM25 (`k1=1.5`, `b=0.75`) over `bm25_terms` + `bm25_postings` (NOT `ts_rank`) |
| Hybrid fusion | `backend/app/knowledge/retrieval/hybrid.py` | Reciprocal Rank Fusion (`RRF_K=60`) with transparent `dense_only_fallback` / `sparse_only_fallback` flags |
| Query understanding | `backend/app/rag/query_understanding/` | Deterministic intent, temporal bounds, entity/ticker resolution, bounded subqueries |
| Reranking | `backend/app/rag/reranking/reranker.py` | Deterministic multi-factor reranking (company/event match, freshness, syndication penalty) |
| Evidence selection | `backend/app/rag/evidence/selector.py` | Diversity-aware selection preserving company coverage and contradictory claims |
| Corroboration & contradictions | `backend/app/rag/evidence/` | Pairwise numeric/currency/period/unit conflict checks without picking winners |
| Citation validation | `backend/app/rag/citations/validator.py` | Strict DB verification of `document_id`, `chunk_id`, HTTP(S) URL, publisher, completeness |
| Sufficiency gate & abstention | `backend/app/rag/evidence/sufficiency.py` | Refuses generation (`evidence_only_insufficient`) when corpus coverage is weak |
| Claim verifier | `backend/app/llm/verification/claim_verifier.py` | Rejects fabricated evidence IDs and ungrounded numeric claims |

---

## 2. Synthetic Deterministic Evaluation (`tests/integration/test_phase9_rag_eval_and_resilience.py`)

**Dataset type:** **SYNTHETIC** (`6` curated SQLite documents covering `Alpha Tech`, `Beta Bank`, `Federal Reserve`, `CPI` + `1` out-of-corpus distractor query; sparse BM25-only mode with `embedding_provider=None`).

| Metric | Measured Score (Synthetic) | Note |
| --- | --- | --- |
| Recall@5 | `1.00` (4/4 answerable cases) | Synthetic 6-doc fixture only |
| MRR | `1.00` | Synthetic 6-doc fixture only |
| nDCG@10 | `1.00` | Synthetic 6-doc fixture only |
| Citation validity | `100%` (`valid_count == total_checked`) | Verified against SQLite DB records |
| Contradiction detection | Pass (`potential_contradiction` flagged) | `$10.0B` vs `$12.5B` same company/period |
| Fabricated claim rejection | Pass (`invalid_reference_count == 1`, `should_reject == True`) | Rejected `ev-fake-99` and `$999B` |
| Out-of-corpus abstention | Pass (`insufficient` / `partially_sufficient`) | `"Quantum computing space mining IPO on Mars"` |

**Why these scores are NOT real-world benchmarks:** A 6-document fixture with low vocabulary overlap makes retrieval near-trivial. Representative real-world Recall@5/MRR/nDCG requires a labeled corpus of hundreds to thousands of live financial documents with human relevance judgments.

---

## 3. Live Production RAG Verification (`https://finnews-h33t.onrender.com`, `17` live documents)

All `17` production documents (`12` RSS including SEBI/RBI/BIS/Fed/SEC/ECB/BoE, `5` SEC EDGAR) have `17/17` completed `vector(768)` embeddings, `318` BM25 terms, and `389` BM25 postings (`0` orphans, `0` missing embeddings).

| Live Check | Endpoint | Latency | Measured Result |
| --- | --- | --- | --- |
| Dense retrieval | `POST /api/v1/retrieval/dense` (`"Apple 10-K filing"`) | `1957 ms` | `HTTP 200`, `mode: dense`, `degraded: null`, `hits: 3` |
| Sparse BM25 | `POST /api/v1/retrieval/sparse` (`"RBI digital banking"`) | `2159 ms` | `HTTP 200`, `mode: sparse_bm25`, `degraded: null`, `hits: 3` |
| Hybrid RRF | `POST /api/v1/retrieval/hybrid` (`"Federal Reserve interest rate"`) | `3178 ms` | `HTTP 200`, `mode: hybrid_rrf`, `degraded: null`, `hits: 3` |
| Full RAG (supported) | `POST /api/v1/rag/retrieve` (`"RBI digital banking co-operative banks"`) | `4825 ms` | `HTTP 200`, `hybrid_rrf`, `degraded: null`, `sufficiency: sufficient` (`0.9023`), **`citations: 3/3 valid (100%)`** (`doc 14`, `doc 13`, `doc 1`) |
| Full RAG (unsupported) | `POST /api/v1/rag/retrieve` (`"What was SpaceX Starship profit margin in 1998?"`) | `4271 ms` | `HTTP 200`, `sufficiency: insufficient` |
| Assistant abstention | `POST /api/v1/assistant/answer` (same unsupported query) | — | `HTTP 200`, **`answer_status: evidence_only_insufficient`**, `0` LLM tokens consumed |

Render runtime logs confirmed `gemini-embedding-001:batchEmbedContents "HTTP/1.1 200 OK"` with **zero** `cosine_distance` fallback errors.

---

## 4. Gemini AI Reliability & Fault-Handling Matrix

Verified in `test_gemini_resilience_matrix_no_paid_fallback` (`tests/integration/test_phase9_rag_eval_and_resilience.py`) and `tests/unit/test_llm_provider_and_quota.py`:

| Condition | Expected Behavior | Verified |
| --- | --- | --- |
| HTTP `429` (free-tier rate limit) | Raises `LLMQuotaError`, no paid fallback | Pass |
| HTTP `400` / `403` / `503` | Raises `LLMError`, controlled unavailable state | Pass |
| `httpx.ReadTimeout` | Raises `LLMError`, no hang | Pass |
| Malformed JSON (`not-json{{`) | Raises `LLMInvalidOutputError`, rejected | Pass |
| Incomplete schema (`{"answer":"only"}`) | Raises `LLMInvalidOutputError`, rejected | Pass |
| Missing `GEMINI_API_KEY` | Graceful sparse-only / evidence-only fallback | Pass |
| Paid fallback / local LLM | Explicitly disabled (`paid_fallback_enabled: false`, `local_llm_enabled: false`) | Pass |

---

## 5. Known RAG & AI Limitations

1. **Small live corpus (`17` documents):** Retrieval quality on real-world queries will evolve as daily `02:30 UTC` ingestion grows the corpus over the 90-day news / 730-day SEC windows.
2. **Snippet/metadata-only content:** RSS feeds store publisher-supplied summaries and metadata only — never paywalled full text — limiting depth for complex multi-step earnings questions.
3. **No live `generateContent` benchmark in this final pass:** Intentionally conserved Gemini free-tier quota during audit checks; live `generateContent` remains covered by mocked schema/resilience tests and prior Phase 12 verification.
4. **No cross-encoder / neural reranker:** FinNews uses a transparent deterministic multi-factor reranker (`reranker.py`) to maintain **₹0** operating cost and predictable latency.
5. **In-memory LLM quota/cache on Render:** Counters reset whenever Render Free restarts or wakes from sleep; Gemini's own server-side free-tier limits remain the hard ceiling.
