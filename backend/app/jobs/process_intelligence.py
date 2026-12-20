"""Standalone CLI runner for Phase 3 financial intelligence processing.

Usage (from backend/ with .venv active):
    python -m app.jobs.process_intelligence --load-sec-tickers --max-tickers 500
    python -m app.jobs.process_intelligence --batch-size 50 --retry-failed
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
from app.intelligence.companies import SecCompanyTickerLoader, upsert_company_records
from app.intelligence.pipeline import IntelligencePipeline
from app.intelligence.sentiment import build_sentiment_analyzer

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.jobs.process_intelligence",
        description="Run FinNews Phase 3 entity, event, sentiment, and summary processing.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=None,
        help="Maximum documents to process in this run.",
    )
    parser.add_argument(
        "--document-id",
        action="append",
        type=int,
        dest="document_ids",
        default=None,
        help="Process a specific document ID (repeatable).",
    )
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="Retry documents whose previous processing failed.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Reprocess documents even if already completed for this version.",
    )
    parser.add_argument(
        "--load-sec-tickers",
        action="store_true",
        help="Download/cache SEC EDGAR company_tickers.json and seed companies table.",
    )
    parser.add_argument(
        "--max-tickers",
        type=int,
        default=500,
        help="Optional cap when seeding companies from SEC company_tickers.json.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output summary as JSON.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level, json_format=args.json_output or settings.is_production)

    session = get_session_factory()()
    ticker_summary: dict[str, int] | None = None
    try:
        if args.load_sec_tickers:
            loader = SecCompanyTickerLoader(
                user_agent=settings.sec_edgar_user_agent,
                cache_path=settings.sec_tickers_cache_path,
                cache_ttl_hours=settings.sec_tickers_cache_ttl_hours,
                timeout_seconds=settings.ingestion_timeout_seconds,
            )
            try:
                records = loader.load(max_records=args.max_tickers)
                inserted, updated, idents = upsert_company_records(session, records)
                ticker_summary = {
                    "loaded": len(records),
                    "companies_inserted": inserted,
                    "companies_updated": updated,
                    "identifiers_inserted": idents,
                }
            finally:
                loader.close()

        batch_size = args.batch_size or settings.intelligence_default_batch_size
        pipeline = IntelligencePipeline(
            processing_version=settings.intelligence_processing_version,
            sentiment_analyzer=build_sentiment_analyzer(settings.sentiment_backend),
            cluster_window_hours=settings.event_cluster_window_hours,
            cluster_similarity_threshold=settings.event_cluster_similarity_threshold,
        )
        stats = pipeline.process_batch(
            session,
            batch_size=max(1, min(batch_size, 200)),
            document_ids=args.document_ids,
            retry_failed=args.retry_failed,
            force=args.force,
        )
    except Exception as exc:
        logger.exception("Intelligence processing run failed: %s", exc)
        return 1
    finally:
        session.close()
        dispose_engine()

    payload = {
        "processing_version": settings.intelligence_processing_version,
        "sentiment_backend": settings.sentiment_backend,
        "sec_tickers": ticker_summary,
        "documents_selected": stats.documents_selected,
        "documents_processed": stats.documents_processed,
        "documents_skipped": stats.documents_skipped,
        "documents_failed": stats.documents_failed,
        "entities_saved": stats.entities_saved,
        "events_created": stats.events_created,
        "events_clustered": stats.events_clustered,
        "sentiments_saved": stats.sentiments_saved,
        "errors": stats.errors,
    }
    if args.json_output:
        print(json.dumps(payload, indent=2))
    else:
        print("FinNews Intelligence Processing Summary")
        print("-" * 72)
        for key, value in payload.items():
            if key != "errors":
                print(f"{key}: {value}")
        for err in stats.errors:
            print(f"  error: {err}")

    if stats.documents_failed > 0 and stats.documents_processed == 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
