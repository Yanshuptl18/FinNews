"""Public read/export & secret-gated cloud benchmark coordinator APIs (zero ML on Render)."""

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
from app.models.benchmark import (
    BenchmarkError,
    BenchmarkMetric,
    BenchmarkModel,
    BenchmarkPrediction,
    BenchmarkRun,
)

router = APIRouter(prefix="/benchmark", tags=["Benchmark"])

CANDIDATE_MODEL_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "model_key": "existing_lexicon",
        "model_id": "finnews-lexicon-v1",
        "display_name": "Existing FinNews (lexicon-v1)",
        "model_type": "lexicon",
        "three_class": True,
        "license": "FinNews internal",
        "eligible_default": True,
    },
    {
        "model_key": "prosus_finbert",
        "model_id": "ProsusAI/finbert",
        "display_name": "ProsusAI FinBERT",
        "model_type": "transformer",
        "three_class": True,
        "license": "cc-by-nc-sa-4.0",
        "eligible_default": True,
    },
    {
        "model_key": "finbert_tone",
        "model_id": "yiyanghkust/finbert-tone",
        "display_name": "FinBERT Tone",
        "model_type": "transformer",
        "three_class": True,
        "license": "See Hugging Face repo",
        "eligible_default": True,
    },
    {
        "model_key": "cardiff_roberta",
        "model_id": "cardiffnlp/twitter-roberta-base-sentiment-latest",
        "display_name": "CardiffNLP RoBERTa",
        "model_type": "transformer",
        "three_class": True,
        "license": "cc-by-4.0",
        "eligible_default": True,
    },
    {
        "model_key": "siebert_roberta",
        "model_id": "siebert/sentiment-roberta-large-english",
        "display_name": "Siebert RoBERTa-Large (binary)",
        "model_type": "transformer",
        "three_class": False,
        "license": "See Hugging Face repo",
        "eligible_default": True,
    },
    {
        "model_key": "gemini-3.5-flash-lite",
        "model_id": "gemini-3.5-flash-lite",
        "display_name": "Gemini 3.5 Flash-Lite",
        "model_type": "gemini_cloud",
        "three_class": True,
        "license": "Google Gemini API free tier",
        "eligible_default": True,
    },
    {
        "model_key": "gemini-3.8-flash",
        "model_id": "gemini-3.8-flash",
        "display_name": "Gemini 3.8 Flash",
        "model_type": "gemini_cloud",
        "three_class": True,
        "license": "Google Gemini API free tier",
        "eligible_default": False,
    },
    {
        "model_key": "gemini-4-hydrogen",
        "model_id": "gemini-4-hydrogen",
        "display_name": "Gemini 4 Hydrogen",
        "model_type": "gemini_cloud",
        "three_class": True,
        "license": "Google Gemini API free tier",
        "eligible_default": False,
    },
)

STAGE_SAMPLE_COUNTS: dict[str, int] = {
    "smoke10": 10,
    "pilot30": 30,
    "full450": 450,
    "finnews17": 17,
}

ACTIVE_RUN_STATUSES = ("queued", "running")
_CATALOG_BY_KEY = {m["model_key"]: m for m in CANDIDATE_MODEL_CATALOG}
_trigger_limiters: dict[int, SlidingWindowLimiter] = {}


def _get_limiter(rpm: int) -> SlidingWindowLimiter:
    limiter = _trigger_limiters.get(rpm)
    if limiter is None:
        limiter = SlidingWindowLimiter(max_requests=rpm, window_seconds=60)
        _trigger_limiters[rpm] = limiter
    return limiter


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _recover_stale_runs(db: Session, now: datetime) -> None:
    null_lock_cutoff = now - timedelta(minutes=65)
    stale = db.scalars(
        select(BenchmarkRun).where(
            BenchmarkRun.status.in_(ACTIVE_RUN_STATUSES),
            (
                (BenchmarkRun.lock_expires_at.is_not(None) & (BenchmarkRun.lock_expires_at < now))
                | (
                    BenchmarkRun.lock_expires_at.is_(None)
                    & (BenchmarkRun.updated_at < null_lock_cutoff)
                )
            ),
        )
    ).all()
    for row in stale:
        row.status = "stale_recovered"
        row.completed_at = now
        row.error_message = (
            row.error_message or "Benchmark run exceeded lock timeout and was recovered."
        )
    if stale:
        db.commit()


def _serialize_run(run: BenchmarkRun) -> dict[str, Any]:
    progress_pct = 0.0
    if run.total_samples > 0:
        progress_pct = round(min(100.0, (run.completed_samples / run.total_samples) * 100.0), 1)
    duration_s: float | None = None
    if run.started_at:
        end_ts = run.completed_at or _utc_now()
        s = run.started_at.replace(tzinfo=UTC) if run.started_at.tzinfo is None else run.started_at
        e = end_ts.replace(tzinfo=UTC) if end_ts.tzinfo is None else end_ts
        duration_s = round(max(0.0, (e - s).total_seconds()), 1)
    return {
        "id": run.id,
        "run_uid": run.run_uid,
        "stage": run.stage,
        "dataset_id": run.dataset_id,
        "dataset_hash": run.dataset_hash,
        "code_version": run.code_version,
        "status": run.status,
        "execution_backend": run.execution_backend,
        "selected_models": run.selected_models,
        "current_model": run.current_model,
        "total_samples": run.total_samples,
        "completed_samples": run.completed_samples,
        "progress_percent": progress_pct,
        "successful_predictions": run.successful_predictions,
        "failed_predictions": run.failed_predictions,
        "api_quota_errors": run.api_quota_errors,
        "resumed_from_run_id": run.resumed_from_run_id,
        "workflow_run_id": run.workflow_run_id,
        "error_message": run.error_message,
        "notes": run.notes,
        "duration_seconds": duration_s,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "updated_at": run.updated_at.isoformat() if run.updated_at else None,
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }


def _serialize_model(m: BenchmarkModel) -> dict[str, Any]:
    total = m.successful_predictions + m.failed_predictions
    success_rate = round((m.successful_predictions / total) * 100.0, 1) if total > 0 else None
    return {
        "model_key": m.model_key,
        "model_id": m.model_id,
        "display_name": m.display_name,
        "model_version": m.model_version,
        "model_type": m.model_type,
        "three_class": m.three_class,
        "status": m.status,
        "samples_completed": m.samples_completed,
        "samples_total": m.samples_total,
        "successful_predictions": m.successful_predictions,
        "failed_predictions": m.failed_predictions,
        "success_rate_percent": success_rate,
        "api_quota_errors": m.api_quota_errors,
        "prompt_tokens": m.prompt_tokens,
        "output_tokens": m.output_tokens,
        "total_tokens": m.total_tokens,
        "peak_ram_mb": m.peak_ram_mb,
        "download_size_mb": m.download_size_mb,
        "load_time_seconds": m.load_time_seconds,
        "cost_inr": m.cost_inr,
        "license": m.license,
        "error_message": m.error_message,
        "started_at": m.started_at.isoformat() if m.started_at else None,
        "completed_at": m.completed_at.isoformat() if m.completed_at else None,
    }


def _serialize_metric(mt: BenchmarkMetric) -> dict[str, Any]:
    return {
        "model_key": mt.model_key,
        "split_name": mt.split_name,
        "n_samples": mt.n_samples,
        "accuracy": mt.accuracy,
        "macro_precision": mt.macro_precision,
        "macro_recall": mt.macro_recall,
        "macro_f1": mt.macro_f1,
        "macro_f1_ci_low": mt.macro_f1_ci_low,
        "macro_f1_ci_high": mt.macro_f1_ci_high,
        "weighted_f1": mt.weighted_f1,
        "balanced_accuracy": mt.balanced_accuracy,
        "mcc": mt.mcc,
        "pos_f1": mt.pos_f1,
        "neg_f1": mt.neg_f1,
        "neu_f1": mt.neu_f1,
        "median_latency_ms": mt.median_latency_ms,
        "p95_latency_ms": mt.p95_latency_ms,
        "roc_auc_ovr": mt.roc_auc_ovr,
        "log_loss": mt.log_loss,
        "brier_score": mt.brier_score,
        "ece": mt.ece,
        "confusion_matrix": mt.confusion_matrix,
        "per_class": mt.per_class,
        "pairwise_stats": mt.pairwise_stats,
    }


class TriggerBenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: Literal["smoke10", "pilot30", "full450", "finnews17"] = "smoke10"
    models: list[str] = Field(default_factory=list, max_length=12)
    resume_from_run_id: int | None = Field(default=None, ge=1)
    confirm_full_450_quota: bool = False


def _verify_trigger_secret(provided: str | None, configured: str) -> None:
    expected = configured.strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Cloud benchmark triggering is not enabled yet. Set BENCHMARK_TRIGGER_SECRET "
                "and GITHUB_DISPATCH_TOKEN in Render Dashboard."
            ),
        )
    if not provided or not hmac.compare_digest(provided.strip(), expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing X-Benchmark-Secret authorization header.",
        )


def _dispatch_benchmark_workflow(
    *,
    settings: Settings,
    run_uid: str,
    stage: str,
    models_csv: str,
    resume_run_uid: str = "",
) -> tuple[bool, str | None]:
    token = settings.github_dispatch_token.strip()
    if not token:
        return False, "GITHUB_DISPATCH_TOKEN is not configured on Render."
    url = (
        f"https://api.github.com/repos/{settings.github_repo_slug}"
        f"/actions/workflows/{settings.github_benchmark_workflow}/dispatches"
    )
    payload = {
        "ref": "main",
        "inputs": {
            "run_uid": run_uid,
            "stage": stage,
            "models": models_csv,
            "resume_run_uid": resume_run_uid,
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


@router.get("/overview", summary="Cloud benchmark overview, catalog, and latest run summary")
def benchmark_overview(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = _utc_now()
    try:
        _recover_stale_runs(db, now)
        latest = db.scalar(
            select(BenchmarkRun)
            .order_by(desc(BenchmarkRun.created_at), desc(BenchmarkRun.id))
            .limit(1)
        )
        active = db.scalar(
            select(BenchmarkRun).where(BenchmarkRun.status.in_(ACTIVE_RUN_STATUSES)).limit(1)
        )
        models_rows = (
            db.scalars(
                select(BenchmarkModel).where(BenchmarkModel.run_id == latest.id)
            ).all()
            if latest
            else []
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Benchmark tables are temporarily unavailable.",
        ) from exc

    evaluated_ok = sum(
        1 for m in models_rows if m.status in ("completed", "completed_binary_only")
    )
    failed_cnt = sum(
        1
        for m in models_rows
        if m.status
        in ("failed", "blocked_unavailable", "permission_denied", "billing_required")
    )
    pending_cnt = sum(
        1
        for m in models_rows
        if m.status
        in (
            "pending",
            "running",
            "blocked_no_api_key",
            "quota_exhausted",
            "daily_quota_exhausted",
            "partial",
        )
    )

    return {
        "trigger_configured": bool(
            settings.benchmark_trigger_secret.strip() and settings.github_dispatch_token.strip()
        ),
        "secret_gate_configured": bool(settings.benchmark_trigger_secret.strip()),
        "github_dispatch_configured": bool(settings.github_dispatch_token.strip()),
        "execution_architecture": (
            "Vercel UI -> Render Coordinator -> GitHub Actions Cloud Worker -> Neon PostgreSQL"
        ),
        "transformers_on_render": False,
        "paid_fallback_enabled": False,
        "candidate_models": list(CANDIDATE_MODEL_CATALOG),
        "stages": STAGE_SAMPLE_COUNTS,
        "summary": {
            "total_candidate_models": len(CANDIDATE_MODEL_CATALOG),
            "successfully_evaluated_models": evaluated_ok,
            "pending_or_blocked_models": pending_cnt,
            "failed_models": failed_cnt,
            "dataset_size": 450,
            "latest_benchmark_date": latest.created_at.isoformat() if latest else None,
            "latest_benchmark_status": latest.status if latest else "none",
            "is_running": active is not None,
        },
        "latest_run": _serialize_run(latest) if latest else None,
    }


@router.get("/runs", summary="List historical cloud sentiment benchmark runs")
def list_benchmark_runs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _recover_stale_runs(db, _utc_now())
    rows = db.scalars(
        select(BenchmarkRun)
        .order_by(desc(BenchmarkRun.created_at), desc(BenchmarkRun.id))
        .limit(limit)
    ).all()
    return {"items": [_serialize_run(r) for r in rows], "total": len(rows)}


@router.get("/runs/{run_id}", summary="Get full status, models, and metrics for a benchmark run")
def get_benchmark_run(
    run_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _recover_stale_runs(db, _utc_now())
    run: BenchmarkRun | None = None
    if run_id.isdigit():
        run = db.get(BenchmarkRun, int(run_id))
    if run is None:
        run = db.scalar(select(BenchmarkRun).where(BenchmarkRun.run_uid == run_id))
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Benchmark run not found."
        )

    models_rows = db.scalars(
        select(BenchmarkModel)
        .where(BenchmarkModel.run_id == run.id)
        .order_by(BenchmarkModel.id)
    ).all()
    metrics_rows = db.scalars(
        select(BenchmarkMetric)
        .where(BenchmarkMetric.run_id == run.id)
        .order_by(BenchmarkMetric.id)
    ).all()
    return {
        "run": _serialize_run(run),
        "models": [_serialize_model(m) for m in models_rows],
        "metrics": [_serialize_metric(mt) for mt in metrics_rows],
    }


@router.get("/runs/{run_id}/errors", summary="List sample-level errors for a benchmark run")
def get_benchmark_errors(
    run_id: str,
    model_key: str | None = Query(default=None, max_length=64),
    error_category: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run: BenchmarkRun | None = db.get(BenchmarkRun, int(run_id)) if run_id.isdigit() else None
    if run is None:
        run = db.scalar(select(BenchmarkRun).where(BenchmarkRun.run_uid == run_id))
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Benchmark run not found."
        )

    stmt = select(BenchmarkError).where(BenchmarkError.run_id == run.id)
    if model_key:
        stmt = stmt.where(BenchmarkError.model_key == model_key.strip())
    if error_category:
        stmt = stmt.where(BenchmarkError.error_category == error_category.strip())
    rows = db.scalars(stmt.order_by(BenchmarkError.id).limit(limit)).all()
    return {
        "run_id": run.id,
        "run_uid": run.run_uid,
        "total": len(rows),
        "items": [
            {
                "model_key": e.model_key,
                "sample_id": e.sample_id,
                "sample_text": e.sample_text,
                "true_label": e.true_label,
                "predicted_label": e.predicted_label,
                "error_category": e.error_category,
                "probabilities": e.probabilities,
                "rationale": e.rationale,
            }
            for e in rows
        ],
    }


@router.get(
    "/runs/{run_id}/predictions",
    summary="Inspect sample-level predictions & disagreements",
)
def get_benchmark_predictions(
    run_id: str,
    model_key: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run: BenchmarkRun | None = db.get(BenchmarkRun, int(run_id)) if run_id.isdigit() else None
    if run is None:
        run = db.scalar(select(BenchmarkRun).where(BenchmarkRun.run_uid == run_id))
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Benchmark run not found."
        )

    stmt = select(BenchmarkPrediction).where(BenchmarkPrediction.run_id == run.id)
    if model_key:
        stmt = stmt.where(BenchmarkPrediction.model_key == model_key.strip())
    rows = db.scalars(
        stmt.order_by(BenchmarkPrediction.sample_id, BenchmarkPrediction.model_key).limit(limit)
    ).all()
    return {
        "run_id": run.id,
        "run_uid": run.run_uid,
        "total": len(rows),
        "items": [
            {
                "model_key": p.model_key,
                "sample_id": p.sample_id,
                "true_label": p.true_label,
                "predicted_label": p.predicted_label,
                "is_correct": p.is_correct,
                "latency_ms": p.latency_ms,
                "probabilities": p.probabilities,
                "evidence_phrase": p.evidence_phrase,
                "rationale": p.rationale,
                "status": p.status,
                "error_category": p.error_category,
            }
            for p in rows
        ],
    }


@router.get("/runs/{run_id}/export", summary="Export benchmark metrics as JSON or CSV")
def export_benchmark_run(
    run_id: str,
    fmt: Literal["json", "csv"] = Query(default="json", alias="format"),
    db: Session = Depends(get_db),
) -> Any:
    data = get_benchmark_run(run_id, db)
    uid = str(data["run"]["run_uid"])
    if fmt == "json":
        return JSONResponse(
            content=data,
            headers={"Content-Disposition": f'attachment; filename="finnews-benchmark-{uid}.json"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "run_uid",
            "model_key",
            "split_name",
            "n_samples",
            "accuracy",
            "macro_precision",
            "macro_recall",
            "macro_f1",
            "macro_f1_ci_low",
            "macro_f1_ci_high",
            "weighted_f1",
            "balanced_accuracy",
            "mcc",
            "pos_f1",
            "neg_f1",
            "neu_f1",
            "median_latency_ms",
            "p95_latency_ms",
            "roc_auc_ovr",
            "log_loss",
            "brier_score",
            "ece",
        ]
    )
    for m in data["metrics"]:
        writer.writerow(
            [
                uid,
                m["model_key"],
                m["split_name"],
                m["n_samples"],
                m["accuracy"],
                m["macro_precision"],
                m["macro_recall"],
                m["macro_f1"],
                m["macro_f1_ci_low"],
                m["macro_f1_ci_high"],
                m["weighted_f1"],
                m["balanced_accuracy"],
                m["mcc"],
                m["pos_f1"],
                m["neg_f1"],
                m["neu_f1"],
                m["median_latency_ms"],
                m["p95_latency_ms"],
                m["roc_auc_ovr"],
                m["log_loss"],
                m["brier_score"],
                m["ece"],
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="finnews-benchmark-{uid}.csv"'},
    )


@router.post(
    "/runs/trigger",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger a cloud GitHub Actions sentiment benchmark (secret-gated)",
)
def trigger_benchmark_run(
    payload: TriggerBenchmarkRequest,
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
                detail=f"Benchmark trigger rate limit exceeded. Retry after {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )

    _verify_trigger_secret(x_benchmark_secret, settings.benchmark_trigger_secret)

    # Validate selected models strictly against allow-listed catalog.
    selected = (
        [m.strip() for m in payload.models if m.strip()]
        if payload.models
        else [m["model_key"] for m in CANDIDATE_MODEL_CATALOG if m["eligible_default"]]
    )
    unknown = [m for m in selected if m not in _CATALOG_BY_KEY]
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported model key(s): {', '.join(unknown)}",
        )
    if (
        payload.stage == "full450"
        and any(m.startswith("gemini-") for m in selected)
        and not payload.confirm_full_450_quota
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit quota confirmation required before full450 Gemini evaluation.",
        )

    now = _utc_now()
    _recover_stale_runs(db, now)
    active = db.scalar(
        select(BenchmarkRun).where(BenchmarkRun.status.in_(ACTIVE_RUN_STATUSES)).limit(1)
    )
    if active is not None:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "accepted": False,
                "reason": "already_running",
                "message": "Another benchmark run is currently active.",
                "active_run_uid": active.run_uid,
            },
        )

    resume_uid = ""
    if payload.resume_from_run_id is not None:
        prev = db.get(BenchmarkRun, payload.resume_from_run_id)
        if prev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="resume_from_run_id not found.",
            )
        resume_uid = prev.run_uid

    run_uid = f"bench-{now.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    per_model = STAGE_SAMPLE_COUNTS[payload.stage]
    run = BenchmarkRun(
        run_uid=run_uid,
        stage=payload.stage,
        dataset_id=(
            "finnews_corpus_17"
            if payload.stage == "finnews17"
            else "zeroshot/twitter-financial-news-sentiment:val450"
        ),
        dataset_hash="tfns-450-seed42-v1",
        code_version=settings.app_version,
        status="queued",
        execution_backend="github_actions_worker",
        selected_models=selected,
        total_samples=per_model * len(selected),
        completed_samples=0,
        resumed_from_run_id=payload.resume_from_run_id,
        lock_expires_at=now + timedelta(minutes=settings.benchmark_lock_timeout_minutes),
    )
    db.add(run)
    db.flush()

    for mkey in selected:
        meta = _CATALOG_BY_KEY[mkey]
        db.add(
            BenchmarkModel(
                run_id=run.id,
                model_key=mkey,
                model_id=meta["model_id"],
                display_name=meta["display_name"],
                model_type=meta["model_type"],
                three_class=bool(meta["three_class"]),
                status="pending",
                samples_completed=0,
                samples_total=per_model,
                license=meta["license"],
                cost_inr=0.0,
            )
        )
    db.commit()
    db.refresh(run)

    ok, err = _dispatch_benchmark_workflow(
        settings=settings,
        run_uid=run_uid,
        stage=payload.stage,
        models_csv=",".join(selected),
        resume_run_uid=resume_uid,
    )
    if not ok:
        run.status = "failed"
        run.error_message = err
        run.completed_at = _utc_now()
        run.lock_expires_at = None
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=err or "Could not dispatch GitHub Actions benchmark workflow.",
        )

    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={
            "accepted": True,
            "message": "Cloud benchmark dispatched to GitHub Actions worker.",
            "run": _serialize_run(run),
        },
    )
