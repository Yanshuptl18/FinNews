"""Atomic DB-backed public manual refresh coordinator (global 5/hr limit, 1 active run).

Honesty note:
- When `GITHUB_DISPATCH_TOKEN` is configured on Render (fine-grained repo token with
  `actions:write` only), manual updates dispatch `.github/workflows/ingest.yml` remotely.
- Otherwise, bounded updates execute inside a background thread on the Render backend
  (`rss,sec_edgar`, `max_records=5`, `embed=True`). Render Free instances may sleep or
  restart; `lock_expires_at` guarantees stale locks recover automatically after timeout.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import desc, func, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_session_factory
from app.ingestion.registry import build_default_registry
from app.jobs.run_pipeline import run_incremental_pipeline
from app.models.data_source import DataSource
from app.models.lifecycle import ManualRefreshRequest

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = ("accepted", "queued", "running")
# Advisory lock ID fixed for FinNews global manual refresh coordination on PostgreSQL.
_PG_REFRESH_LOCK_ID = 714202615


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def hash_client_ip(client_ip: str) -> str:
    """Return a short non-reversible SHA-256 hash so raw visitor IPs are never persisted."""
    return hashlib.sha256(f"finnews-refresh:{client_ip}".encode()).hexdigest()[:24]


def _recover_stale_locks(session: Session, now: datetime) -> int:
    stale = session.scalars(
        select(ManualRefreshRequest).where(
            ManualRefreshRequest.status.in_(ACTIVE_STATUSES),
            ManualRefreshRequest.lock_expires_at.is_not(None),
            ManualRefreshRequest.lock_expires_at < now,
        )
    ).all()
    for row in stale:
        row.status = "stale_recovered"
        row.completed_at = now
        row.error_message = (
            row.error_message
            or "Previous run exceeded lock timeout and was automatically recovered."
        )
    if stale:
        session.flush()
    return len(stale)


def _acquire_pg_advisory_xact_lock(session: Session) -> None:
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(:lid)"), {"lid": _PG_REFRESH_LOCK_ID})


def get_refresh_status(
    session: Session,
    *,
    settings: Settings,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Return safe, public operational status for the manual refresh button."""
    current = now or _utc_now()
    recovered = _recover_stale_locks(session, current)
    if recovered:
        session.commit()

    window_start = current - timedelta(hours=1)
    recent_rows = session.scalars(
        select(ManualRefreshRequest)
        .where(ManualRefreshRequest.requested_at >= window_start)
        .order_by(desc(ManualRefreshRequest.requested_at), desc(ManualRefreshRequest.id))
    ).all()

    used_in_window = len(recent_rows)
    limit = settings.manual_refresh_global_limit_per_hour
    remaining = max(0, limit - used_in_window)

    reset_at: datetime | None = None
    if remaining == 0 and recent_rows:
        oldest = min(_as_utc(r.requested_at) for r in recent_rows)
        reset_at = oldest + timedelta(hours=1)

    active = session.scalar(
        select(ManualRefreshRequest)
        .where(ManualRefreshRequest.status.in_(ACTIVE_STATUSES))
        .order_by(desc(ManualRefreshRequest.requested_at), desc(ManualRefreshRequest.id))
        .limit(1)
    )
    latest = session.scalar(
        select(ManualRefreshRequest)
        .order_by(desc(ManualRefreshRequest.requested_at), desc(ManualRefreshRequest.id))
        .limit(1)
    )
    last_success_at = session.scalar(select(func.max(DataSource.last_success_at)))

    if active is not None:
        state = "running"
    elif remaining == 0:
        state = "rate_limited"
    elif latest is not None and latest.status == "failed":
        state = "failed"
    else:
        state = "ready"

    return {
        "state": state,
        "execution_backend": (
            "github_actions_dispatch"
            if settings.github_dispatch_token.strip()
            else "backend_bounded_best_effort"
        ),
        "global_limit_per_hour": limit,
        "used_last_hour": used_in_window,
        "remaining_last_hour": remaining,
        "quota_reset_at": reset_at.isoformat() if reset_at else None,
        "is_running": active is not None,
        "last_successful_update_at": (
            _as_utc(last_success_at).isoformat() if last_success_at else None
        ),
        "latest_request": (
            {
                "id": latest.id,
                "status": latest.status,
                "execution_mode": latest.execution_mode,
                "requested_at": _as_utc(latest.requested_at).isoformat(),
                "started_at": _as_utc(latest.started_at).isoformat() if latest.started_at else None,
                "completed_at": (
                    _as_utc(latest.completed_at).isoformat() if latest.completed_at else None
                ),
                "error_message": latest.error_message,
            }
            if latest is not None
            else None
        ),
    }


def reserve_manual_refresh(
    session: Session,
    *,
    settings: Settings,
    client_ip: str,
    now: datetime | None = None,
) -> tuple[str, ManualRefreshRequest | None, dict[str, Any]]:
    """Atomically reserve one global manual-refresh slot inside a serialized transaction.

    Returns `(outcome, request_row, status_snapshot)` where `outcome` is one of:
    - `"accepted"`: lock & slot reserved
    - `"conflict"`: another run is already active
    - `"global_limit"`: global 5/hour window exhausted
    - `"ip_limit"`: per-IP hourly window exhausted
    """
    current = now or _utc_now()
    _acquire_pg_advisory_xact_lock(session)
    _recover_stale_locks(session, current)

    # 1. Single active run enforcement.
    active = session.scalar(
        select(ManualRefreshRequest)
        .where(ManualRefreshRequest.status.in_(ACTIVE_STATUSES))
        .limit(1)
    )
    if active is not None:
        session.commit()
        return "conflict", active, get_refresh_status(session, settings=settings, now=current)

    # 2. Rolling 1-hour global limit shared across ALL visitors.
    window_start = current - timedelta(hours=1)
    global_count = (
        session.scalar(
            select(func.count(ManualRefreshRequest.id)).where(
                ManualRefreshRequest.requested_at >= window_start
            )
        )
        or 0
    )
    if global_count >= settings.manual_refresh_global_limit_per_hour:
        session.commit()
        return "global_limit", None, get_refresh_status(session, settings=settings, now=current)

    # 3. Per-IP rolling 1-hour throttle (using truncated SHA-256 hash only).
    ip_hash = hash_client_ip(client_ip)
    ip_count = (
        session.scalar(
            select(func.count(ManualRefreshRequest.id)).where(
                ManualRefreshRequest.requested_at >= window_start,
                ManualRefreshRequest.client_ip_hash == ip_hash,
            )
        )
        or 0
    )
    if ip_count >= settings.manual_refresh_per_ip_limit_per_hour:
        session.commit()
        return "ip_limit", None, get_refresh_status(session, settings=settings, now=current)

    execution_mode = (
        "github_actions_dispatch"
        if settings.github_dispatch_token.strip()
        else "backend_bounded"
    )
    lock_ttl = timedelta(minutes=settings.manual_refresh_lock_timeout_minutes)
    row = ManualRefreshRequest(
        trigger_source="public_manual",
        execution_mode=execution_mode,
        status="accepted",
        client_ip_hash=ip_hash,
        requested_at=current,
        lock_expires_at=current + lock_ttl,
        ingestion_run_ids=[],
        summary={},
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return "accepted", row, get_refresh_status(session, settings=settings, now=current)


def _dispatch_github_workflow(settings: Settings) -> tuple[bool, str | None]:
    token = settings.github_dispatch_token.strip()
    if not token:
        return False, "GITHUB_DISPATCH_TOKEN not configured."
    url = (
        f"https://api.github.com/repos/{settings.github_repo_slug}"
        f"/actions/workflows/{settings.github_ingest_workflow}/dispatches"
    )
    payload = {
        "ref": "main",
        "inputs": {
            "source": "rss,sec_edgar",
            "max_records": "10",
            "dry_run": "false",
            "run_processing": "true",
            "run_indexing": "true",
            "embed": "true",
            "run_cleanup": "false",
            "seed_sec_ciks": "false",
        },
    }
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
                json=payload,
            )
        if resp.status_code in (201, 204):
            return True, None
        return False, f"GitHub dispatch returned HTTP {resp.status_code}."
    except Exception as exc:
        return False, f"GitHub dispatch error: {type(exc).__name__}"


def _run_refresh_background(request_id: int, settings: Settings) -> None:
    session = get_session_factory()()
    registry = build_default_registry(settings)
    try:
        row = session.get(ManualRefreshRequest, request_id)
        if row is None:
            return
        row.status = "running"
        row.started_at = _utc_now()
        session.commit()

        if settings.github_dispatch_token.strip():
            ok, err = _dispatch_github_workflow(settings)
            row.completed_at = _utc_now()
            row.lock_expires_at = None
            if ok:
                row.status = "queued"
                row.summary = {"dispatched": True, "workflow": settings.github_ingest_workflow}
            else:
                row.status = "failed"
                row.error_message = err
            session.commit()
            return

        summary = run_incremental_pipeline(
            settings=settings,
            registry=registry,
            session=session,
            source_spec="rss,sec_edgar",
            max_records=5,
            dry_run=False,
            run_processing=True,
            run_indexing=True,
            embed=True,
            seed_sec_ciks=False,
            batch_size=15,
        )
        run_ids = [
            int(item["run_id"])
            for item in summary.get("ingestion", [])
            if item.get("run_id") is not None
        ]
        row.status = str(summary.get("status") or "completed")
        row.ingestion_run_ids = run_ids
        row.summary = {
            "duration_seconds": summary.get("duration_seconds"),
            "documents_inserted": sum(
                int(item.get("records_inserted", 0)) for item in summary.get("ingestion", [])
            ),
            "duplicates_skipped": sum(
                int(item.get("records_skipped", 0)) for item in summary.get("ingestion", [])
            ),
            "errors_count": len(summary.get("errors", [])),
        }
        row.completed_at = _utc_now()
        row.lock_expires_at = None
        if summary.get("errors"):
            row.error_message = "; ".join(str(e) for e in summary["errors"][:3])[:1000]
        session.commit()
    except Exception as exc:
        logger.exception("Manual refresh request %s failed", request_id)
        session.rollback()
        row = session.get(ManualRefreshRequest, request_id)
        if row is not None:
            row.status = "failed"
            row.completed_at = _utc_now()
            row.lock_expires_at = None
            row.error_message = f"Refresh execution failed: {type(exc).__name__}"
            session.commit()
    finally:
        registry.close_all()
        session.close()


def launch_manual_refresh_thread(request_id: int, settings: Settings) -> None:
    """Launch bounded refresh in a daemon thread (non-blocking HTTP 202 response)."""
    thread = threading.Thread(
        target=_run_refresh_background,
        args=(request_id, settings),
        daemon=True,
        name=f"finnews-refresh-{request_id}",
    )
    thread.start()
