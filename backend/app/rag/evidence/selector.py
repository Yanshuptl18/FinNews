"""Diverse, coverage-aware evidence selection that preserves contradictions."""

from __future__ import annotations

from dataclasses import dataclass

from app.rag.evidence.contradictions import ContradictionCandidate
from app.rag.reranking.reranker import RerankedCandidate


@dataclass(frozen=True)
class SelectedEvidenceItem:
    """Selected evidence item carrying full provenance and ranking explanation."""

    evidence_id: str
    document_id: int
    chunk_id: int
    chunk_index: int
    title: str
    chunk_text: str
    company_ids: tuple[int, ...]
    event_ids: tuple[int, ...]
    publisher: str
    source_name: str
    original_url: str
    published_at: object
    ingested_at: object
    content_type: str
    source_completeness: str
    retrieval_score: float
    dense_score: float | None
    dense_rank: int | None
    sparse_score: float | None
    sparse_rank: int | None
    rerank_score: float
    rerank_components: dict[str, float]
    relevance_explanation: str
    preserves_contradiction: bool = False


def select_evidence(
    *,
    candidates: list[RerankedCandidate],
    evidence_limit: int = 8,
    max_chunks_per_document: int = 2,
    required_company_ids: tuple[int, ...] = (),
    contradictions: list[ContradictionCandidate] | None = None,
) -> list[SelectedEvidenceItem]:
    """Select diverse, non-redundant evidence while retaining contradictory claims."""
    if not candidates or evidence_limit <= 0:
        return []

    chosen: list[RerankedCandidate] = []
    chosen_chunk_ids: set[int] = set()
    chosen_event_ids: set[int] = set()
    doc_counts: dict[int, int] = {}
    publisher_counts: dict[str, int] = {}
    company_counts: dict[int, int] = {}
    contradictory_chunk_ids: set[int] = set()

    for c in contradictions or []:
        if c.label == "potential_contradiction":
            contradictory_chunk_ids.add(c.claim_a_chunk_id)
            contradictory_chunk_ids.add(c.claim_b_chunk_id)

    def try_add(cand: RerankedCandidate, *, enforce_doc_cap: bool = True) -> bool:
        cid = cand.hit.provenance.chunk_id
        did = cand.hit.provenance.document_id
        if cid in chosen_chunk_ids or len(chosen) >= evidence_limit:
            return False
        if enforce_doc_cap and doc_counts.get(did, 0) >= max_chunks_per_document:
            return False
        chosen.append(cand)
        chosen_chunk_ids.add(cid)
        chosen_event_ids.update(cand.context.event_ids)
        doc_counts[did] = doc_counts.get(did, 0) + 1
        pub = cand.hit.provenance.publisher.strip().lower()
        publisher_counts[pub] = publisher_counts.get(pub, 0) + 1
        primary_comp = cand.context.primary_company_id or (
            cand.context.company_ids[0] if cand.context.company_ids else None
        )
        if primary_comp is not None:
            company_counts[primary_comp] = company_counts.get(primary_comp, 0) + 1
        return True

    # Pass 1: Guarantee company coverage for comparison/multi-company queries.
    for req_cid in required_company_ids:
        for cand in candidates:
            if req_cid in cand.context.company_ids and try_add(cand):
                break

    # Pass 2: Preserve contradictory evidence pairs explicitly (never drop dissent).
    if contradictory_chunk_ids:
        for cand in candidates:
            if cand.hit.provenance.chunk_id in contradictory_chunk_ids:
                try_add(cand, enforce_doc_cap=False)

    # Pass 3: Prefer diverse non-syndicated publishers for remaining slots,
    # but never skip an event cluster's sole/unrepresented candidate.
    for cand in candidates:
        if len(chosen) >= evidence_limit:
            break
        pub = cand.hit.provenance.publisher.strip().lower()
        has_unrepresented_event = bool(cand.context.event_ids) and not any(
            eid in chosen_event_ids for eid in cand.context.event_ids
        )
        if publisher_counts.get(pub, 0) == 0 and (
            not cand.context.is_likely_syndicated or has_unrepresented_event
        ):
            try_add(cand)

    # Pass 3b: When multiple distinct companies share the same publisher (e.g., SEC EDGAR
    # filings across AAPL/MSFT/GOOGL/NVDA/AMZN/META) and no explicit company filter was set,
    # pick one filing per distinct issuer before adding duplicate filings for the same issuer.
    if not required_company_ids:
        for cand in candidates:
            if len(chosen) >= evidence_limit:
                break
            primary_comp = cand.context.primary_company_id or (
                cand.context.company_ids[0] if cand.context.company_ids else None
            )
            if (
                primary_comp is not None
                and company_counts.get(primary_comp, 0) == 0
                and not cand.context.is_likely_syndicated
            ):
                try_add(cand)

    # Pass 4: Fill remaining slots by reranked order respecting per-document cap.
    for cand in candidates:
        if len(chosen) >= evidence_limit:
            break
        try_add(cand)

    # Preserve deterministic reranked ordering in the final output.
    chosen.sort(key=lambda c: (-c.rerank_score, c.hit.provenance.chunk_id))
    return [
        SelectedEvidenceItem(
            evidence_id=f"ev-{idx}",
            document_id=cand.hit.provenance.document_id,
            chunk_id=cand.hit.provenance.chunk_id,
            chunk_index=cand.hit.provenance.chunk_index,
            title=cand.hit.provenance.title,
            chunk_text=cand.hit.provenance.chunk_text,
            company_ids=cand.context.company_ids,
            event_ids=cand.context.event_ids,
            publisher=cand.hit.provenance.publisher,
            source_name=cand.hit.provenance.source_name,
            original_url=cand.hit.provenance.original_url,
            published_at=cand.hit.provenance.published_at,
            ingested_at=cand.hit.provenance.ingested_at,
            content_type=cand.hit.provenance.content_type,
            source_completeness=cand.hit.provenance.content_type,
            retrieval_score=cand.hit.score,
            dense_score=cand.hit.dense_score,
            dense_rank=cand.hit.dense_rank,
            sparse_score=cand.hit.sparse_score,
            sparse_rank=cand.hit.sparse_rank,
            rerank_score=cand.rerank_score,
            rerank_components=cand.components,
            relevance_explanation=cand.explanation,
            preserves_contradiction=(cand.hit.provenance.chunk_id in contradictory_chunk_ids),
        )
        for idx, cand in enumerate(chosen, start=1)
    ]
