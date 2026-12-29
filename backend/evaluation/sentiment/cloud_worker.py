"""Phase 18 cloud sentiment benchmark worker (runs on GitHub Actions, NOT Render/PC).

Features:
- `--import-phase16`: idempotently imports real measured Phase 16 results (`results.json`
  + `error_analysis.json`) into Neon `benchmark_*` tables so `/benchmark` displays real data.
- `--run-uid ... --stage ... --models ...`: executes selected lexicon, Transformer, and/or
  Gemini free-tier models on the GitHub Actions hosted runner, persisting live progress,
  deduplicated predictions, metrics, errors, and resource measurements to Neon PostgreSQL.
- Zero changes to production `sentiment_results` or `documents`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

EVAL_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EVAL_DIR.parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from gemini_benchmark import (  # noqa: E402
    GEMINI_API_BASE,
    PROMPT_VERSION,
    GeminiBenchmarkError,
    call_gemini_generate,
    get_model_profile,
)
from metrics import (  # noqa: E402
    LABELS_2,
    LABELS_3,
    bootstrap_macro_f1_ci,
    compute_classification_metrics,
    holm_bonferroni,
    mcnemar_test,
    paired_bootstrap_delta_macro_f1,
)
from models import (  # noqa: E402
    HF_MODEL_SPECS,
    ExistingLexiconWrapper,
    TransformersSentimentWrapper,
)
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db.session import dispose_engine, get_session_factory  # noqa: E402
from app.models.benchmark import (  # noqa: E402
    BenchmarkError,
    BenchmarkMetric,
    BenchmarkModel,
    BenchmarkPrediction,
    BenchmarkRun,
)

DATA_DIR = EVAL_DIR / "data"
CACHE_DIR = EVAL_DIR / "hf_cache"
TFNS_PATH = DATA_DIR / "tfns_splits_450.json"
FINNEWS17_PATH = DATA_DIR / "finnews_corpus_17.json"
PHASE16_RESULTS_PATH = EVAL_DIR / "results.json"
PHASE16_ERRORS_PATH = EVAL_DIR / "error_analysis.json"

STAGE_COUNTS = {"smoke10": 10, "pilot30": 30, "full450": 450, "finnews17": 17}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _error_category(true_label: str, pred_label: str) -> str:
    return f"{true_label}_as_{pred_label}"


def _dataset_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _upsert_metric(
    session: Session,
    *,
    run_id: int,
    model_key: str,
    split_name: str,
    metrics: dict[str, Any],
    ci: dict[str, Any] | None = None,
    median_ms: float | None = None,
    p95_ms: float | None = None,
    pairwise_stats: list[dict[str, Any]] | None = None,
) -> None:
    existing = session.scalar(
        select(BenchmarkMetric).where(
            BenchmarkMetric.run_id == run_id,
            BenchmarkMetric.model_key == model_key,
            BenchmarkMetric.split_name == split_name,
        )
    )
    pc = metrics.get("per_class") or {}
    payload = {
        "n_samples": int(metrics["n_samples"]),
        "accuracy": float(metrics["accuracy"]),
        "macro_precision": float(metrics["macro_precision"]),
        "macro_recall": float(metrics["macro_recall"]),
        "macro_f1": float(metrics["macro_f1"]),
        "macro_f1_ci_low": float(ci["ci_95_low"]) if ci else None,
        "macro_f1_ci_high": float(ci["ci_95_high"]) if ci else None,
        "weighted_f1": float(metrics["weighted_f1"]),
        "balanced_accuracy": float(metrics["balanced_accuracy"]),
        "mcc": float(metrics["mcc"]),
        "pos_f1": float(pc["positive"]["f1"]) if "positive" in pc else None,
        "neg_f1": float(pc["negative"]["f1"]) if "negative" in pc else None,
        "neu_f1": float(pc["neutral"]["f1"]) if "neutral" in pc else None,
        "median_latency_ms": median_ms,
        "p95_latency_ms": p95_ms,
        "roc_auc_ovr": metrics.get("roc_auc_ovr"),
        "log_loss": metrics.get("log_loss"),
        "brier_score": metrics.get("brier_score"),
        "ece": metrics.get("ece"),
        "confusion_matrix": metrics.get("confusion_matrix") or {},
        "per_class": pc,
        "pairwise_stats": pairwise_stats or [],
    }
    if existing is None:
        session.add(
            BenchmarkMetric(
                run_id=run_id,
                model_key=model_key,
                split_name=split_name,
                **payload,
            )
        )
    else:
        for k, v in payload.items():
            setattr(existing, k, v)


def import_phase16_results(session: Session) -> dict[str, Any]:
    """Idempotently import measured Phase 16 results.json into Neon benchmark_* tables."""
    uid = "phase16-baseline-tfns450"
    existing = session.scalar(select(BenchmarkRun).where(BenchmarkRun.run_uid == uid))
    if existing is not None:
        return {"status": "already_imported", "run_id": existing.id, "run_uid": uid}

    p16 = json.loads(PHASE16_RESULTS_PATH.read_text(encoding="utf-8"))
    errs_all = (
        json.loads(PHASE16_ERRORS_PATH.read_text(encoding="utf-8"))
        if PHASE16_ERRORS_PATH.exists()
        else {}
    )
    gen_at = datetime.fromisoformat(p16["generated_at"])
    model_keys = list(p16["models"].keys())
    run = BenchmarkRun(
        run_uid=uid,
        stage="full450",
        dataset_id="zeroshot/twitter-financial-news-sentiment:val450",
        dataset_hash=_dataset_sha256(TFNS_PATH) if TFNS_PATH.exists() else "tfns-450-seed42",
        code_version="2a41933",
        status="completed",
        execution_backend="phase16_imported",
        selected_models=model_keys,
        total_samples=450 * 4 + 300,
        completed_samples=450 * 4 + 300,
        successful_predictions=450 * 4 + 300,
        failed_predictions=0,
        api_quota_errors=0,
        notes="Imported real measured Phase 16 benchmark (CPU baseline + MIT dataset n=450).",
        started_at=gen_at,
        completed_at=gen_at,
    )
    session.add(run)
    session.flush()

    pairwise = p16.get("pairwise_comparisons") or []
    for mkey, mdata in p16["models"].items():
        status = mdata.get("status", "failed")
        res_info = mdata.get("resources") or {}
        is_3c = bool(mdata.get("three_class", True))
        done_n = 450 if status == "completed" else (300 if status == "completed_binary_only" else 0)
        session.add(
            BenchmarkModel(
                run_id=run.id,
                model_key=mkey,
                model_id=mdata.get("hf_id") or mkey,
                display_name=mdata.get("display_name") or mkey,
                model_version=mdata.get("hf_id") or mkey,
                model_type=(
                    "lexicon"
                    if mkey == "existing_lexicon"
                    else ("gemini_cloud" if mkey == "gemini_cloud" else "transformer")
                ),
                three_class=is_3c,
                status=status,
                samples_completed=done_n,
                samples_total=450 if is_3c else 300,
                successful_predictions=done_n,
                failed_predictions=0,
                peak_ram_mb=res_info.get("rss_after_bench_mb"),
                download_size_mb=mdata.get("download_size_mb"),
                load_time_seconds=mdata.get("load_time_seconds"),
                cost_inr=0.0,
                license=mdata.get("license"),
                error_message=mdata.get("reason"),
                started_at=gen_at,
                completed_at=gen_at,
            )
        )
        if status == "completed" and mdata.get("metrics_full_450"):
            _upsert_metric(
                session,
                run_id=run.id,
                model_key=mkey,
                split_name="full_450",
                metrics=mdata["metrics_full_450"],
                ci=mdata.get("bootstrap_ci"),
                median_ms=res_info.get("batch1_median_ms"),
                p95_ms=res_info.get("batch1_p95_ms"),
                pairwise_stats=[
                    p for p in pairwise if p["model_a"] == mkey or p["model_b"] == mkey
                ],
            )
            if mdata.get("metrics_test_split"):
                _upsert_metric(
                    session,
                    run_id=run.id,
                    model_key=mkey,
                    split_name="test_69",
                    metrics=mdata["metrics_test_split"],
                    median_ms=res_info.get("batch1_median_ms"),
                    p95_ms=res_info.get("batch1_p95_ms"),
                )
        elif status == "completed_binary_only" and mdata.get("metrics_binary_subset"):
            _upsert_metric(
                session,
                run_id=run.id,
                model_key=mkey,
                split_name="binary_300",
                metrics=mdata["metrics_binary_subset"],
                ci=mdata.get("bootstrap_ci_binary"),
                median_ms=res_info.get("batch1_median_ms"),
                p95_ms=res_info.get("batch1_p95_ms"),
            )

        for err in (errs_all.get(mkey) or [])[:40]:
            session.add(
                BenchmarkError(
                    run_id=run.id,
                    model_key=mkey,
                    sample_id=str(err["sample_id"]),
                    sample_text=str(err["text"]),
                    true_label=str(err["true"]),
                    predicted_label=str(err["pred"]),
                    error_category=_error_category(str(err["true"]), str(err["pred"])),
                    probabilities=err.get("probs"),
                )
            )

    session.commit()
    return {"status": "imported", "run_id": run.id, "run_uid": uid}


def _load_dataset_rows(stage: str) -> tuple[list[dict[str, Any]], set[str], str, str]:
    if stage == "finnews17":
        docs = json.loads(FINNEWS17_PATH.read_text(encoding="utf-8"))
        rows = [
            {
                "sample_id": f"fn-{d['id']}",
                "text": f"{d['title']}. {d['excerpt']}".strip(),
                "label": None,
            }
            for d in docs
        ]
        return rows, set(), "finnews_corpus_17", _dataset_sha256(FINNEWS17_PATH)

    ds = json.loads(TFNS_PATH.read_text(encoding="utf-8"))
    splits = ds["splits"]
    full_rows = splits["dev"] + splits["val"] + splits["test"]
    test_ids = {str(r["sample_id"]) for r in splits["test"]}
    n = STAGE_COUNTS[stage]
    if n >= len(full_rows):
        return full_rows, test_ids, f"tfns:{stage}", _dataset_sha256(TFNS_PATH)
    # Interleave positive / negative / neutral so smoke10 & pilot30 are balanced.
    by_label: dict[str, list[dict[str, Any]]] = {
        lbl: [r for r in full_rows if r["label"] == lbl] for lbl in LABELS_3
    }
    interleaved: list[dict[str, Any]] = []
    max_len = max(len(v) for v in by_label.values())
    for i in range(max_len):
        for lbl in LABELS_3:
            if i < len(by_label[lbl]):
                interleaved.append(by_label[lbl][i])
    return interleaved[:n], test_ids, f"tfns:{stage}", _dataset_sha256(TFNS_PATH)


def _get_or_create_run(
    session: Session,
    *,
    run_uid: str,
    stage: str,
    model_keys: list[str],
    dataset_id: str,
    dataset_hash: str,
    per_model_count: int,
    workflow_run_id: str | None,
    lock_minutes: int = 95,
) -> BenchmarkRun:
    now = _utc_now()
    run = session.scalar(select(BenchmarkRun).where(BenchmarkRun.run_uid == run_uid))
    if run is None:
        run = BenchmarkRun(
            run_uid=run_uid,
            stage=stage,
            dataset_id=dataset_id,
            dataset_hash=dataset_hash,
            code_version=os.environ.get("GITHUB_SHA", "local")[:12],
            status="running",
            execution_backend="github_actions_worker",
            selected_models=model_keys,
            total_samples=per_model_count * len(model_keys),
            workflow_run_id=workflow_run_id,
            lock_expires_at=now + timedelta(minutes=lock_minutes),
            started_at=now,
        )
        session.add(run)
        session.flush()
    else:
        run.status = "running"
        run.started_at = run.started_at or now
        run.lock_expires_at = now + timedelta(minutes=lock_minutes)
        run.workflow_run_id = workflow_run_id or run.workflow_run_id
    return run


def _refresh_lock(run: BenchmarkRun, lock_minutes: int = 95) -> None:
    run.lock_expires_at = _utc_now() + timedelta(minutes=lock_minutes)


def _load_reusable_predictions(
    session: Session,
    *,
    reuse_run_uids: list[str],
    model_key: str,
    dataset_hash: str,
    valid_sample_ids: set[str],
) -> dict[str, BenchmarkPrediction]:
    """Load compatible successful predictions from prior run(s) matching dataset_hash."""
    reusable: dict[str, BenchmarkPrediction] = {}
    for uid in reuse_run_uids:
        prev = session.scalar(select(BenchmarkRun).where(BenchmarkRun.run_uid == uid))
        if prev is None or prev.dataset_hash != dataset_hash:
            continue
        prev_model = session.scalar(
            select(BenchmarkModel).where(
                BenchmarkModel.run_id == prev.id, BenchmarkModel.model_key == model_key
            )
        )
        # Ensure Gemini prompt version compatibility before reusing checkpoints.
        if (
            model_key.startswith("gemini-")
            and prev_model is not None
            and prev_model.model_version
            and PROMPT_VERSION not in prev_model.model_version
        ):
            continue
        preds = session.scalars(
            select(BenchmarkPrediction).where(
                BenchmarkPrediction.run_id == prev.id,
                BenchmarkPrediction.model_key == model_key,
                BenchmarkPrediction.status == "success",
            )
        ).all()
        for p in preds:
            if (
                p.sample_id in valid_sample_ids
                and p.predicted_label
                and p.sample_id not in reusable
            ):
                reusable[p.sample_id] = p
    return reusable


def mark_run_terminal_status(run_uid: str, status: str, message: str | None = None) -> int:
    """Safely mark an active benchmark run as cancelled/failed from GH Actions cleanup."""
    if status not in ("cancelled", "failed"):
        raise ValueError(f"Unsupported terminal status: {status}")
    session = get_session_factory()()
    try:
        run = session.scalar(select(BenchmarkRun).where(BenchmarkRun.run_uid == run_uid))
        if run is None:
            print(f"No benchmark run found for run_uid={run_uid}")
            return 0
        if run.status in ("completed", "partially_completed", "failed", "cancelled"):
            print(f"Run {run_uid} already terminal: {run.status}")
            return 0
        now = _utc_now()
        run.status = status
        run.current_model = None
        run.lock_expires_at = None
        run.completed_at = now
        if message:
            run.error_message = message[:500]
        for m_row in session.scalars(
            select(BenchmarkModel).where(
                BenchmarkModel.run_id == run.id,
                BenchmarkModel.status.in_(("pending", "running")),
            )
        ).all():
            m_row.status = status
            m_row.completed_at = now
            if message and not m_row.error_message:
                m_row.error_message = message[:300]
        session.commit()
        print(f"Marked run {run_uid} as {status}")
        return 0
    finally:
        session.close()
        dispose_engine()


def _compute_and_store_pairwise(
    session: Session,
    *,
    run_id: int,
    stage: str,
    rows: list[dict[str, Any]],
    completed_three_class: list[str],
    n_bootstrap: int = 2000,
) -> None:
    if len(completed_three_class) < 2 or stage == "finnews17":
        return
    preds_by_model: dict[str, dict[str, str]] = {}
    for mkey in completed_three_class:
        p_rows = session.scalars(
            select(BenchmarkPrediction).where(
                BenchmarkPrediction.run_id == run_id,
                BenchmarkPrediction.model_key == mkey,
                BenchmarkPrediction.status == "success",
            )
        ).all()
        mapping = {p.sample_id: p.predicted_label for p in p_rows if p.predicted_label}
        if len(mapping) >= len(rows):
            preds_by_model[mkey] = mapping
    eligible = [m for m in completed_three_class if m in preds_by_model]
    if len(eligible) < 2:
        return

    y_true = [str(r["label"]) for r in rows]
    sids = [str(r["sample_id"]) for r in rows]
    pairs: list[dict[str, Any]] = []
    raw_ps: list[float] = []
    for i in range(len(eligible)):
        for j in range(i + 1, len(eligible)):
            a, b = eligible[i], eligible[j]
            pa = [preds_by_model[a][s] for s in sids]
            pb = [preds_by_model[b][s] for s in sids]
            mc = mcnemar_test(y_true, pa, pb)
            pb_ci = paired_bootstrap_delta_macro_f1(
                y_true, pa, pb, labels=LABELS_3, n_bootstrap=n_bootstrap
            )
            raw_ps.append(float(mc["p_value"]))
            pairs.append(
                {
                    "model_a": a,
                    "model_b": b,
                    "n_samples": len(sids),
                    "mcnemar": mc,
                    "paired_bootstrap_delta_macro_f1": pb_ci,
                }
            )
    for pair, p_adj in zip(pairs, holm_bonferroni(raw_ps), strict=True):
        pair["mcnemar"]["p_value_holm"] = p_adj

    for mkey in eligible:
        mt = session.scalar(
            select(BenchmarkMetric).where(
                BenchmarkMetric.run_id == run_id,
                BenchmarkMetric.model_key == mkey,
                BenchmarkMetric.split_name == stage,
            )
        )
        if mt is not None:
            mt.pairwise_stats = [
                p for p in pairs if p["model_a"] == mkey or p["model_b"] == mkey
            ]
    session.commit()


def run_cloud_benchmark(
    *,
    run_uid: str,
    stage: str,
    model_keys: list[str],
    workflow_run_id: str | None = None,
    pacing_seconds: float = 4.5,
    reuse_run_uids: list[str] | None = None,
    bootstrap_resamples: int = 2000,
) -> int:
    rows, test_ids, dataset_id, dataset_hash = _load_dataset_rows(stage)
    valid_sids = {str(r["sample_id"]) for r in rows}
    reuse_list = [u.strip() for u in (reuse_run_uids or []) if u.strip()]
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    completed_three_class: list[str] = []
    session = get_session_factory()()
    try:
        run = _get_or_create_run(
            session,
            run_uid=run_uid,
            stage=stage,
            model_keys=model_keys,
            dataset_id=dataset_id,
            dataset_hash=dataset_hash,
            per_model_count=len(rows),
            workflow_run_id=workflow_run_id,
        )
        if reuse_list:
            run.notes = f"Reusing verified checkpoints from: {', '.join(reuse_list)}"
        session.commit()

        for mkey in model_keys:
            run.current_model = mkey
            _refresh_lock(run)
            m_row = session.scalar(
                select(BenchmarkModel).where(
                    BenchmarkModel.run_id == run.id, BenchmarkModel.model_key == mkey
                )
            )
            if m_row is None:
                is_gemini = mkey.startswith("gemini-")
                is_3c = mkey != "siebert_roberta"
                m_row = BenchmarkModel(
                    run_id=run.id,
                    model_key=mkey,
                    model_id=HF_MODEL_SPECS[mkey]["hf_id"] if mkey in HF_MODEL_SPECS else mkey,
                    display_name=HF_MODEL_SPECS[mkey]["display_name"]
                    if mkey in HF_MODEL_SPECS
                    else mkey,
                    model_type=(
                        "lexicon"
                        if mkey == "existing_lexicon"
                        else ("gemini_cloud" if is_gemini else "transformer")
                    ),
                    three_class=is_3c,
                    status="running",
                    samples_total=len(rows),
                    cost_inr=0.0,
                    started_at=_utc_now(),
                )
                session.add(m_row)
            else:
                m_row.status = "running"
                m_row.started_at = m_row.started_at or _utc_now()
            session.commit()

            existing_preds = {
                p.sample_id: p
                for p in session.scalars(
                    select(BenchmarkPrediction).where(
                        BenchmarkPrediction.run_id == run.id,
                        BenchmarkPrediction.model_key == mkey,
                    )
                ).all()
            }
            reusable_preds = (
                _load_reusable_predictions(
                    session,
                    reuse_run_uids=reuse_list,
                    model_key=mkey,
                    dataset_hash=dataset_hash,
                    valid_sample_ids=valid_sids,
                )
                if reuse_list
                else {}
            )
            if reusable_preds:
                print(
                    f"[{mkey}] Loaded {len(reusable_preds)} verified reusable prediction(s) "
                    f"from prior run(s) matching dataset_hash={dataset_hash}."
                )
            latencies: list[float] = []
            aligned_true: list[str] = []
            aligned_pred: list[str] = []
            aligned_proba: list[dict[str, float]] = []
            test_true: list[str] = []
            test_pred: list[str] = []

            if mkey.startswith("gemini-"):
                if not gemini_key:
                    m_row.status = "blocked_no_api_key"
                    m_row.error_message = "GEMINI_API_KEY secret missing in GitHub Actions."
                    m_row.completed_at = _utc_now()
                    session.commit()
                    continue
                profile = get_model_profile(mkey)
                print(
                    f"[{mkey}] Starting {len(rows)} samples with "
                    f"maxOutputTokens={profile['max_output_tokens']}, "
                    f"timeout={profile['timeout_seconds']}s, "
                    f"thinkingLevel={profile['thinking_level']}, "
                    f"pacing={pacing_seconds}s"
                )
                error_counts: dict[str, int] = {}
                with httpx.Client(timeout=float(profile["timeout_seconds"])) as client:
                    for idx, row in enumerate(rows):
                        sid = str(row["sample_id"])
                        if sid in existing_preds:
                            ep = existing_preds[sid]
                            if ep.status == "success" and ep.predicted_label:
                                if row["label"] is not None:
                                    aligned_true.append(str(row["label"]))
                                    aligned_pred.append(ep.predicted_label)
                                    if sid in test_ids:
                                        test_true.append(str(row["label"]))
                                        test_pred.append(ep.predicted_label)
                                if ep.latency_ms is not None:
                                    latencies.append(ep.latency_ms)
                            continue
                        if sid in reusable_preds:
                            rp = reusable_preds[sid]
                            is_ok = (
                                (rp.predicted_label == row["label"])
                                if row["label"] is not None
                                else None
                            )
                            session.add(
                                BenchmarkPrediction(
                                    run_id=run.id,
                                    model_key=mkey,
                                    sample_id=sid,
                                    dataset_id=dataset_id,
                                    true_label=row["label"],
                                    predicted_label=rp.predicted_label,
                                    is_correct=is_ok,
                                    latency_ms=rp.latency_ms,
                                    prompt_tokens=rp.prompt_tokens,
                                    output_tokens=rp.output_tokens,
                                    total_tokens=rp.total_tokens,
                                    probabilities=None,
                                    evidence_phrase=rp.evidence_phrase,
                                    rationale=rp.rationale,
                                    status="success",
                                )
                            )
                            m_row.successful_predictions += 1
                            m_row.samples_completed += 1
                            m_row.prompt_tokens += rp.prompt_tokens or 0
                            m_row.output_tokens += rp.output_tokens or 0
                            m_row.total_tokens += rp.total_tokens or 0
                            run.successful_predictions += 1
                            run.completed_samples += 1
                            if rp.latency_ms is not None:
                                latencies.append(rp.latency_ms)
                            if row["label"] is not None and rp.predicted_label:
                                aligned_true.append(str(row["label"]))
                                aligned_pred.append(rp.predicted_label)
                                if sid in test_ids:
                                    test_true.append(str(row["label"]))
                                    test_pred.append(rp.predicted_label)
                                if is_ok is False:
                                    session.add(
                                        BenchmarkError(
                                            run_id=run.id,
                                            model_key=mkey,
                                            sample_id=sid,
                                            sample_text=str(row["text"])[:500],
                                            true_label=str(row["label"]),
                                            predicted_label=rp.predicted_label,
                                            error_category=_error_category(
                                                str(row["label"]), rp.predicted_label
                                            ),
                                            rationale=rp.rationale,
                                        )
                                    )
                            _refresh_lock(run)
                            session.commit()
                            continue
                        try:
                            res = call_gemini_generate(
                                client=client,
                                api_key=gemini_key,
                                model_id=mkey,
                                text=str(row["text"]),
                            )
                            is_ok = (
                                (res["sentiment"] == row["label"])
                                if row["label"] is not None
                                else None
                            )
                            pred_obj = BenchmarkPrediction(
                                run_id=run.id,
                                model_key=mkey,
                                sample_id=sid,
                                dataset_id=dataset_id,
                                true_label=row["label"],
                                predicted_label=res["sentiment"],
                                is_correct=is_ok,
                                latency_ms=res["latency_ms"],
                                prompt_tokens=res["prompt_tokens"],
                                output_tokens=res["output_tokens"],
                                total_tokens=res["total_tokens"],
                                probabilities=None,
                                evidence_phrase=res["evidence_phrase"],
                                rationale=res["rationale"],
                                status="success",
                            )
                            session.add(pred_obj)
                            m_row.successful_predictions += 1
                            m_row.samples_completed += 1
                            m_row.prompt_tokens += res["prompt_tokens"] or 0
                            m_row.output_tokens += res["output_tokens"] or 0
                            m_row.total_tokens += res["total_tokens"] or 0
                            run.successful_predictions += 1
                            run.completed_samples += 1
                            latencies.append(res["latency_ms"])
                            if row["label"] is not None:
                                aligned_true.append(str(row["label"]))
                                aligned_pred.append(res["sentiment"])
                                if sid in test_ids:
                                    test_true.append(str(row["label"]))
                                    test_pred.append(res["sentiment"])
                                if is_ok is False:
                                    session.add(
                                        BenchmarkError(
                                            run_id=run.id,
                                            model_key=mkey,
                                            sample_id=sid,
                                            sample_text=str(row["text"])[:500],
                                            true_label=str(row["label"]),
                                            predicted_label=res["sentiment"],
                                            error_category=_error_category(
                                                str(row["label"]), res["sentiment"]
                                            ),
                                            rationale=res["rationale"],
                                        )
                                    )
                            if (idx + 1) % 25 == 0 or len(rows) <= 30:
                                print(
                                    f"[{mkey}] {idx + 1}/{len(rows)} {sid}={res['sentiment']} "
                                    f"lat={res['latency_ms']}ms tok={res['total_tokens']} "
                                    f"thoughts={res.get('thoughts_tokens')} "
                                    f"finish={res.get('finish_reason')}"
                                )
                            _refresh_lock(run)
                            session.commit()
                        except GeminiBenchmarkError as exc:
                            error_counts[exc.category] = error_counts.get(exc.category, 0) + 1
                            print(
                                f"[{mkey}] ERROR {idx + 1}/{len(rows)} {sid} "
                                f"category={exc.category} status={exc.status_code} "
                                f"msg={str(exc)[:220]}"
                            )
                            session.add(
                                BenchmarkPrediction(
                                    run_id=run.id,
                                    model_key=mkey,
                                    sample_id=sid,
                                    dataset_id=dataset_id,
                                    true_label=row["label"],
                                    predicted_label=None,
                                    is_correct=None,
                                    status="failed",
                                    error_category=exc.category,
                                    rationale=str(exc)[:300],
                                )
                            )
                            m_row.failed_predictions += 1
                            m_row.error_message = f"{exc.category}: {str(exc)[:240]}"
                            run.failed_predictions += 1
                            if exc.category in ("rate_limit_429", "daily_quota_exhausted"):
                                m_row.api_quota_errors += 1
                                run.api_quota_errors += 1
                            _refresh_lock(run)
                            if exc.category in (
                                "billing_required",
                                "blocked_unavailable",
                                "permission_denied",
                                "daily_quota_exhausted",
                                "invalid_request",
                            ):
                                m_row.status = exc.category
                                session.commit()
                                break
                            session.commit()
                        if pacing_seconds > 0 and idx < len(rows) - 1:
                            time.sleep(pacing_seconds)
                if m_row.status == "running":
                    if m_row.samples_completed >= len(rows):
                        m_row.status = "completed"
                    elif m_row.samples_completed > 0:
                        m_row.status = "partial"
                    else:
                        m_row.status = "failed"
                if error_counts:
                    summary_err = ", ".join(f"{k}={v}" for k, v in sorted(error_counts.items()))
                    m_row.error_message = (
                        f"Errors: {summary_err}"
                        if m_row.status in ("completed", "partial")
                        else f"{m_row.error_message or ''} ({summary_err})".strip()
                    )
                m_row.model_version = f"{mkey} ({PROMPT_VERSION}, {GEMINI_API_BASE})"
                m_row.completed_at = _utc_now()
            else:
                # Lexicon or Transformer executed strictly inside GitHub Actions runner.
                try:
                    if mkey == "existing_lexicon":
                        wrapper: Any = ExistingLexiconWrapper()
                        m_row.model_version = "finnews-lexicon-v1"
                    else:
                        import psutil

                        rss_before = psutil.Process(os.getpid()).memory_info().rss / (1024**2)
                        wrapper = TransformersSentimentWrapper(mkey, cache_dir=str(CACHE_DIR))
                        m_row.load_time_seconds = wrapper.load_time_seconds
                        m_row.model_version = wrapper.hf_id
                        rss_after = psutil.Process(os.getpid()).memory_info().rss / (1024**2)
                        m_row.peak_ram_mb = round(max(rss_before, rss_after), 2)

                    texts = [str(r["text"]) for r in rows]
                    preds = wrapper.predict_batch(texts, batch_size=8)
                    for row, p in zip(rows, preds, strict=True):
                        sid = str(row["sample_id"])
                        if sid in existing_preds:
                            continue
                        is_ok = (p.label == row["label"]) if row["label"] is not None else None
                        session.add(
                            BenchmarkPrediction(
                                run_id=run.id,
                                model_key=mkey,
                                sample_id=sid,
                                dataset_id=dataset_id,
                                true_label=row["label"],
                                predicted_label=p.label,
                                is_correct=is_ok,
                                latency_ms=p.latency_ms,
                                probabilities=p.probs,
                                status="success",
                            )
                        )
                        m_row.successful_predictions += 1
                        m_row.samples_completed += 1
                        run.successful_predictions += 1
                        run.completed_samples += 1
                        latencies.append(p.latency_ms)
                        if row["label"] is not None:
                            if mkey != "siebert_roberta" or row["label"] in LABELS_2:
                                aligned_true.append(str(row["label"]))
                                aligned_pred.append(p.label)
                                if p.probs is not None:
                                    aligned_proba.append(p.probs)
                                if sid in test_ids:
                                    test_true.append(str(row["label"]))
                                    test_pred.append(p.label)
                            if is_ok is False and mkey != "siebert_roberta":
                                session.add(
                                    BenchmarkError(
                                        run_id=run.id,
                                        model_key=mkey,
                                        sample_id=sid,
                                        sample_text=str(row["text"])[:500],
                                        true_label=str(row["label"]),
                                        predicted_label=p.label,
                                        error_category=_error_category(str(row["label"]), p.label),
                                        probabilities=p.probs,
                                    )
                                )
                    m_row.status = (
                        "completed_binary_only" if mkey == "siebert_roberta" else "completed"
                    )
                    m_row.completed_at = _utc_now()
                    del wrapper
                except Exception as exc:
                    m_row.status = "failed"
                    m_row.error_message = f"{type(exc).__name__}: {str(exc)[:300]}"
                    m_row.completed_at = _utc_now()
                    run.failed_predictions += 1
            _refresh_lock(run)
            session.commit()

            if aligned_true and stage != "finnews17":
                lbls = LABELS_2 if mkey == "siebert_roberta" else LABELS_3
                expected_n = sum(
                    1
                    for r in rows
                    if r["label"] is not None
                    and (mkey != "siebert_roberta" or r["label"] in LABELS_2)
                )
                is_complete = len(aligned_true) >= expected_n
                if stage != "full450" or is_complete:
                    probs_arg = (
                        aligned_proba
                        if (
                            not mkey.startswith("gemini-")
                            and len(aligned_proba) == len(aligned_true)
                        )
                        else None
                    )
                    metrics = compute_classification_metrics(
                        aligned_true, aligned_pred, labels=lbls, y_proba=probs_arg
                    )
                    ci = bootstrap_macro_f1_ci(
                        aligned_true, aligned_pred, labels=lbls, n_bootstrap=bootstrap_resamples
                    )
                    lat_sorted = sorted(latencies)
                    med = round(statistics.median(lat_sorted), 2) if lat_sorted else None
                    p95 = (
                        round(lat_sorted[min(len(lat_sorted) - 1, int(0.95 * len(lat_sorted)))], 2)
                        if lat_sorted
                        else None
                    )
                    split_lbl = "binary_subset" if mkey == "siebert_roberta" else stage
                    _upsert_metric(
                        session,
                        run_id=run.id,
                        model_key=mkey,
                        split_name=split_lbl,
                        metrics=metrics,
                        ci=ci,
                        median_ms=med,
                        p95_ms=p95,
                    )
                    if stage == "full450" and mkey != "siebert_roberta" and test_true:
                        test_metrics = compute_classification_metrics(
                            test_true, test_pred, labels=LABELS_3, y_proba=None
                        )
                        test_ci = bootstrap_macro_f1_ci(
                            test_true,
                            test_pred,
                            labels=LABELS_3,
                            n_bootstrap=bootstrap_resamples,
                        )
                        _upsert_metric(
                            session,
                            run_id=run.id,
                            model_key=mkey,
                            split_name="test_69",
                            metrics=test_metrics,
                            ci=test_ci,
                            median_ms=med,
                            p95_ms=p95,
                        )
                    session.commit()
                    if mkey != "siebert_roberta" and is_complete:
                        completed_three_class.append(mkey)
                else:
                    print(
                        f"[{mkey}] Incomplete full450 ({len(aligned_true)}/{expected_n}); "
                        "skipping final aggregate metric until all 450 samples complete."
                    )

        # Compute paired bootstrap + exact McNemar + Holm-Bonferroni across completed models
        _compute_and_store_pairwise(
            session,
            run_id=run.id,
            stage=stage,
            rows=rows,
            completed_three_class=completed_three_class,
            n_bootstrap=bootstrap_resamples,
        )

        # Finalize run status
        run.current_model = None
        run.completed_at = _utc_now()
        run.lock_expires_at = None
        m_statuses = [
            m.status
            for m in session.scalars(
                select(BenchmarkModel).where(BenchmarkModel.run_id == run.id)
            ).all()
        ]
        if all(s in ("completed", "completed_binary_only") for s in m_statuses):
            run.status = "completed"
        elif any(s in ("completed", "completed_binary_only") for s in m_statuses):
            run.status = "partially_completed"
        else:
            run.status = "failed"
        session.commit()
        print(f"Benchmark run {run_uid} finished with status={run.status}")
        return 0
    finally:
        session.close()
        dispose_engine()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python cloud_worker.py")
    parser.add_argument("--import-phase16", action="store_true")
    parser.add_argument("--run-uid", default="")
    parser.add_argument("--stage", default="smoke10", choices=tuple(STAGE_COUNTS.keys()))
    parser.add_argument("--models", default="existing_lexicon,prosus_finbert")
    parser.add_argument("--workflow-run-id", default=None)
    parser.add_argument("--pacing-seconds", type=float, default=4.5)
    parser.add_argument("--reuse-from-run-uid", default="")
    parser.add_argument("--bootstrap-resamples", type=int, default=2000)
    parser.add_argument("--mark-status", default="", choices=("", "cancelled", "failed"))
    parser.add_argument("--mark-message", default="")
    args = parser.parse_args(argv)

    if args.import_phase16:
        session = get_session_factory()()
        try:
            out = import_phase16_results(session)
            print(json.dumps(out))
            return 0
        finally:
            session.close()
            dispose_engine()

    if args.mark_status and args.run_uid:
        return mark_run_terminal_status(
            args.run_uid, args.mark_status, args.mark_message or None
        )

    if not args.run_uid:
        args.run_uid = f"bench-gha-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}"
    model_keys = [m.strip() for m in args.models.split(",") if m.strip()]
    reuse_uids = [u.strip() for u in args.reuse_from_run_uid.split(",") if u.strip()]
    return run_cloud_benchmark(
        run_uid=args.run_uid,
        stage=args.stage,
        model_keys=model_keys,
        workflow_run_id=args.workflow_run_id,
        pacing_seconds=args.pacing_seconds,
        reuse_run_uids=reuse_uids,
        bootstrap_resamples=args.bootstrap_resamples,
    )


if __name__ == "__main__":
    raise SystemExit(main())
