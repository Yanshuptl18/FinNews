"""Zero-LLM, zero-embedding BM25 alias reindexer for existing DocumentChunk rows.

Rebuilds only `bm25_terms` and `bm25_postings` using derived ISO-date and regulator
alias tokens. NEVER modifies `document_chunks.chunk_text`, offsets, or embeddings.

Usage (from backend/):
    python -m app.jobs.reindex_bm25 --execute
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

from sqlalchemy import select

from app.db.session import dispose_engine, get_session_factory
from app.knowledge.bm25_index import index_chunk_bm25_postings
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.knowledge import DocumentChunk


def reindex_bm25_aliases(*, dry_run: bool = True) -> dict[str, int | bool]:
    session = get_session_factory()()
    try:
        rows = session.execute(
            select(DocumentChunk, Document, DataSource.name)
            .join(Document, DocumentChunk.document_id == Document.id)
            .join(DataSource, Document.source_id == DataSource.id)
            .order_by(DocumentChunk.id)
        ).all()
        chunks_processed = 0
        postings_indexed = 0
        for chunk, doc, source_name in rows:
            chunks_processed += 1
            if not dry_run:
                postings_indexed += index_chunk_bm25_postings(
                    session,
                    chunk_id=chunk.id,
                    chunk_text=chunk.chunk_text,
                    publisher=doc.publisher,
                    source_name=source_name,
                    published_at=doc.published_at,
                )
        if not dry_run:
            session.commit()
        return {
            "dry_run": dry_run,
            "chunks_processed": chunks_processed,
            "postings_indexed": postings_indexed,
        }
    finally:
        session.close()
        dispose_engine()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.reindex_bm25")
    parser.add_argument("--execute", action="store_true", help="Commit rebuilt BM25 postings.")
    args = parser.parse_args(argv)
    result = reindex_bm25_aliases(dry_run=not args.execute)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
