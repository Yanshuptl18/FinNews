"""Unified incremental FinNews data & intelligence pipeline runner.

Chains existing services in order without duplicating business logic:
  1. Ingestion (RSS, SEC EDGAR, World Bank, FRED if configured, GDELT — fault-isolated)
  2. Optional SEC company identifier seeding + incremental intelligence processing
  3. Incremental knowledge-base chunking, BM25 indexing, and cached Gemini embeddings
  4. Lightweight read-only retrieval readiness verification (zero Gemini generation tokens)

Usage (from backend/ or with PYTHONPATH=backend):
    python -m app.jobs.run_pipeline --source all --max-records 10 --dry-run --json
    python -m app.jobs.run_pipeline --source rss,sec_edgar --max-records 10 --embed --json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.session import dispose_engine, get_session_factory
from app.ingestion.registry import ProviderRegistry, build_default_registry
from app.ingestion.scheduler import global_ingestion_lock
from app.ingestion.schemas import FetchRequest, IngestionRunResult
from app.ingestion.service import IngestionService, serialize_run_result
from app.intelligence.companies import SecCompanyTickerLoader, upsert_company_records
from app.intelligence.pipeline import IntelligencePipeline, global_processing_lock
from app.intelligence.sentiment import build_sentiment_analyzer
from app.knowledge.embeddings.factory import build_embedding_provider
from app.knowledge.pipeline import KnowledgeBasePipeline, global_knowledge_lock
from app.knowledge.retrieval.sparse import search_sparse_bm25
from app.models.document import Document
from app.models.intelligence import DocumentProcessingState
from app.models.knowledge import Bm25Posting, Bm25Term, DocumentChunk, EmbeddingCache

logger = logging.getLogger(__name__)


def parse_source_list(raw: str) -> list[str]:
    """Parse a comma-separated provider selector (preserving 'all')."""
    tokens = [item.strip().lower() for item in raw.split(",") if item.strip()]
    if not tokens or "all" in tokens:
        return ["all"]
    return list(dict.fromkeys(tokens))


def _verify_retrieval_readiness(session: Session) -> dict[str, Any]:
    """Run lightweight read-only checks confirming DB & BM25 readiness (0 LLM tokens)."""
    docs_total = session.scalar(select(func.count(Document.id))) or 0
    chunks_total = session.scalar(select(func.count(DocumentChunk.id))) or 0
    chunks_embedded = (
        session.scalar(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.embedding_status == "completed"
            )
        )
        or 0
    )
    chunks_failed = (
        session.scalar(
            select(func.count(DocumentChunk.id)).where(DocumentChunk.embedding_status == "failed")
        )
        or 0
    )
    bm25_terms = session.scalar(select(func.count(Bm25Term.term))) or 0
    bm25_postings = session.scalar(select(func.count(Bm25Posting.chunk_id))) or 0
    cache_entries = session.scalar(select(func.count(EmbeddingCache.id))) or 0
    docs_processed = (
        session.scalar(
            select(func.count(DocumentProcessingState.id)).where(
                DocumentProcessingState.status == "completed"
            )
        )
        or 0
    )

    bm25_probe_ok = True
    bm25_probe_error: str | None = None
    try:
        search_sparse_bm25(session, query="financial", top_k=1)
    except Exception as exc:
        bm25_probe_ok = False
        bm25_probe_error = str(exc)

    return {
        "documents_total": docs_total,
        "documents_processed": docs_processed,
        "documents_awaiting_processing": max(0, docs_total - docs_processed),
        "chunks_total": chunks_total,
        "chunks_embedded": chunks_embedded,
        "chunks_failed": chunks_failed,
        "chunks_awaiting_embedding": max(0, chunks_total - chunks_embedded - chunks_failed),
        "embedding_cache_entries": cache_entries,
        "bm25_unique_terms": bm25_terms,
        "bm25_postings_total": bm25_postings,
        "bm25_probe_ok": bm25_probe_ok,
        "bm25_probe_error": bm25_probe_error,
    }


def run_incremental_pipeline(
    *,
    settings: Settings,
    registry: ProviderRegistry,
    session: Session | None,
    source_spec: str = "all",
    max_records: int = 10,
    dry_run: bool = False,
    run_processing: bool = True,
    run_indexing: bool = True,
    embed: bool = False,
    seed_sec_ciks: bool = False,
    batch_size: int = 25,
    retry_failed: bool = False,
) -> dict[str, Any]:
    """Execute bounded, fault-isolated incremental pipeline stages."""
    started = time.perf_counter()
    bounded_max = max(1, min(max_records, 250))
    bounded_batch = max(1, min(batch_size, 200))
    sources = parse_source_list(source_spec)
    request = FetchRequest(max_records=bounded_max)

    ingestion_results: list[IngestionRunResult] = []
    stage_errors: list[str] = []

    # Stage 1 — Fault-isolated incremental ingestion (guarded against overlap).
    with global_ingestion_lock.try_acquire() as acquired:
        if not acquired:
            raise RuntimeError("An ingestion run is already active in this process.")
        ingest_service = IngestionService(session=None if dry_run else session, registry=registry)
        for name in sources:
            try:
                ingestion_results.extend(
                    ingest_service.run_all(request, provider_name=name, dry_run=dry_run)
                )
            except ValueError as exc:
                stage_errors.append(f"ingestion({name}): {exc}")

    processing_summary: dict[str, Any] | None = None
    ticker_summary: dict[str, int] | None = None
    knowledge_summary: dict[str, Any] | None = None
    readiness: dict[str, Any] | None = None

    if not dry_run and session is not None:
        # Stage 2 — Optional targeted SEC seeding + incremental intelligence processing.
        if run_processing:
            if seed_sec_ciks and settings.sec_edgar_cik_list:
                loader = SecCompanyTickerLoader(
                    user_agent=settings.sec_edgar_user_agent,
                    cache_path=settings.sec_tickers_cache_path,
                    cache_ttl_hours=settings.sec_tickers_cache_ttl_hours,
                    timeout_seconds=settings.ingestion_timeout_seconds,
                )
                try:
                    records = loader.load(
                        max_records=len(settings.sec_edgar_cik_list),
                        target_ciks=set(settings.sec_edgar_cik_list),
                    )
                    ins, upd, idents = upsert_company_records(session, records)
                    ticker_summary = {
                        "loaded": len(records),
                        "companies_inserted": ins,
                        "companies_updated": upd,
                        "identifiers_inserted": idents,
                    }
                except Exception as exc:
                    logger.warning("SEC ticker seeding skipped after error: %s", exc)
                    stage_errors.append(f"sec_ticker_seed: {exc}")
                finally:
                    loader.close()

            with global_processing_lock.try_acquire() as proc_acquired:
                if not proc_acquired:
                    stage_errors.append("intelligence_processing: lock busy, skipped.")
                else:
                    intel = IntelligencePipeline(
                        processing_version=settings.intelligence_processing_version,
                        sentiment_analyzer=build_sentiment_analyzer(settings.sentiment_backend),
                        cluster_window_hours=settings.event_cluster_window_hours,
                        cluster_similarity_threshold=settings.event_cluster_similarity_threshold,
                    )
                    p_stats = intel.process_batch(
                        session,
                        batch_size=bounded_batch,
                        retry_failed=retry_failed,
                        force=False,
                    )
                    processing_summary = {
                        "processing_version": settings.intelligence_processing_version,
                        "documents_selected": p_stats.documents_selected,
                        "documents_processed": p_stats.documents_processed,
                        "documents_skipped": p_stats.documents_skipped,
                        "documents_failed": p_stats.documents_failed,
                        "entities_saved": p_stats.entities_saved,
                        "events_created": p_stats.events_created,
                        "events_clustered": p_stats.events_clustered,
                        "sentiments_saved": p_stats.sentiments_saved,
                        "errors": p_stats.errors,
                    }
                    stage_errors.extend(p_stats.errors)

        # Stage 3 — Incremental chunking, BM25 indexing, and optional cached Gemini embeddings.
        if run_indexing:
            with global_knowledge_lock.try_acquire() as kb_acquired:
                if not kb_acquired:
                    stage_errors.append("knowledge_indexing: lock busy, skipped.")
                else:
                    emb_provider = build_embedding_provider(settings)
                    try:
                        emb_configured, emb_reason = emb_provider.health_check()
                        should_embed = bool(embed and emb_configured)
                        if embed and not emb_configured:
                            logger.warning(
                                "Skipping embeddings: %s", emb_reason or "provider unconfigured"
                            )
                        kb_pipeline = KnowledgeBasePipeline(
                            embedding_provider=emb_provider if should_embed else None,
                            chunking_version=settings.chunking_version,
                            target_tokens=settings.chunk_target_tokens,
                            overlap_tokens=settings.chunk_overlap_tokens,
                            max_tokens=settings.chunk_max_tokens,
                            embedding_batch_size=settings.embedding_batch_size,
                        )
                        k_stats = kb_pipeline.run(
                            session,
                            batch_size=bounded_batch,
                            retry_failed=retry_failed,
                            force=False,
                            dry_run=False,
                            embed=should_embed,
                        )
                        knowledge_summary = {
                            "chunking_version": settings.chunking_version,
                            "embedding_requested": embed,
                            "embedding_executed": should_embed,
                            "embedding_note": None if should_embed else emb_reason,
                            "documents_selected": k_stats.documents_selected,
                            "documents_processed": k_stats.documents_processed,
                            "documents_skipped": k_stats.documents_skipped,
                            "chunks_created": k_stats.chunks_created,
                            "chunks_updated": k_stats.chunks_updated,
                            "cache_hits": k_stats.cache_hits,
                            "embeddings_generated": k_stats.embeddings_generated,
                            "embeddings_failed": k_stats.embeddings_failed,
                            "bm25_terms_indexed": k_stats.bm25_terms_indexed,
                            "errors": k_stats.errors,
                        }
                        stage_errors.extend(k_stats.errors)
                    finally:
                        emb_provider.close()

        # Stage 4 — Lightweight read-only retrieval readiness verification.
        readiness = _verify_retrieval_readiness(session)

    any_ing_ok = any(r.status in ("completed", "partially_completed") for r in ingestion_results)
    any_ing_fail = any(r.status == "failed" for r in ingestion_results)
    overall_status = (
        "failed"
        if (ingestion_results and any_ing_fail and not any_ing_ok)
        else ("partially_completed" if (any_ing_fail or stage_errors) else "completed")
    )

    return {
        "status": overall_status,
        "dry_run": dry_run,
        "sources_requested": sources,
        "max_records": bounded_max,
        "duration_seconds": round(time.perf_counter() - started, 2),
        "paid_fallback_enabled": False,
        "local_llm_enabled": False,
        "ingestion": [serialize_run_result(item) for item in ingestion_results],
        "sec_ticker_seed": ticker_summary,
        "intelligence_processing": processing_summary,
        "knowledge_indexing": knowledge_summary,
        "retrieval_readiness": readiness,
        "errors": stage_errors,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.jobs.run_pipeline",
        description=(
            "Run FinNews incremental ingestion, processing, indexing, and readiness checks."
        ),
    )
    parser.add_argument(
        "--source",
        default="all",
        help=(
            "Provider name(s): all or comma-separated subset "
            "(rss,sec_edgar,world_bank,gdelt,fred)."
        ),
    )
    parser.add_argument("--max-records", type=int, default=10, help="Max records per provider.")
    parser.add_argument("--batch-size", type=int, default=25, help="Max docs per processing stage.")
    parser.add_argument("--dry-run", action="store_true", help="Fetch & dedup with zero DB writes.")
    parser.add_argument("--skip-processing", action="store_true", help="Skip Stage 2 intelligence.")
    parser.add_argument("--skip-indexing", action="store_true", help="Skip Stage 3 knowledge base.")
    parser.add_argument(
        "--embed",
        action="store_true",
        help="Generate cloud Gemini embeddings (requires GEMINI_API_KEY; skips safely if unset).",
    )
    parser.add_argument(
        "--seed-sec-ciks",
        action="store_true",
        help="Idempotently seed configured SEC_EDGAR_DEFAULT_CIKS before processing.",
    )
    parser.add_argument("--retry-failed", action="store_true", help="Retry prior failed items.")
    parser.add_argument("--json", action="store_true", dest="json_output", help="Emit JSON output.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level, json_format=args.json_output or settings.is_production)

    registry = build_default_registry(settings)
    session = None
    try:
        if not args.dry_run:
            session = get_session_factory()()
        summary = run_incremental_pipeline(
            settings=settings,
            registry=registry,
            session=session,
            source_spec=args.source,
            max_records=args.max_records,
            dry_run=args.dry_run,
            run_processing=(not args.skip_processing),
            run_indexing=(not args.skip_indexing),
            embed=args.embed,
            seed_sec_ciks=args.seed_sec_ciks,
            batch_size=args.batch_size,
            retry_failed=args.retry_failed,
        )
    except Exception as exc:
        logger.exception("Pipeline runner failed: %s", exc)
        return 1
    finally:
        registry.close_all()
        if session is not None:
            session.close()
        dispose_engine()

    if args.json_output:
        print(json.dumps(summary, indent=2))
    else:
        print(f"FinNews Pipeline Status: {summary['status']} ({summary['duration_seconds']}s)")
        for item in summary["ingestion"]:
            print(
                f"  {item['source_name']:<12} | {item['status']:<19} | "
                f"ins={item['records_inserted']} upd={item['records_updated']} "
                f"skip={item['records_skipped']} fail={item['records_failed']}"
            )
    return 1 if summary["status"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
