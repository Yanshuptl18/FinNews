"""Safe, dependency-aware, idempotent retention cleanup CLI for FinNews.

Retention policy (verified per Phase 15):
- General RSS / GDELT news: 90 days
- SEC EDGAR filings: 730 days (2 years)
- Financial events (unreferenced by retained docs or research reports): 180 days
- Ingestion run logs (non-running): 30 days
- Always preserved: companies, company_identifiers, economic_series,
  economic_observations (World Bank / FRED history), and research_reports.

Usage:
    python -m app.jobs.cleanup_expired_data --dry-run --json
    python -m app.jobs.cleanup_expired_data --execute --json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import dispose_engine, get_session_factory
from app.knowledge.bm25_index import remove_chunk_bm25_postings
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.ingestion_run import IngestionRun
from app.models.intelligence import (
    DocumentEntity,
    DocumentProcessingState,
    Event,
    EventDocument,
    SentimentResult,
)
from app.models.knowledge import Bm25Posting, Bm25Term, DocumentChunk
from app.models.lifecycle import CleanupRun
from app.models.rag_eval import RagEvalRun
from app.models.research import ResearchReport

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _collect_protected_ids(session: Session) -> tuple[set[int], set[int]]:
    """Find document IDs and event IDs referenced by persisted research reports."""
    protected_docs: set[int] = set()
    protected_events: set[int] = set()

    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            doc_id = obj.get("document_id")
            if isinstance(doc_id, int) and not isinstance(doc_id, bool):
                protected_docs.add(doc_id)
            ev_id = obj.get("event_id")
            if isinstance(ev_id, int) and not isinstance(ev_id, bool):
                protected_events.add(ev_id)
            for value in obj.values():
                _walk(value)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    for report in session.scalars(select(ResearchReport)).all():
        if report.event_id is not None:
            protected_events.add(int(report.event_id))
        _walk(report.payload)

    return protected_docs, protected_events


def _active_rag_eval_run_uid(session: Session, now: datetime) -> str | None:
    """Return active running RAG eval run UID if one holds an unexpired lock."""
    bind = session.get_bind()
    if bind is None or not sa_inspect(bind).has_table("rag_eval_runs"):
        return None
    return session.scalar(
        select(RagEvalRun.run_uid)
        .where(
            RagEvalRun.status == "running",
            RagEvalRun.lock_expires_at.is_not(None),
            RagEvalRun.lock_expires_at > now,
        )
        .limit(1)
    )


def run_retention_cleanup(
    session: Session,
    *,
    execute: bool = False,
    news_days: int = 90,
    sec_days: int = 730,
    events_days: int = 180,
    ingestion_runs_days: int = 30,
    batch_size: int = 100,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Identify (and delete only when `execute=True`) expired dependent records."""
    current = now or _utc_now()
    mode = "execute" if execute else "dry_run"
    news_cutoff = current - timedelta(days=news_days)
    sec_cutoff = current - timedelta(days=sec_days)
    events_cutoff = current - timedelta(days=events_days)
    runs_cutoff = current - timedelta(days=ingestion_runs_days)

    cleanup_row = CleanupRun(mode=mode, status="running", started_at=current, details={})
    if execute:
        session.add(cleanup_row)
        session.commit()
        session.refresh(cleanup_row)

    stats: dict[str, int] = {
        "expired_news_docs": 0,
        "expired_sec_docs": 0,
        "protected_docs_skipped": 0,
        "chunks_deleted": 0,
        "embeddings_deleted": 0,
        "bm25_postings_deleted": 0,
        "bm25_terms_deleted": 0,
        "events_deleted": 0,
        "sentiments_deleted": 0,
        "entities_deleted": 0,
        "ingestion_runs_deleted": 0,
    }

    try:
        active_eval_uid = _active_rag_eval_run_uid(session, current)
        if active_eval_uid is not None:
            details_deferred = {
                "deferred_reason": "active_rag_eval_run",
                "active_rag_eval_run_uid": active_eval_uid,
                "news_cutoff": news_cutoff.isoformat(),
                "sec_cutoff": sec_cutoff.isoformat(),
                "events_cutoff": events_cutoff.isoformat(),
                "ingestion_runs_cutoff": runs_cutoff.isoformat(),
                "batch_size": batch_size,
            }
            if execute:
                cleanup_row.status = "completed"
                cleanup_row.completed_at = _utc_now()
                for field_name, val in stats.items():
                    setattr(cleanup_row, field_name, val)
                cleanup_row.details = details_deferred
                session.commit()
            return {
                "mode": mode,
                "status": "completed",
                "deferred_reason": "active_rag_eval_run",
                "active_rag_eval_run_uid": active_eval_uid,
                "cleanup_run_id": cleanup_row.id if execute else None,
                **stats,
            }

        protected_docs, protected_events = _collect_protected_ids(session)

        # Map data sources by provider type (SEC EDGAR gets 2-year retention; news gets 90-day).
        sources = {row.id: row.provider_type for row in session.scalars(select(DataSource)).all()}
        sec_source_ids = [sid for sid, ptype in sources.items() if ptype == "sec_edgar"]
        news_source_ids = [sid for sid, ptype in sources.items() if ptype in ("rss", "gdelt")]

        expired_news_ids: list[int] = []
        if news_source_ids:
            doc_ts = func.coalesce(Document.published_at, Document.ingested_at)
            rows = session.scalars(
                select(Document.id)
                .where(Document.source_id.in_(news_source_ids), doc_ts < news_cutoff)
                .order_by(Document.id)
                .limit(batch_size)
            ).all()
            expired_news_ids = [int(r) for r in rows]

        expired_sec_ids: list[int] = []
        if sec_source_ids:
            doc_ts = func.coalesce(Document.published_at, Document.ingested_at)
            rows = session.scalars(
                select(Document.id)
                .where(Document.source_id.in_(sec_source_ids), doc_ts < sec_cutoff)
                .order_by(Document.id)
                .limit(batch_size)
            ).all()
            expired_sec_ids = [int(r) for r in rows]

        candidates: list[int] = []
        for did in expired_news_ids:
            if did in protected_docs:
                stats["protected_docs_skipped"] += 1
            else:
                candidates.append(did)
                stats["expired_news_docs"] += 1
        for did in expired_sec_ids:
            if did in protected_docs:
                stats["protected_docs_skipped"] += 1
            else:
                candidates.append(did)
                stats["expired_sec_docs"] += 1

        if candidates:
            chunk_rows = session.scalars(
                select(DocumentChunk).where(DocumentChunk.document_id.in_(candidates))
            ).all()
            chunk_ids = [int(c.id) for c in chunk_rows]
            stats["chunks_deleted"] = len(chunk_ids)
            stats["embeddings_deleted"] = sum(
                1 for c in chunk_rows if c.embedding_status == "completed"
            )
            stats["sentiments_deleted"] = int(
                session.scalar(
                    select(func.count(SentimentResult.id)).where(
                        SentimentResult.document_id.in_(candidates)
                    )
                )
                or 0
            )
            stats["entities_deleted"] = int(
                session.scalar(
                    select(func.count(DocumentEntity.id)).where(
                        DocumentEntity.document_id.in_(candidates)
                    )
                )
                or 0
            )
            if chunk_ids:
                stats["bm25_postings_deleted"] = int(
                    session.scalar(
                        select(func.count(Bm25Posting.chunk_id)).where(
                            Bm25Posting.chunk_id.in_(chunk_ids)
                        )
                    )
                    or 0
                )

            if execute:
                terms_before = int(session.scalar(select(func.count(Bm25Term.term))) or 0)
                # Explicit dependency-aware deletion order (safe on both PG & SQLite).
                session.execute(
                    delete(SentimentResult).where(SentimentResult.document_id.in_(candidates))
                )
                session.execute(
                    delete(DocumentEntity).where(DocumentEntity.document_id.in_(candidates))
                )
                session.execute(
                    delete(EventDocument).where(EventDocument.document_id.in_(candidates))
                )
                session.execute(
                    delete(DocumentProcessingState).where(
                        DocumentProcessingState.document_id.in_(candidates)
                    )
                )
                for cid in chunk_ids:
                    remove_chunk_bm25_postings(session, cid)
                session.execute(delete(DocumentChunk).where(DocumentChunk.id.in_(chunk_ids)))
                session.execute(delete(Document).where(Document.id.in_(candidates)))
                session.flush()
                terms_after = int(session.scalar(select(func.count(Bm25Term.term))) or 0)
                stats["bm25_terms_deleted"] = max(0, terms_before - terms_after)
            else:
                # Dry-run: calculate how many terms would hit doc_freq == 0 if chunks are removed.
                if chunk_ids:
                    posting_terms = (
                        session.execute(
                            select(Bm25Posting.term, func.count(Bm25Posting.chunk_id))
                            .where(Bm25Posting.chunk_id.in_(chunk_ids))
                            .group_by(Bm25Posting.term)
                        ).all()
                    )
                    term_df = {
                        row.term: row.doc_freq
                        for row in session.scalars(
                            select(Bm25Term).where(
                                Bm25Term.term.in_([t for t, _ in posting_terms])
                            )
                        ).all()
                    }
                    stats["bm25_terms_deleted"] = sum(
                        1
                        for term, removed_cnt in posting_terms
                        if term_df.get(term, 0) <= removed_cnt
                    )

        # Expired unreferenced events (>180d, no remaining event_documents, no report link).
        old_events = session.scalars(
            select(Event.id)
            .where(Event.last_updated_at < events_cutoff)
            .order_by(Event.id)
            .limit(batch_size)
        ).all()
        candidate_doc_set = set(candidates)
        event_delete_ids: list[int] = []
        for eid in old_events:
            eid_int = int(eid)
            if eid_int in protected_events:
                continue
            linked_docs = [
                int(d)
                for d in session.scalars(
                    select(EventDocument.document_id).where(EventDocument.event_id == eid_int)
                ).all()
            ]
            # In execute mode, candidate docs are already unlinked above.
            surviving = [d for d in linked_docs if d not in candidate_doc_set]
            if not surviving:
                event_delete_ids.append(eid_int)

        stats["events_deleted"] = len(event_delete_ids)
        if execute and event_delete_ids:
            session.execute(delete(Event).where(Event.id.in_(event_delete_ids)))

        # Expired non-running ingestion run logs (>30d).
        expired_run_ids = [
            int(rid)
            for rid in session.scalars(
                select(IngestionRun.id)
                .where(
                    IngestionRun.started_at < runs_cutoff,
                    IngestionRun.status != "running",
                )
                .order_by(IngestionRun.id)
                .limit(batch_size)
            ).all()
        ]
        stats["ingestion_runs_deleted"] = len(expired_run_ids)
        if execute and expired_run_ids:
            session.execute(delete(IngestionRun).where(IngestionRun.id.in_(expired_run_ids)))

        if execute:
            cleanup_row.status = "completed"
            cleanup_row.completed_at = _utc_now()
            for field_name, val in stats.items():
                setattr(cleanup_row, field_name, val)
            cleanup_row.details = {
                "news_cutoff": news_cutoff.isoformat(),
                "sec_cutoff": sec_cutoff.isoformat(),
                "events_cutoff": events_cutoff.isoformat(),
                "ingestion_runs_cutoff": runs_cutoff.isoformat(),
                "batch_size": batch_size,
            }
            session.commit()

        return {
            "mode": mode,
            "status": "completed",
            "cleanup_run_id": cleanup_row.id if execute else None,
            "retention_policy_days": {
                "general_news": news_days,
                "sec_edgar": sec_days,
                "events": events_days,
                "ingestion_runs": ingestion_runs_days,
                "macro_observations": "preserved",
                "companies": "preserved",
                "research_reports": "preserved",
            },
            **stats,
        }
    except Exception as exc:
        logger.exception("Retention cleanup failed: %s", exc)
        if execute:
            session.rollback()
            row = session.get(CleanupRun, cleanup_row.id)
            if row is not None:
                row.status = "failed"
                row.completed_at = _utc_now()
                row.error_message = str(exc)[:1500]
                session.commit()
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.jobs.cleanup_expired_data",
        description="Safe, idempotent retention cleanup for expired FinNews data.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Report expired candidates without deleting any records (default).",
    )
    group.add_argument(
        "--execute",
        action="store_true",
        help="Actually delete expired records in dependency-aware bounded batches.",
    )
    parser.add_argument("--batch-size", type=int, default=None, help="Max rows per category.")
    parser.add_argument("--json", action="store_true", dest="json_output", help="Emit JSON output.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level, json_format=args.json_output or settings.is_production)
    execute = bool(args.execute)

    session = get_session_factory()()
    try:
        report = run_retention_cleanup(
            session,
            execute=execute,
            news_days=settings.retention_news_days,
            sec_days=settings.retention_sec_days,
            events_days=settings.retention_events_days,
            ingestion_runs_days=settings.retention_ingestion_runs_days,
            batch_size=args.batch_size or settings.retention_batch_size,
        )
    except Exception as exc:
        logger.error("Cleanup failed: %s", exc)
        return 1
    finally:
        session.close()
        dispose_engine()

    if args.json_output:
        print(json.dumps(report, indent=2))
    else:
        print(f"FinNews Retention Cleanup ({report['mode']}): {report['status']}")
        for key in (
            "expired_news_docs",
            "expired_sec_docs",
            "protected_docs_skipped",
            "chunks_deleted",
            "embeddings_deleted",
            "bm25_postings_deleted",
            "bm25_terms_deleted",
            "events_deleted",
            "ingestion_runs_deleted",
        ):
            print(f"  {key}: {report[key]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
