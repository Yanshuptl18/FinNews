"""Idempotent Phase 3 financial intelligence processing pipeline."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ingestion.deduplication import compute_similarity_fingerprint
from app.intelligence.clustering import (
    DeterministicEventClusterer,
    EventClusteringStrategy,
    attach_document_to_event,
)
from app.intelligence.entities import CompanyEntityIndex, extract_and_resolve_entities
from app.intelligence.events import detect_events
from app.intelligence.sentiment import (
    SentimentAnalyzer,
    build_sentiment_analyzer,
    extract_company_context,
)
from app.intelligence.summarizer import build_extractive_summary
from app.models.document import Document
from app.models.intelligence import (
    DocumentEntity,
    DocumentProcessingState,
    Event,
    EventDocument,
    SentimentResult,
)

logger = logging.getLogger(__name__)


class ProcessingLock:
    """Prevents overlapping manual intelligence processing requests in one process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active = False

    def is_running(self) -> bool:
        with self._lock:
            return self._active

    @contextmanager
    def try_acquire(self) -> Iterator[bool]:
        with self._lock:
            if self._active:
                acquired = False
            else:
                self._active = True
                acquired = True
        try:
            yield acquired
        finally:
            if acquired:
                with self._lock:
                    self._active = False


global_processing_lock = ProcessingLock()


@dataclass
class PipelineRunStats:
    """Execution statistics returned from a processing batch."""

    documents_selected: int = 0
    documents_processed: int = 0
    documents_skipped: int = 0
    documents_failed: int = 0
    entities_saved: int = 0
    events_created: int = 0
    events_clustered: int = 0
    sentiments_saved: int = 0
    errors: list[str] = field(default_factory=list)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _extract_permitted_body(doc: Document) -> str:
    if doc.content_completeness == "permitted_full_text" and doc.permitted_content:
        return doc.permitted_content
    snippet = " ".join((doc.snippet or "").split()).strip()
    description = " ".join((doc.description or "").split()).strip()
    if snippet and description:
        s_norm = snippet.lower().rstrip(".…!?,; ")
        d_norm = description.lower().rstrip(".…!?,; ")
        if s_norm == d_norm or d_norm in s_norm:
            return snippet
        if s_norm in d_norm:
            return description
        # Handle truncated RSS descriptions sharing the same lead prefix.
        min_prefix = min(40, len(s_norm), len(d_norm))
        if min_prefix >= 25 and s_norm[:min_prefix] == d_norm[:min_prefix]:
            return snippet if len(snippet) >= len(description) else description
        return f"{snippet} {description}"
    return snippet or description


class IntelligencePipeline:
    """Transforms Phase 2 documents into entities, events, sentiment, and summaries."""

    def __init__(
        self,
        *,
        processing_version: str = "phase3-v1",
        sentiment_analyzer: SentimentAnalyzer | None = None,
        clusterer: EventClusteringStrategy | None = None,
        cluster_window_hours: int = 72,
        cluster_similarity_threshold: float = 0.35,
    ) -> None:
        self.processing_version = processing_version
        self.sentiment_analyzer = sentiment_analyzer or build_sentiment_analyzer("lexicon")
        self.clusterer = clusterer or DeterministicEventClusterer(
            window_hours=cluster_window_hours,
            similarity_threshold=cluster_similarity_threshold,
        )

    def select_documents(
        self,
        session: Session,
        *,
        batch_size: int = 25,
        document_ids: list[int] | None = None,
        retry_failed: bool = False,
        force: bool = False,
    ) -> list[Document]:
        """Select eligible documents needing intelligence processing."""
        if document_ids:
            docs = list(
                session.scalars(
                    select(Document)
                    .where(Document.id.in_(document_ids))
                    .order_by(Document.id)
                ).all()
            )
            return docs[:batch_size]

        all_docs = session.scalars(
            select(Document).order_by(Document.ingested_at.asc(), Document.id.asc())
        ).all()
        states = {
            state.document_id: state
            for state in session.scalars(select(DocumentProcessingState)).all()
        }

        selected: list[Document] = []
        for doc in all_docs:
            if len(selected) >= batch_size:
                break
            state = states.get(doc.id)
            if state is None:
                selected.append(doc)
                continue
            if force:
                selected.append(doc)
                continue
            if state.status == "failed" and retry_failed:
                selected.append(doc)
                continue
            if (
                state.content_hash != doc.content_hash
                or state.processing_version != self.processing_version
            ):
                selected.append(doc)

        return selected

    def process_batch(
        self,
        session: Session,
        *,
        batch_size: int = 25,
        document_ids: list[int] | None = None,
        retry_failed: bool = False,
        force: bool = False,
    ) -> PipelineRunStats:
        """Process a bounded batch of documents with per-document fault isolation."""
        stats = PipelineRunStats()
        docs = self.select_documents(
            session,
            batch_size=batch_size,
            document_ids=document_ids,
            retry_failed=retry_failed,
            force=force,
        )
        stats.documents_selected = len(docs)
        if not docs:
            return stats

        entity_index = CompanyEntityIndex(session)
        for doc in docs:
            try:
                self._process_single_document(session, doc, entity_index, stats, force=force)
                session.commit()
            except Exception as exc:
                session.rollback()
                logger.exception("Failed processing document %s", doc.id)
                self._record_failure(session, doc, str(exc))
                stats.documents_failed += 1
                stats.errors.append(f"document {doc.id}: {exc}")

        return stats

    def _process_single_document(
        self,
        session: Session,
        doc: Document,
        entity_index: CompanyEntityIndex,
        stats: PipelineRunStats,
        *,
        force: bool,
    ) -> None:
        state = session.scalar(
            select(DocumentProcessingState).where(DocumentProcessingState.document_id == doc.id)
        )
        if (
            not force
            and state is not None
            and state.status in ("completed", "skipped")
            and state.content_hash == doc.content_hash
            and state.processing_version == self.processing_version
        ):
            stats.documents_skipped += 1
            return

        now = _utc_now()
        if state is None:
            state = DocumentProcessingState(
                document_id=doc.id,
                content_hash=doc.content_hash,
                processing_version=self.processing_version,
                status="pending",
                attempt_count=0,
            )
            session.add(state)

        state.attempt_count += 1
        state.content_hash = doc.content_hash
        state.processing_version = self.processing_version

        body = _extract_permitted_body(doc)
        if not doc.title.strip() and not body.strip():
            state.status = "skipped"
            state.error_message = "No analyzable text available."
            state.processed_at = now
            stats.documents_skipped += 1
            return

        # Re-processing clears stale derived rows for this document (never deletes Events
        # shared by other documents).
        session.execute(delete(DocumentEntity).where(DocumentEntity.document_id == doc.id))
        session.execute(delete(SentimentResult).where(SentimentResult.document_id == doc.id))
        session.execute(delete(EventDocument).where(EventDocument.document_id == doc.id))
        session.flush()

        # 1. Entity extraction and ambiguity-aware resolution.
        entities = extract_and_resolve_entities(
            title=doc.title,
            body=body,
            index=entity_index,
            metadata=doc.extra_metadata,
        )
        primary_company_id: int | None = None
        for ent in entities:
            session.add(
                DocumentEntity(
                    document_id=doc.id,
                    company_id=ent.company_id,
                    entity_text=ent.entity_text,
                    entity_type=ent.entity_type,
                    extraction_method=ent.extraction_method,
                    confidence=ent.confidence,
                    relevance_score=ent.relevance_score,
                    is_primary_company=ent.is_primary_company,
                    resolution_status=ent.resolution_status,
                )
            )
            stats.entities_saved += 1
            if ent.is_primary_company and ent.company_id is not None:
                primary_company_id = ent.company_id

        # 2. Financial event detection + clustering.
        reported_at = doc.published_at or doc.ingested_at or now
        raw_fp = doc.extra_metadata.get("similarity_fingerprint")
        if isinstance(raw_fp, list):
            shingle_fp = [str(item) for item in raw_fp]
        else:
            shingle_fp = compute_similarity_fingerprint(f"{doc.title} {body}")

        detected_events = detect_events(
            title=doc.title,
            body=body,
            published_at=doc.published_at,
            has_primary_company=(primary_company_id is not None),
            document_type=doc.document_type,
        )
        for candidate in detected_events:
            match = self.clusterer.find_match(
                session,
                candidate,
                primary_company_id=primary_company_id,
                reported_at=reported_at,
                shingle_fingerprint=shingle_fp,
            )
            if match is not None:
                attached = attach_document_to_event(
                    session,
                    event=match.event,
                    document_id=doc.id,
                    relationship_type=match.relationship_type,
                    relevance_score=match.similarity,
                    reported_at=reported_at,
                    shingle_fingerprint=shingle_fp,
                )
                if attached:
                    stats.events_clustered += 1
            else:
                new_event = Event(
                    event_type=candidate.event_type,
                    title=candidate.title,
                    description=candidate.description,
                    primary_company_id=primary_company_id,
                    event_date=candidate.event_date,
                    first_reported_at=reported_at,
                    last_updated_at=reported_at,
                    confidence=candidate.confidence,
                    importance_score=candidate.importance_score,
                    status="active",
                    extra_metadata={
                        "matched_evidence": list(candidate.matched_evidence),
                        "similarity_fingerprint": shingle_fp,
                    },
                )
                session.add(new_event)
                session.flush()
                session.add(
                    EventDocument(
                        event_id=new_event.id,
                        document_id=doc.id,
                        relationship_type="primary_report",
                        relevance_score=candidate.confidence,
                    )
                )
                stats.events_created += 1

        # 3. Document-level and company-specific sentiment analysis.
        full_for_sentiment = f"{doc.title}. {body}".strip()
        doc_sentiment = self.sentiment_analyzer.analyze(full_for_sentiment)
        session.add(
            SentimentResult(
                document_id=doc.id,
                company_id=None,
                sentiment_label=doc_sentiment.sentiment_label,
                positive_score=doc_sentiment.positive_score,
                negative_score=doc_sentiment.negative_score,
                neutral_score=doc_sentiment.neutral_score,
                confidence=doc_sentiment.confidence,
                analysis_method=doc_sentiment.analysis_method,
                model_version=doc_sentiment.model_version,
                analyzed_at=now,
            )
        )
        stats.sentiments_saved += 1

        seen_company_ids: set[int] = set()
        for ent in entities:
            if (
                ent.resolution_status != "resolved"
                or ent.company_id is None
                or ent.company_id in seen_company_ids
            ):
                continue
            seen_company_ids.add(ent.company_id)
            company = entity_index.companies_by_id.get(ent.company_id)
            terms = [ent.entity_text]
            if company is not None:
                terms.append(company.canonical_name)
                if company.primary_ticker:
                    terms.append(company.primary_ticker)
            context = extract_company_context(full_for_sentiment, terms)
            comp_sentiment = self.sentiment_analyzer.analyze(context)
            session.add(
                SentimentResult(
                    document_id=doc.id,
                    company_id=ent.company_id,
                    sentiment_label=comp_sentiment.sentiment_label,
                    positive_score=comp_sentiment.positive_score,
                    negative_score=comp_sentiment.negative_score,
                    neutral_score=comp_sentiment.neutral_score,
                    confidence=comp_sentiment.confidence,
                    analysis_method=comp_sentiment.analysis_method,
                    model_version=comp_sentiment.model_version,
                    analyzed_at=now,
                )
            )
            stats.sentiments_saved += 1

        # 4. Evidence-preserving extractive summary.
        summary = build_extractive_summary(
            document_id=doc.id,
            title=doc.title,
            snippet=doc.snippet,
            description=doc.description,
            permitted_content=doc.permitted_content,
            content_completeness=doc.content_completeness,
            processing_version=self.processing_version,
        )
        state.summary_text = summary.summary_text
        state.summary_type = summary.summary_type
        state.summary_completeness = summary.content_completeness
        state.status = "completed"
        state.error_message = None
        state.processed_at = now
        stats.documents_processed += 1

    def _record_failure(self, session: Session, doc: Document, error_message: str) -> None:
        state = session.scalar(
            select(DocumentProcessingState).where(DocumentProcessingState.document_id == doc.id)
        )
        if state is None:
            state = DocumentProcessingState(
                document_id=doc.id,
                content_hash=doc.content_hash,
                processing_version=self.processing_version,
                attempt_count=1,
            )
            session.add(state)
        else:
            state.attempt_count += 1
        state.status = "failed"
        state.error_message = error_message[:2000]
        state.processed_at = _utc_now()
        session.commit()
