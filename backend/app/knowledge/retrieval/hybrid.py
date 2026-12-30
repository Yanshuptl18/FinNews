"""Hybrid retrieval using Reciprocal Rank Fusion (RRF).

Formula:
    RRF(d) = sum_i 1 / (k + rank_i(d))

Preserves exact component scores and ranks without fabricating missing scores.
Supports transparent dense-only and sparse-only degraded fallback modes.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from sqlalchemy.orm import Session

from app.knowledge.embeddings.base import BaseEmbeddingProvider
from app.knowledge.retrieval.dense import search_dense, search_dense_by_vector
from app.knowledge.retrieval.schemas import (
    ChunkProvenance,
    RankedChunkHit,
    RetrievalFilters,
    RetrievalResponseData,
)
from app.knowledge.retrieval.sparse import search_sparse_bm25

logger = logging.getLogger(__name__)


def fuse_rrf(
    *,
    dense_hits: list[RankedChunkHit],
    sparse_hits: list[RankedChunkHit],
    rrf_k: int = 60,
    top_k: int = 10,
    dense_weight: float = 1.0,
    sparse_weight: float = 1.0,
) -> list[RankedChunkHit]:
    """Deterministically fuse dense and sparse rankings via weighted Reciprocal Rank Fusion."""
    fused_scores: dict[int, float] = {}
    provenance_map: dict[int, ChunkProvenance] = {}
    dense_score_map: dict[int, float] = {}
    dense_rank_map: dict[int, int] = {}
    sparse_score_map: dict[int, float] = {}
    sparse_rank_map: dict[int, int] = {}
    terms_map: dict[int, tuple[str, ...]] = {}

    for rank_idx, hit in enumerate(dense_hits, start=1):
        cid = hit.provenance.chunk_id
        effective_rank = hit.dense_rank if hit.dense_rank is not None else rank_idx
        provenance_map[cid] = hit.provenance
        dense_score_map[cid] = hit.dense_score if hit.dense_score is not None else hit.score
        dense_rank_map[cid] = effective_rank
        fused_scores[cid] = fused_scores.get(cid, 0.0) + (
            dense_weight / (rrf_k + effective_rank)
        )

    for rank_idx, hit in enumerate(sparse_hits, start=1):
        cid = hit.provenance.chunk_id
        effective_rank = hit.sparse_rank if hit.sparse_rank is not None else rank_idx
        provenance_map.setdefault(cid, hit.provenance)
        sparse_score_map[cid] = hit.sparse_score if hit.sparse_score is not None else hit.score
        sparse_rank_map[cid] = effective_rank
        terms_map[cid] = hit.matched_terms
        fused_scores[cid] = fused_scores.get(cid, 0.0) + (
            sparse_weight / (rrf_k + effective_rank)
        )

    ordered = sorted(fused_scores.items(), key=lambda pair: (-pair[1], pair[0]))[:top_k]
    return [
        RankedChunkHit(
            provenance=provenance_map[cid],
            score=round(score, 6),
            dense_score=dense_score_map.get(cid),
            dense_rank=dense_rank_map.get(cid),
            sparse_score=sparse_score_map.get(cid),
            sparse_rank=sparse_rank_map.get(cid),
            matched_terms=terms_map.get(cid, ()),
        )
        for cid, score in ordered
    ]


def search_hybrid(
    session: Session,
    *,
    query: str,
    embedding_provider: BaseEmbeddingProvider | None = None,
    query_vector: list[float] | None = None,
    expected_dimensions: int | None = None,
    embedding_model: str | None = None,
    top_k: int = 10,
    dense_candidates: int = 25,
    sparse_candidates: int = 25,
    rrf_k: int = 60,
    dense_weight: float = 1.0,
    sparse_weight: float = 1.0,
    bm25_k1: float = 1.5,
    bm25_b: float = 0.75,
    filters: RetrievalFilters | None = None,
) -> RetrievalResponseData:
    """Execute hybrid retrieval with graceful dense-only or sparse-only fallback."""
    start = time.perf_counter()
    dense_res: RetrievalResponseData | None = None
    sparse_res: RetrievalResponseData | None = None
    degraded_reasons: list[str] = []

    try:
        if query_vector is not None and expected_dimensions is not None:
            dense_res = search_dense_by_vector(
                session,
                query=query,
                query_vector=query_vector,
                expected_dimensions=expected_dimensions,
                top_k=dense_candidates,
                filters=filters,
                embedding_model=embedding_model,
            )
        elif embedding_provider is not None:
            configured, reason = embedding_provider.is_configured()
            if not configured:
                degraded_reasons.append(reason or "Dense embedding provider unavailable.")
            else:
                dense_res = search_dense(
                    session,
                    query=query,
                    embedding_provider=embedding_provider,
                    top_k=dense_candidates,
                    filters=filters,
                )
        else:
            degraded_reasons.append("No dense embedding provider configured.")
    except Exception as exc:
        logger.warning("Dense retrieval unavailable; falling back to BM25 sparse: %s", exc)
        degraded_reasons.append(f"Dense retrieval unavailable: {exc}")

    try:
        sparse_res = search_sparse_bm25(
            session,
            query=query,
            top_k=sparse_candidates,
            filters=filters,
            k1=bm25_k1,
            b=bm25_b,
        )
    except Exception as exc:
        logger.warning("Sparse BM25 retrieval failed: %s", exc)
        degraded_reasons.append(f"Sparse BM25 retrieval unavailable: {exc}")

    dense_hits = dense_res.hits if dense_res else []
    sparse_hits = sparse_res.hits if sparse_res else []

    if dense_res is not None and sparse_res is not None:
        mode = "hybrid_rrf"
        hits = fuse_rrf(
            dense_hits=dense_hits,
            sparse_hits=sparse_hits,
            rrf_k=rrf_k,
            top_k=top_k,
            dense_weight=dense_weight,
            sparse_weight=sparse_weight,
        )
        degraded = False
    elif dense_res is not None:
        mode = "dense_only_fallback"
        hits = dense_hits[:top_k]
        degraded = True
    elif sparse_res is not None:
        mode = "sparse_only_fallback"
        hits = sparse_hits[:top_k]
        degraded = True
    else:
        mode = "unavailable"
        hits = []
        degraded = True

    info: dict[str, Any] = {
        "rrf_k": rrf_k,
        "dense_weight": dense_weight,
        "sparse_weight": sparse_weight,
        "dense_candidates_returned": len(dense_hits),
        "sparse_candidates_returned": len(sparse_hits),
        "dense_latency_ms": dense_res.latency_ms if dense_res else 0.0,
        "sparse_latency_ms": sparse_res.latency_ms if sparse_res else 0.0,
        "dense_backend": dense_res.backend_info if dense_res else None,
        "sparse_backend": sparse_res.backend_info if sparse_res else None,
    }
    return RetrievalResponseData(
        query=query,
        mode=mode,
        hits=hits,
        latency_ms=round((time.perf_counter() - start) * 1000, 2),
        degraded=degraded,
        degraded_reason="; ".join(degraded_reasons) if degraded_reasons else None,
        backend_info=info,
    )
