"""CLI ingestion runner for FinNews.

Usage (from backend/ or with PYTHONPATH=backend):
    python -m app.jobs.ingest --source all --max-records 25
    python -m app.jobs.ingest --source gdelt --query "semiconductor supply chain" --dry-run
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
from app.ingestion.registry import build_default_registry
from app.ingestion.schemas import FetchRequest
from app.ingestion.service import IngestionService, serialize_run_result

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.jobs.ingest",
        description="Run FinNews financial data ingestion without starting the web server.",
    )
    parser.add_argument(
        "--source",
        default="all",
        help="Provider to run: all, gdelt, rss, sec_edgar, world_bank, fred.",
    )
    parser.add_argument(
        "--query",
        action="append",
        dest="queries",
        default=None,
        help="Search query, feed URL, CIK, or series code (repeatable).",
    )
    parser.add_argument(
        "--max-records",
        type=int,
        default=None,
        help="Maximum records to request per provider.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch, normalize, and deduplicate without writing to the database.",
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

    max_records = args.max_records or settings.ingestion_default_max_records
    request = FetchRequest(
        queries=tuple(args.queries or ()),
        max_records=max(1, min(max_records, 250)),
    )

    registry = build_default_registry(settings)
    session = None
    try:
        if not args.dry_run:
            session = get_session_factory()()
        service = IngestionService(session=session, registry=registry)
        results = service.run_all(
            request,
            provider_name=args.source,
            dry_run=args.dry_run,
        )
    except ValueError as exc:
        logger.error("%s", exc)
        return 2
    finally:
        registry.close_all()
        if session is not None:
            session.close()
        dispose_engine()

    if args.json_output:
        print(json.dumps([serialize_run_result(item) for item in results], indent=2))
    else:
        print("FinNews Ingestion Summary")
        print("-" * 72)
        for item in results:
            print(
                f"{item.source_name:<12} | status={item.status:<19} | "
                f"discovered={item.records_discovered:<4} | "
                f"inserted={item.records_inserted:<4} | "
                f"updated={item.records_updated:<4} | "
                f"skipped={item.records_skipped:<4} | "
                f"failed={item.records_failed:<4}"
            )
            if item.error_message:
                print(f"  detail: {item.error_message}")

    any_failed = any(item.status == "failed" for item in results)
    any_succeeded = any(item.status in ("completed", "partially_completed") for item in results)
    if any_failed and not any_succeeded:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
