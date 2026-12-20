"""Standalone CLI runner for Phase 4 knowledge-base chunking, BM25, and embeddings.

Usage (from backend/ with .venv active):
    python -m app.jobs.build_knowledge_base --batch-size 25 --dry-run
    python -m app.jobs.build_knowledge_base --batch-size 25 --retry-failed --json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import dispose_engine, get_session_factory
from app.knowledge.embeddings.factory import build_embedding_provider
from app.knowledge.pipeline import KnowledgeBasePipeline

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.jobs.build_knowledge_base",
        description="Build document chunks, BM25 postings, and cached cloud embeddings.",
    )
    parser.add_argument("--batch-size", type=int, default=25, help="Max documents to process.")
    parser.add_argument(
        "--document-id",
        action="append",
        type=int,
        dest="document_ids",
        default=None,
        help="Target specific document ID (repeatable).",
    )
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="Retry chunks whose previous embedding failed.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-chunking and re-embedding even if unchanged.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute chunks without writing to database or calling embedding API.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Print execution summary as JSON.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level, json_format=args.json_output or settings.is_production)

    provider = build_embedding_provider(settings)
    session = get_session_factory()()
    try:
        pipeline = KnowledgeBasePipeline(
            embedding_provider=provider,
            chunking_version=settings.chunking_version,
            target_tokens=settings.chunk_target_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
            max_tokens=settings.chunk_max_tokens,
            embedding_batch_size=settings.embedding_batch_size,
        )
        stats = pipeline.run(
            session,
            batch_size=max(1, min(args.batch_size, 200)),
            document_ids=args.document_ids,
            retry_failed=args.retry_failed,
            force=args.force,
            dry_run=args.dry_run,
            embed=(not args.dry_run),
        )
    except Exception as exc:
        logger.exception("Knowledge-base build failed: %s", exc)
        return 1
    finally:
        provider.close()
        session.close()
        dispose_engine()

    payload = {
        "dry_run": stats.dry_run,
        "chunking_version": settings.chunking_version,
        "embedding_model": settings.embedding_model,
        "embedding_dimensions": settings.embedding_dimensions,
        "documents_selected": stats.documents_selected,
        "documents_processed": stats.documents_processed,
        "documents_skipped": stats.documents_skipped,
        "chunks_created": stats.chunks_created,
        "chunks_updated": stats.chunks_updated,
        "cache_hits": stats.cache_hits,
        "embeddings_generated": stats.embeddings_generated,
        "embeddings_failed": stats.embeddings_failed,
        "bm25_terms_indexed": stats.bm25_terms_indexed,
        "errors": stats.errors,
    }
    if args.json_output:
        print(json.dumps(payload, indent=2))
    else:
        print("FinNews Knowledge Base Build Summary")
        print("-" * 72)
        for key, value in payload.items():
            if key != "errors":
                print(f"{key}: {value}")
        for err in stats.errors:
            print(f"  error: {err}")

    if stats.embeddings_failed > 0 and stats.embeddings_generated == 0 and stats.cache_hits == 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
