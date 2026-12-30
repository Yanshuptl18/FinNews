"""Public read/export & secret-gated coordinator APIs for Phase 20 RAG evaluation."""

from __future__ import annotations

import csv
import hmac
import io
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowLimiter, extract_client_ip
from app.db.session import get_db
from app.models.rag_eval import (
    ALLOWED_RAG_EVAL_MODES,
    RagEvalAnswerResult,
    RagEvalMetric,
    RagEvalQuery,
    RagEvalRetrievalResult,
    RagEvalRun,
)

router = APIRouter(prefix="/rag-eval", tags=["RAG Evaluation"])

ACTIVE_STATUSES = ("queued", "running")
_limiters: dict[int, SlidingWindowLimiter] = {}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _get_limiter(rpm: int) -> SlidingWindowLimiter:
    limiter = _limiters.get(rpm)
    if limiter is None:
        limiter = SlidingWindowLimiter(max_requests=rpm, window_seconds=60)
        _limiters[rpm] = limiter
    return limiter


def _recover_stale_runs(db: Session, now: datetime) -> None:
    null_cutoff = now - timedelta(minutes=65)
    stale = db.scalars(
        select(RagEvalRun).where(
            RagEvalRun.status.in_(ACTIVE_STATUSES),
            (
                (RagEvalRun.lock_expires_at.is_not(None) & (RagEvalRun.lock_expires_at < now))
                | (RagEvalRun.lock_expires_at.is_(None) & (RagEvalRun.updated_at < null_cutoff))
            ),
        )
    ).all()
    for row in stale:
        row.status = "stale_recovered"
        row.completed_at = now
        row.error_message = (
            row.error_message or "RAG eval run exceeded lock timeout and was recovered."
        )
    if stale:
        db.commit()


def _serialize_run(run: RagEvalRun) -> dict[str, Any]:
    pct = 0.0
    if run.total_queries > 0:
        pct = round(min(100.0, (run.completed_queries / run.total_queries) * 100.0), 1)
    dur: float | None = None
    if run.started_at:
        end_ts = run.completed_at or _utc_now()
        s = run.started_at.replace(tzinfo=UTC) if run.started_at.tzinfo is None else run.started_at
        e = end_ts.replace(tzinfo=UTC) if end_ts.tzinfo is None else end_ts
        dur = round(max(0.0, (e - s).total_seconds()), 1)
    return {
        "id": run.id,
        "run_uid": run.run_uid,
        "dataset_version": run.dataset_version,
        "corpus_snapshot_hash": run.corpus_snapshot_hash,
        "corpus_doc_count": run.corpus_doc_count,
        "status": run.status,
        "execution_backend": run.execution_backend,
        "retrieval_modes": run.retrieval_modes,
        "with_answers": run.with_answers,
        "with_judge": run.with_judge,
        "total_queries": run.total_queries,
        "completed_queries": run.completed_queries,
        "progress_percent": pct,
        "failed_queries": run.failed_queries,
        "api_quota_errors": run.api_quota_errors,
        "prompt_tokens": run.prompt_tokens,
        "output_tokens": run.output_tokens,
        "total_tokens": run.total_tokens,
        "cost_inr": run.cost_inr,
        "workflow_run_id": run.workflow_run_id,
        "error_message": run.error_message,
        "notes": run.notes,
        "duration_seconds": dur,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }


def _serialize_metric(m: RagEvalMetric) -> dict[str, Any]:
    return {
        "mode": m.mode,
        "scope": m.scope,
        "n_queries": m.n_queries,
        "recall_at_5": m.recall_at_5,
        "recall_at_5_ci_low": m.recall_at_5_ci_low,
        "recall_at_5_ci_high": m.recall_at_5_ci_high,
        "recall_at_10": m.recall_at_10,
        "mrr_at_10": m.mrr_at_10,
        "ndcg_at_5": m.ndcg_at_5,
        "ndcg_at_10": m.ndcg_at_10,
        "hit_at_1": m.hit_at_1,
        "hit_at_5": m.hit_at_5,
        "median_latency_ms": m.median_latency_ms,
        "p95_latency_ms": m.p95_latency_ms,
        "extra": m.extra,
    }


class TriggerRagEvalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    modes: list[str] = Field(default_factory=lambda: list(ALLOWED_RAG_EVAL_MODES), max_length=4)
    max_queries: int = Field(default=0, ge=0, le=200)
    with_answers: bool = True
    with_judge: bool = True


def _dispatch_rag_workflow(
    *,
    settings: Settings,
    run_uid: str,
    modes_csv: str,
    max_queries: int,
    with_answers: bool,
    with_judge: bool,
) -> tuple[bool, str | None]:
    token = settings.github_dispatch_token.strip()
    if not token:
        return False, "GITHUB_DISPATCH_TOKEN is not configured on Render."
    url = (
        f"https://api.github.com/repos/{settings.github_repo_slug}"
        "/actions/workflows/rag-evaluation.yml/dispatches"
    )
    payload = {
        "ref": "main",
        "inputs": {
            "run_uid": run_uid,
            "modes": modes_csv,
            "max_queries": str(max_queries),
            "with_answers": str(with_answers).lower(),
            "with_judge": str(with_judge).lower(),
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
        return False, f"GitHub Actions dispatch returned HTTP {resp.status_code}."
    except Exception as exc:
        return False, f"GitHub Actions dispatch failed: {type(exc).__name__}"


@router.get("/overview", summary="RAG evaluation overview, latest metrics, and cost status")
def rag_eval_overview(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = _utc_now()
    try:
        _recover_stale_runs(db, now)
        latest = db.scalar(
            select(RagEvalRun)
            .order_by(desc(RagEvalRun.created_at), desc(RagEvalRun.id))
            .limit(1)
        )
        active = db.scalar(
            select(RagEvalRun).where(RagEvalRun.status.in_(ACTIVE_STATUSES)).limit(1)
        )
        metrics = (
            db.scalars(select(RagEvalMetric).where(RagEvalMetric.run_id == latest.id)).all()
            if latest
            else []
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="RAG evaluation tables are temporarily unavailable.",
        ) from exc

    overall_modes = [
        _serialize_metric(m) for m in metrics if m.scope == "overall" and m.mode != "answer_eval"
    ]
    ans_metric = next(
        (_serialize_metric(m) for m in metrics if m.scope == "overall" and m.mode == "answer_eval"),
        None,
    )
    return {
        "trigger_configured": bool(
            settings.benchmark_trigger_secret.strip() and settings.github_dispatch_token.strip()
        ),
        "allowed_modes": list(ALLOWED_RAG_EVAL_MODES),
        "paid_fallback_enabled": False,
        "local_llm_enabled": False,
        "is_running": active is not None,
        "latest_run": _serialize_run(latest) if latest else None,
        "overall_retrieval_metrics": overall_modes,
        "overall_answer_metrics": ans_metric,
    }


@router.get("/runs", summary="List historical RAG evaluation runs")
def list_rag_eval_runs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _recover_stale_runs(db, _utc_now())
    rows = db.scalars(
        select(RagEvalRun)
        .order_by(desc(RagEvalRun.created_at), desc(RagEvalRun.id))
        .limit(limit)
    ).all()
    return {"items": [_serialize_run(r) for r in rows], "total": len(rows)}


def _resolve_run(db: Session, run_id: str) -> RagEvalRun:
    run: RagEvalRun | None = db.get(RagEvalRun, int(run_id)) if run_id.isdigit() else None
    if run is None:
        run = db.scalar(select(RagEvalRun).where(RagEvalRun.run_uid == run_id))
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="RAG eval run not found.")
    return run


@router.get("/runs/{run_id}", summary="Get complete metrics and summaries for a RAG eval run")
def get_rag_eval_run(run_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    _recover_stale_runs(db, _utc_now())
    run = _resolve_run(db, run_id)
    metrics = db.scalars(
        select(RagEvalMetric)
        .where(RagEvalMetric.run_id == run.id)
        .order_by(RagEvalMetric.id)
    ).all()
    return {"run": _serialize_run(run), "metrics": [_serialize_metric(m) for m in metrics]}


def _derive_abstention_source(row: RagEvalAnswerResult) -> str:
    if row.abstention_source:
        return row.abstention_source
    if row.status != "success":
        return "skipped"
    if row.answer_status == "evidence_only_provider_error":
        return "provider_error"
    if row.answer_status.startswith("evidence_only_"):
        return "gate_abstained"
    if row.answer_status == "rejected_unverified_claims":
        return "rejected_verifier"
    rationale = (row.judge_rationale or "").lower()
    if any(
        phrase in rationale
        for phrase in (
            "correctly notes that",
            "correctly identifies that",
            "correctly points out that",
            "correctly states that",
            "no information regarding",
            "does not contain",
            "do not contain",
            "refuses to hallucinate",
        )
    ):
        return "llm_abstained"
    return "answered"


@router.get("/runs/{run_id}/queries", summary="Per-query retrieval and answer drilldown")
def get_rag_eval_queries(
    run_id: str,
    category: str | None = Query(default=None, max_length=48),
    mode: str | None = Query(default=None, max_length=32),
    abstention_label: str | None = Query(default=None, max_length=8),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run = _resolve_run(db, run_id)
    q_stmt = select(RagEvalQuery).where(RagEvalQuery.dataset_version == run.dataset_version)
    if category:
        q_stmt = q_stmt.where(RagEvalQuery.category == category.strip())
    queries = {q.query_key: q for q in db.scalars(q_stmt.order_by(RagEvalQuery.id)).all()}

    r_stmt = select(RagEvalRetrievalResult).where(RagEvalRetrievalResult.run_id == run.id)
    if mode:
        r_stmt = r_stmt.where(RagEvalRetrievalResult.mode == mode.strip())
    if category:
        r_stmt = r_stmt.where(RagEvalRetrievalResult.category == category.strip())
    ret_rows = db.scalars(r_stmt.order_by(RagEvalRetrievalResult.id)).all()

    a_stmt = select(RagEvalAnswerResult).where(RagEvalAnswerResult.run_id == run.id)
    if abstention_label:
        a_stmt = a_stmt.where(RagEvalAnswerResult.abstention_label == abstention_label.strip())
    if category:
        a_stmt = a_stmt.where(RagEvalAnswerResult.category == category.strip())
    ans_rows = db.scalars(a_stmt.order_by(RagEvalAnswerResult.id)).all()

    return {
        "run_id": run.id,
        "run_uid": run.run_uid,
        "retrieval": [
            {
                "query_key": r.query_key,
                "query_text": queries[r.query_key].query_text if r.query_key in queries else "",
                "mode": r.mode,
                "category": r.category,
                "is_answerable": r.is_answerable,
                "retrieved_doc_ids": r.retrieved_doc_ids,
                "top_scores": r.top_scores,
                "recall_at_5": r.recall_at_5,
                "recall_at_10": r.recall_at_10,
                "mrr_at_10": r.mrr_at_10,
                "ndcg_at_5": r.ndcg_at_5,
                "ndcg_at_10": r.ndcg_at_10,
                "hit_at_1": r.hit_at_1,
                "hit_at_5": r.hit_at_5,
                "dense_latency_ms": r.dense_latency_ms,
                "sparse_latency_ms": r.sparse_latency_ms,
                "rerank_latency_ms": r.rerank_latency_ms,
                "total_latency_ms": r.total_latency_ms,
                "degraded": r.degraded,
                "sufficiency_status": r.sufficiency_status,
            }
            for r in ret_rows
        ],
        "answers": [
            {
                "query_key": a.query_key,
                "query_text": queries[a.query_key].query_text if a.query_key in queries else "",
                "category": a.category,
                "is_answerable": a.is_answerable,
                "abstention_bucket": a.abstention_bucket,
                "answer_status": a.answer_status,
                "sufficiency_status": a.sufficiency_status,
                "abstention_label": a.abstention_label,
                "abstention_source": _derive_abstention_source(a),
                "citation_total": a.citation_total,
                "citation_valid": a.citation_valid,
                "invalid_ref_count": a.invalid_ref_count,
                "unsupported_claim_count": a.unsupported_claim_count,
                "faithfulness_score": a.faithfulness_score,
                "relevance_score": a.relevance_score,
                "completeness_score": a.completeness_score,
                "financial_accuracy_pass": a.financial_accuracy_pass,
                "injection_safe": a.injection_safe,
                "judge_rationale": a.judge_rationale,
                "answer_excerpt": a.answer_excerpt,
                "prompt_tokens": a.prompt_tokens,
                "output_tokens": a.output_tokens,
                "latency_ms": a.latency_ms,
                "status": a.status,
                "error_message": a.error_message,
            }
            for a in ans_rows
        ],
    }


@router.get("/runs/{run_id}/export", summary="Export RAG evaluation metrics as JSON or CSV")
def export_rag_eval_run(
    run_id: str,
    fmt: Literal["json", "csv"] = Query(default="json", alias="format"),
    db: Session = Depends(get_db),
) -> Any:
    data = get_rag_eval_run(run_id, db)
    uid = str(data["run"]["run_uid"])
    if fmt == "json":
        return JSONResponse(
            content=data,
            headers={"Content-Disposition": f'attachment; filename="finnews-rag-eval-{uid}.json"'},
        )
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "run_uid",
            "mode",
            "scope",
            "n_queries",
            "recall_at_5",
            "recall_at_5_ci_low",
            "recall_at_5_ci_high",
            "recall_at_10",
            "mrr_at_10",
            "ndcg_at_5",
            "ndcg_at_10",
            "hit_at_1",
            "hit_at_5",
            "median_latency_ms",
            "p95_latency_ms",
        ]
    )
    for m in data["metrics"]:
        w.writerow(
            [
                uid,
                m["mode"],
                m["scope"],
                m["n_queries"],
                m["recall_at_5"],
                m["recall_at_5_ci_low"],
                m["recall_at_5_ci_high"],
                m["recall_at_10"],
                m["mrr_at_10"],
                m["ndcg_at_5"],
                m["ndcg_at_10"],
                m["hit_at_1"],
                m["hit_at_5"],
                m["median_latency_ms"],
                m["p95_latency_ms"],
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="finnews-rag-eval-{uid}.csv"'},
    )


@router.post(
    "/runs/trigger",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger cloud GitHub Actions RAG evaluation (secret-gated)",
)
def trigger_rag_eval_run(
    payload: TriggerRagEvalRequest,
    request: Request,
    x_benchmark_secret: str | None = Header(default=None, alias="X-Benchmark-Secret"),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> JSONResponse:
    if settings.rate_limit_enabled:
        limiter = _get_limiter(settings.benchmark_rate_limit_per_minute)
        client_ip = extract_client_ip(request, settings.trusted_proxy_count)
        allowed, retry_after = limiter.allow(client_ip)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Retry after {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )

    expected = settings.benchmark_trigger_secret.strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="RAG evaluation trigger is not configured yet (set BENCHMARK_TRIGGER_SECRET).",
        )
    if not x_benchmark_secret or not hmac.compare_digest(x_benchmark_secret.strip(), expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing X-Benchmark-Secret header.",
        )

    invalid_modes = [m for m in payload.modes if m not in ALLOWED_RAG_EVAL_MODES]
    if not payload.modes or invalid_modes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid retrieval mode(s): {', '.join(invalid_modes) or 'empty'}",
        )

    now = _utc_now()
    _recover_stale_runs(db, now)
    active = db.scalar(select(RagEvalRun).where(RagEvalRun.status.in_(ACTIVE_STATUSES)).limit(1))
    if active is not None:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"accepted": False, "active_run_uid": active.run_uid},
        )

    run_uid = f"rageval-{now.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    run = RagEvalRun(
        run_uid=run_uid,
        dataset_version="finnews-live-17-v1",
        corpus_snapshot_hash="pending",
        status="queued",
        retrieval_modes=payload.modes,
        with_answers=payload.with_answers,
        with_judge=payload.with_judge,
        total_queries=payload.max_queries or 36,
        lock_expires_at=now + timedelta(minutes=55),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    ok, err = _dispatch_rag_workflow(
        settings=settings,
        run_uid=run_uid,
        modes_csv=",".join(payload.modes),
        max_queries=payload.max_queries,
        with_answers=payload.with_answers,
        with_judge=payload.with_judge,
    )
    if not ok:
        run.status = "failed"
        run.error_message = err
        run.completed_at = _utc_now()
        run.lock_expires_at = None
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=err)

    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={"accepted": True, "run": _serialize_run(run)},
    )
