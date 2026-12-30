"""Genuine SQL-backed Okapi BM25 sparse retrieval (NOT PostgreSQL ts_rank).

Formula (Robertson-Spärck Jones non-negative IDF variant):
    IDF(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
    BM25(D, Q) = sum_{t in Q} IDF(t) * (tf(t, D) * (k1 + 1))
                 / (tf(t, D) + k1 * (1 - b + b * (|D| / avgdl)))

Why SQL inverted-index tables instead of `pg_search` or `ts_rank`:
- Neon Free Tier lists `pg_search` as unavailable for new installs.
- PostgreSQL `ts_rank` is NOT BM25 and must never be mislabeled as BM25.
- Querying `bm25_terms` + `bm25_postings` runs on every PostgreSQL tier (and SQLite
  tests) without loading the entire corpus into application memory per request.
"""

from __future__ import annotations

import math
import time
from collections import defaultdict
from typing import Any

from sqlalchemy import Float, func, select, text
from sqlalchemy.orm import Session

from app.knowledge.bm25_index import tokenize_bm25
from app.knowledge.retrieval.dense import _build_provenance, build_retrieval_conditions
from app.knowledge.retrieval.schemas import (
    RankedChunkHit,
    RetrievalFilters,
    RetrievalResponseData,
)
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.knowledge import Bm25Posting, Bm25Term, DocumentChunk


def compute_bm25_term_score(
    *,
    term_freq: int,
    doc_freq: int,
    doc_length: int,
    total_docs: int,
    avg_doc_length: float,
    k1: float = 1.5,
    b: float = 0.75,
) -> float:
    """Compute exact Okapi BM25 contribution for a single (term, document) pair."""
    if term_freq <= 0 or total_docs <= 0 or doc_length <= 0:
        return 0.0
    safe_avgdl = avg_doc_length if avg_doc_length > 0.0 else float(doc_length)
    idf = math.log(1.0 + ((total_docs - doc_freq + 0.5) / (doc_freq + 0.5)))
    denom = term_freq + k1 * (1.0 - b + b * (doc_length / safe_avgdl))
    return idf * ((term_freq * (k1 + 1.0)) / denom)


def _filter_high_df_noise_terms(
    query_terms: list[str],
    term_dfs: dict[str, int],
    total_docs: int,
    max_df_ratio: float = 0.65,
) -> list[str]:
    """Drop extreme-frequency tokens (e.g. '2026' in 72% of docs) when other terms exist."""
    if total_docs < 10 or len(query_terms) <= 1:
        return query_terms
    informative = [
        t
        for t in query_terms
        if term_dfs.get(t, 0) > 0 and (term_dfs[t] / total_docs) <= max_df_ratio
    ]
    return informative if informative else query_terms


def search_sparse_bm25(
    session: Session,
    *,
    query: str,
    top_k: int = 10,
    filters: RetrievalFilters | None = None,
    k1: float = 1.5,
    b: float = 0.75,
) -> RetrievalResponseData:
    """Execute genuine Okapi BM25 retrieval using SQL inverted-index postings.

    On PostgreSQL, BM25 aggregation and LIMIT top_k execute strictly inside SQL via CTE
    so full chunk rows are never transferred unboundedly into application memory.
    """
    start = time.perf_counter()
    raw_query_terms = list(dict.fromkeys(tokenize_bm25(query)))
    if not raw_query_terms:
        return RetrievalResponseData(
            query=query,
            mode="sparse_bm25",
            hits=[],
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
            backend_info={"algorithm": "okapi_bm25_sql_inverted_index", "k1": k1, "b": b},
        )

    # Corpus-level N and avgdl aggregated inside SQL (no full-corpus load).
    stats_row = session.execute(
        select(
            func.count(func.distinct(Bm25Posting.chunk_id)),
            func.coalesce(func.sum(Bm25Posting.term_freq), 0),
        )
    ).one()
    total_docs = int(stats_row[0] or 0)
    total_tokens = int(stats_row[1] or 0)
    if total_docs == 0 or total_tokens == 0:
        return RetrievalResponseData(
            query=query,
            mode="sparse_bm25",
            hits=[],
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
            backend_info={"algorithm": "okapi_bm25_sql_inverted_index", "k1": k1, "b": b},
        )
    avgdl = total_tokens / total_docs

    term_dfs = {
        str(term): int(df)
        for term, df in session.execute(
            select(Bm25Term.term, Bm25Term.doc_freq).where(Bm25Term.term.in_(raw_query_terms))
        ).all()
    }
    query_terms = _filter_high_df_noise_terms(raw_query_terms, term_dfs, total_docs)

    active_filters = filters or RetrievalFilters()
    filter_conditions = build_retrieval_conditions(active_filters)
    bound = session.get_bind()
    dialect = bound.dialect.name if bound is not None else "unknown"

    if dialect == "postgresql":
        # Push exact Okapi BM25 scoring & LIMIT top_k into PostgreSQL SQL CTE.
        doc_len_subq = (
            select(
                Bm25Posting.chunk_id.label("chunk_id"),
                func.sum(Bm25Posting.term_freq).label("doc_len"),
            )
            .group_by(Bm25Posting.chunk_id)
            .subquery("doc_lens")
        )
        idf_expr = func.ln(
            1.0
            + (
                (float(total_docs) - func.cast(Bm25Term.doc_freq, Float) + 0.5)
                / (func.cast(Bm25Term.doc_freq, Float) + 0.5)
            )
        )
        tf_f = func.cast(Bm25Posting.term_freq, Float)
        dl_f = func.cast(doc_len_subq.c.doc_len, Float)
        term_bm25 = idf_expr * (
            (tf_f * (k1 + 1.0)) / (tf_f + k1 * (1.0 - b + b * (dl_f / avgdl)))
        )

        scored_stmt = (
            select(
                Bm25Posting.chunk_id.label("chunk_id"),
                func.sum(term_bm25).label("bm25_score"),
                func.array_agg(Bm25Posting.term).label("matched_terms"),
            )
            .join(Bm25Term, Bm25Posting.term == Bm25Term.term)
            .join(doc_len_subq, Bm25Posting.chunk_id == doc_len_subq.c.chunk_id)
            .join(DocumentChunk, Bm25Posting.chunk_id == DocumentChunk.id)
            .join(Document, DocumentChunk.document_id == Document.id)
            .join(DataSource, Document.source_id == DataSource.id)
            .where(Bm25Posting.term.in_(query_terms))
        )
        if filter_conditions:
            scored_stmt = scored_stmt.where(*filter_conditions)
        scored_cte = (
            scored_stmt.group_by(Bm25Posting.chunk_id)
            .order_by(text("bm25_score DESC"), Bm25Posting.chunk_id.asc())
            .limit(top_k)
            .cte("top_bm25")
        )
        pg_rows: list[Any] = list(
            session.execute(
                select(
                    DocumentChunk,
                    Document,
                    DataSource.name,
                    scored_cte.c.bm25_score,
                    scored_cte.c.matched_terms,
                )
                .join(scored_cte, DocumentChunk.id == scored_cte.c.chunk_id)
                .join(Document, DocumentChunk.document_id == Document.id)
                .join(DataSource, Document.source_id == DataSource.id)
                .order_by(scored_cte.c.bm25_score.desc(), DocumentChunk.id.asc())
            ).all()
        )

        hits_pg: list[RankedChunkHit] = []
        for rank_idx, (chunk, doc, source_name, raw_sc, m_terms) in enumerate(pg_rows, start=1):
            rounded = round(float(raw_sc), 6)
            terms_tuple = tuple(sorted({str(t) for t in (m_terms or ())}))
            hits_pg.append(
                RankedChunkHit(
                    provenance=_build_provenance(chunk, doc, source_name),
                    score=rounded,
                    sparse_score=rounded,
                    sparse_rank=rank_idx,
                    matched_terms=terms_tuple,
                )
            )

        return RetrievalResponseData(
            query=query,
            mode="sparse_bm25",
            hits=hits_pg,
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
            backend_info={
                "algorithm": "okapi_bm25_sql_cte",
                "k1": k1,
                "b": b,
                "corpus_chunks": total_docs,
                "avgdl": round(avgdl, 2),
                "query_terms": query_terms,
                "filtered_high_df_terms": [t for t in raw_query_terms if t not in query_terms],
            },
        )

    # SQLite test fallback (exact Okapi BM25 in Python).
    postings_stmt = (
        select(
            Bm25Posting.chunk_id,
            Bm25Posting.term,
            Bm25Posting.term_freq,
            Bm25Term.doc_freq,
            DocumentChunk,
            Document,
            DataSource.name,
        )
        .join(Bm25Term, Bm25Posting.term == Bm25Term.term)
        .join(DocumentChunk, Bm25Posting.chunk_id == DocumentChunk.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .join(DataSource, Document.source_id == DataSource.id)
        .where(Bm25Posting.term.in_(query_terms))
    )
    if filter_conditions:
        postings_stmt = postings_stmt.where(*filter_conditions)
    rows = session.execute(postings_stmt).all()
    if not rows:
        return RetrievalResponseData(
            query=query,
            mode="sparse_bm25",
            hits=[],
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
            backend_info={
                "algorithm": "okapi_bm25_sql_inverted_index",
                "k1": k1,
                "b": b,
                "corpus_chunks": total_docs,
                "avgdl": round(avgdl, 2),
            },
        )

    matched_chunk_ids = list({int(row[0]) for row in rows})
    doc_lengths = {
        int(cid): int(length)
        for cid, length in session.execute(
            select(Bm25Posting.chunk_id, func.sum(Bm25Posting.term_freq))
            .where(Bm25Posting.chunk_id.in_(matched_chunk_ids))
            .group_by(Bm25Posting.chunk_id)
        ).all()
    }

    scores: dict[int, float] = defaultdict(float)
    matched_terms: dict[int, list[str]] = defaultdict(list)
    meta_by_chunk: dict[int, tuple[DocumentChunk, Document, str]] = {}

    for chunk_id, term, tf, df, chunk, doc, source_name in rows:
        cid = int(chunk_id)
        meta_by_chunk[cid] = (chunk, doc, source_name)
        term_score = compute_bm25_term_score(
            term_freq=int(tf),
            doc_freq=int(df),
            doc_length=doc_lengths.get(cid, int(tf)),
            total_docs=total_docs,
            avg_doc_length=avgdl,
            k1=k1,
            b=b,
        )
        scores[cid] += term_score
        if term not in matched_terms[cid]:
            matched_terms[cid].append(str(term))

    ranked = sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))[:top_k]
    hits: list[RankedChunkHit] = []
    for rank_idx, (cid, raw_score) in enumerate(ranked, start=1):
        chunk, doc, source_name = meta_by_chunk[cid]
        rounded = round(raw_score, 6)
        hits.append(
            RankedChunkHit(
                provenance=_build_provenance(chunk, doc, source_name),
                score=rounded,
                sparse_score=rounded,
                sparse_rank=rank_idx,
                matched_terms=tuple(sorted(matched_terms[cid])),
            )
        )

    return RetrievalResponseData(
        query=query,
        mode="sparse_bm25",
        hits=hits,
        latency_ms=round((time.perf_counter() - start) * 1000, 2),
        backend_info={
            "algorithm": "okapi_bm25_sql_inverted_index",
            "k1": k1,
            "b": b,
            "corpus_chunks": total_docs,
            "avgdl": round(avgdl, 2),
            "query_terms": query_terms,
        },
    )
