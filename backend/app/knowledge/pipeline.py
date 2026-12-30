"""Idempotent knowledge-base indexing pipeline (chunk -> cache -> embed -> BM25)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.knowledge.bm25_index import index_chunk_bm25_postings, remove_chunk_bm25_postings
from app.knowledge.chunking import ChunkDraft, chunk_document
from app.knowledge.embeddings.base import BaseEmbeddingProvider, validate_embedding_vector
from app.knowledge.embeddings.exceptions import EmbeddingConfigError, EmbeddingQuotaError
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.knowledge import DocumentChunk, EmbeddingCache

logger = logging.getLogger(__name__)


class KnowledgeIndexLock:
    """Prevents overlapping manual indexing jobs within the same backend process."""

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


global_knowledge_lock = KnowledgeIndexLock()


@dataclass
class KnowledgeBuildStats:
    """Metrics produced by a knowledge-base indexing run."""

    documents_selected: int = 0
    documents_processed: int = 0
    documents_skipped: int = 0
    chunks_created: int = 0
    chunks_updated: int = 0
    cache_hits: int = 0
    embeddings_generated: int = 0
    embeddings_failed: int = 0
    bm25_terms_indexed: int = 0
    dry_run: bool = False
    errors: list[str] = field(default_factory=list)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class KnowledgeBasePipeline:
    """Chunks documents, indexes BM25 postings, caches embeddings, and stores vectors."""

    def __init__(
        self,
        *,
        embedding_provider: BaseEmbeddingProvider | None = None,
        chunking_version: str = "chunk-v1",
        target_tokens: int = 400,
        overlap_tokens: int = 50,
        max_tokens: int = 500,
        embedding_batch_size: int = 16,
    ) -> None:
        self._provider = embedding_provider
        self.chunking_version = chunking_version
        self.target_tokens = target_tokens
        self.overlap_tokens = overlap_tokens
        self.max_tokens = max_tokens
        self.embedding_batch_size = max(1, min(embedding_batch_size, 100))

    def select_documents(
        self,
        session: Session,
        *,
        batch_size: int = 25,
        document_ids: list[int] | None = None,
        retry_failed: bool = False,
        force: bool = False,
    ) -> list[Document]:
        """Select eligible documents requiring chunking or embedding."""
        if document_ids:
            rows = list(
                session.scalars(
                    select(Document)
                    .where(Document.id.in_(document_ids))
                    .order_by(Document.id)
                ).all()
            )
            return rows[:batch_size]

        docs = session.scalars(
            select(Document).order_by(Document.ingested_at.asc(), Document.id.asc())
        ).all()
        if force:
            return list(docs[:batch_size])

        chunk_states: dict[int, set[str]] = {}
        for doc_id, status in session.execute(
            select(DocumentChunk.document_id, DocumentChunk.embedding_status).where(
                DocumentChunk.chunking_version == self.chunking_version
            )
        ).all():
            chunk_states.setdefault(int(doc_id), set()).add(str(status))

        selected: list[Document] = []
        for doc in docs:
            if len(selected) >= batch_size:
                break
            statuses = chunk_states.get(doc.id)
            if not statuses:
                selected.append(doc)
                continue
            if "pending" in statuses:
                selected.append(doc)
                continue
            if retry_failed and "failed" in statuses:
                selected.append(doc)
                continue
        return selected

    def run(
        self,
        session: Session,
        *,
        batch_size: int = 25,
        document_ids: list[int] | None = None,
        retry_failed: bool = False,
        force: bool = False,
        dry_run: bool = False,
        embed: bool = True,
    ) -> KnowledgeBuildStats:
        """Execute chunking, BM25 indexing, cache lookup, and bounded batch embedding."""
        stats = KnowledgeBuildStats(dry_run=dry_run)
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

        if dry_run:
            for doc in docs:
                drafts = chunk_document(
                    doc,
                    chunking_version=self.chunking_version,
                    target_tokens=self.target_tokens,
                    overlap_tokens=self.overlap_tokens,
                    max_tokens=self.max_tokens,
                )
                if not drafts:
                    stats.documents_skipped += 1
                    continue
                stats.chunks_created += len(drafts)
                stats.documents_processed += 1
            return stats

        # Step 1: persist chunks + BM25 postings per document safely.
        chunks_needing_embedding: list[DocumentChunk] = []
        for doc in docs:
            try:
                drafts = chunk_document(
                    doc,
                    chunking_version=self.chunking_version,
                    target_tokens=self.target_tokens,
                    overlap_tokens=self.overlap_tokens,
                    max_tokens=self.max_tokens,
                )
                if not drafts:
                    stats.documents_skipped += 1
                    continue
                persisted = self._upsert_document_chunks(
                    session, doc, drafts, stats, force=force
                )
                session.commit()
                for chunk in persisted:
                    if force or chunk.embedding_status in ("pending", "failed") or (
                        retry_failed and chunk.embedding_status == "failed"
                    ):
                        chunks_needing_embedding.append(chunk)
                stats.documents_processed += 1
            except Exception as exc:
                session.rollback()
                logger.exception("Chunking/BM25 failed for document %s", doc.id)
                stats.errors.append(f"document {doc.id}: {exc}")

        if not embed or not chunks_needing_embedding or self._provider is None:
            return stats

        configured, reason = self._provider.is_configured()
        if not configured:
            stats.errors.append(reason or "Embedding provider is not configured.")
            return stats

        # Step 2: check embedding cache before invoking cloud API.
        self._embed_with_cache(session, chunks_needing_embedding, stats)
        return stats

    def _upsert_document_chunks(
        self,
        session: Session,
        doc: Document,
        drafts: list[ChunkDraft],
        stats: KnowledgeBuildStats,
        *,
        force: bool,
    ) -> list[DocumentChunk]:
        document_id = doc.id
        src_name = session.scalar(select(DataSource.name).where(DataSource.id == doc.source_id))
        existing_rows = {
            row.chunk_index: row
            for row in session.scalars(
                select(DocumentChunk).where(
                    DocumentChunk.document_id == document_id,
                    DocumentChunk.chunking_version == self.chunking_version,
                )
            ).all()
        }
        now = _utc_now()
        persisted: list[DocumentChunk] = []
        valid_indices: set[int] = set()

        for draft in drafts:
            valid_indices.add(draft.chunk_index)
            existing = existing_rows.get(draft.chunk_index)
            if existing is None:
                chunk = DocumentChunk(
                    document_id=document_id,
                    chunk_index=draft.chunk_index,
                    chunking_version=draft.chunking_version,
                    chunk_text=draft.chunk_text,
                    chunk_hash=draft.chunk_hash,
                    token_count=draft.token_count,
                    character_count=draft.character_count,
                    content_type=draft.content_type,
                    content_start_offset=draft.content_start_offset,
                    content_end_offset=draft.content_end_offset,
                    embedding_status="pending",
                    created_at=now,
                    updated_at=now,
                )
                session.add(chunk)
                session.flush()
                stats.bm25_terms_indexed += index_chunk_bm25_postings(
                    session,
                    chunk_id=chunk.id,
                    chunk_text=chunk.chunk_text,
                    publisher=doc.publisher,
                    source_name=src_name,
                    published_at=doc.published_at,
                )
                stats.chunks_created += 1
                persisted.append(chunk)
            else:
                changed = (
                    existing.chunk_hash != draft.chunk_hash
                    or existing.content_type != draft.content_type
                    or force
                )
                if changed:
                    existing.chunk_text = draft.chunk_text
                    existing.chunk_hash = draft.chunk_hash
                    existing.token_count = draft.token_count
                    existing.character_count = draft.character_count
                    existing.content_type = draft.content_type
                    existing.content_start_offset = draft.content_start_offset
                    existing.content_end_offset = draft.content_end_offset
                    if force or existing.embedding is None:
                        existing.embedding_status = "pending"
                        existing.embedding_error = None
                    existing.updated_at = now
                    session.flush()
                    stats.bm25_terms_indexed += index_chunk_bm25_postings(
                        session,
                        chunk_id=existing.id,
                        chunk_text=existing.chunk_text,
                        publisher=doc.publisher,
                        source_name=src_name,
                        published_at=doc.published_at,
                    )
                    stats.chunks_updated += 1
                persisted.append(existing)

        # Clean up stale trailing chunks if a document shrank on reprocessing.
        for idx, old_chunk in existing_rows.items():
            if idx not in valid_indices:
                remove_chunk_bm25_postings(session, old_chunk.id)
                session.delete(old_chunk)

        return persisted

    def _embed_with_cache(
        self,
        session: Session,
        chunks: list[DocumentChunk],
        stats: KnowledgeBuildStats,
    ) -> None:
        assert self._provider is not None
        provider = self._provider
        model = provider.model_name
        dims = provider.dimensions
        now = _utc_now()

        hashes = list({c.chunk_hash for c in chunks})
        cached_rows = {
            row.content_hash: row
            for row in session.scalars(
                select(EmbeddingCache).where(
                    EmbeddingCache.content_hash.in_(hashes),
                    EmbeddingCache.embedding_model == model,
                    EmbeddingCache.dimensions == dims,
                )
            ).all()
        }

        uncached: list[DocumentChunk] = []
        for chunk in chunks:
            cache_hit = cached_rows.get(chunk.chunk_hash)
            if cache_hit is not None:
                chunk.embedding = validate_embedding_vector(
                    cache_hit.embedding, expected_dimensions=dims, normalize_l2=True
                )
                chunk.embedding_model = model
                chunk.embedding_dimensions = dims
                chunk.embedding_status = "completed"
                chunk.embedding_error = None
                chunk.updated_at = now
                cache_hit.last_used_at = now
                stats.cache_hits += 1
            else:
                uncached.append(chunk)
        session.commit()

        # Process uncached chunks in bounded batches so partial failures preserve prior successes.
        for start in range(0, len(uncached), self.embedding_batch_size):
            batch = uncached[start : start + self.embedding_batch_size]
            try:
                vectors = provider.embed_batch([c.chunk_text for c in batch])
                if len(vectors) != len(batch):
                    raise ValueError("Provider returned mismatched vector count.")
                seen_new_hashes: set[str] = set()
                for chunk, raw_vec in zip(batch, vectors, strict=True):
                    vec = validate_embedding_vector(
                        raw_vec, expected_dimensions=dims, normalize_l2=True
                    )
                    chunk.embedding = vec
                    chunk.embedding_model = model
                    chunk.embedding_dimensions = dims
                    chunk.embedding_status = "completed"
                    chunk.embedding_error = None
                    chunk.updated_at = _utc_now()
                    stats.embeddings_generated += 1

                    if (
                        chunk.chunk_hash not in cached_rows
                        and chunk.chunk_hash not in seen_new_hashes
                    ):
                        session.add(
                            EmbeddingCache(
                                content_hash=chunk.chunk_hash,
                                embedding_model=model,
                                dimensions=dims,
                                embedding=vec,
                                created_at=_utc_now(),
                                last_used_at=_utc_now(),
                            )
                        )
                        seen_new_hashes.add(chunk.chunk_hash)
                session.commit()
            except (EmbeddingQuotaError, EmbeddingConfigError) as exc:
                session.rollback()
                msg = str(exc)
                for chunk in batch:
                    chunk.embedding_status = "failed"
                    chunk.embedding_error = msg[:1000]
                    chunk.updated_at = _utc_now()
                    stats.embeddings_failed += 1
                session.commit()
                stats.errors.append(msg)
                # Stop immediately on quota/config exhaustion — never hammer a throttled API.
                break
            except Exception as exc:
                session.rollback()
                msg = str(exc)
                for chunk in batch:
                    chunk.embedding_status = "failed"
                    chunk.embedding_error = msg[:1000]
                    chunk.updated_at = _utc_now()
                    stats.embeddings_failed += 1
                session.commit()
                stats.errors.append(msg)
