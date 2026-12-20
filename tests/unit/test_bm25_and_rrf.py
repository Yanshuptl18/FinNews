"""Mathematical unit tests for genuine Okapi BM25 scoring and RRF fusion."""

from datetime import UTC, datetime

from app.knowledge.retrieval.hybrid import fuse_rrf
from app.knowledge.retrieval.schemas import ChunkProvenance, RankedChunkHit
from app.knowledge.retrieval.sparse import compute_bm25_term_score


def _prov(chunk_id: int) -> ChunkProvenance:
    now = datetime(2026, 12, 20, tzinfo=UTC)
    return ChunkProvenance(
        chunk_id=chunk_id,
        document_id=chunk_id,
        chunk_index=0,
        chunking_version="chunk-v1",
        chunk_text=f"chunk {chunk_id}",
        content_type="snippet_only",
        content_start_offset=0,
        content_end_offset=8,
        title=f"Title {chunk_id}",
        publisher="Pub",
        source_name="rss",
        original_url=f"https://example.com/{chunk_id}",
        published_at=now,
        ingested_at=now,
    )


def test_bm25_term_frequency_idf_and_length_normalization() -> None:
    # Higher term frequency yields strictly higher score (with diminishing returns).
    tf1 = compute_bm25_term_score(
        term_freq=1, doc_freq=5, doc_length=50, total_docs=100, avg_doc_length=50.0
    )
    tf3 = compute_bm25_term_score(
        term_freq=3, doc_freq=5, doc_length=50, total_docs=100, avg_doc_length=50.0
    )
    tf6 = compute_bm25_term_score(
        term_freq=6, doc_freq=5, doc_length=50, total_docs=100, avg_doc_length=50.0
    )
    assert 0 < tf1 < tf3 < tf6
    # Diminishing returns: gain from 1->3 exceeds gain from 3->6.
    assert (tf3 - tf1) > (tf6 - tf3)

    # Rarer term (lower doc_freq) gets higher IDF weight.
    rare = compute_bm25_term_score(
        term_freq=2, doc_freq=2, doc_length=50, total_docs=100, avg_doc_length=50.0
    )
    common = compute_bm25_term_score(
        term_freq=2, doc_freq=40, doc_length=50, total_docs=100, avg_doc_length=50.0
    )
    assert rare > common

    # Shorter document gets higher score than longer document with same TF.
    short_doc = compute_bm25_term_score(
        term_freq=2, doc_freq=5, doc_length=25, total_docs=100, avg_doc_length=50.0
    )
    long_doc = compute_bm25_term_score(
        term_freq=2, doc_freq=5, doc_length=150, total_docs=100, avg_doc_length=50.0
    )
    assert short_doc > long_doc


def test_fuse_rrf_formula_deduplication_and_component_preservation() -> None:
    dense = [
        RankedChunkHit(provenance=_prov(1), score=0.95, dense_score=0.95, dense_rank=1),
        RankedChunkHit(provenance=_prov(2), score=0.80, dense_score=0.80, dense_rank=2),
    ]
    sparse = [
        RankedChunkHit(
            provenance=_prov(2), score=4.2, sparse_score=4.2, sparse_rank=1, matched_terms=("fed",)
        ),
        RankedChunkHit(
            provenance=_prov(3), score=2.1, sparse_score=2.1, sparse_rank=2, matched_terms=("rate",)
        ),
    ]
    fused = fuse_rrf(dense_hits=dense, sparse_hits=sparse, rrf_k=60, top_k=5)
    # Chunk 2 appears in BOTH lists -> highest RRF score: 1/62 + 1/61
    assert [hit.provenance.chunk_id for hit in fused] == [2, 1, 3]
    expected_c2 = round((1.0 / 62.0) + (1.0 / 61.0), 6)
    assert fused[0].score == expected_c2
    assert fused[0].dense_rank == 2
    assert fused[0].sparse_rank == 1
    assert fused[0].dense_score == 0.80
    assert fused[0].sparse_score == 4.2
    # Chunk 1 missing from sparse -> sparse_score MUST stay None (never fabricated).
    assert fused[1].sparse_score is None
    assert fused[1].sparse_rank is None
    # Chunk 3 missing from dense -> dense_score MUST stay None.
    assert fused[2].dense_score is None
    assert fused[2].dense_rank is None
