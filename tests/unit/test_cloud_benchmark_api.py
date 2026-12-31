"""Tests for cloud sentiment benchmark worker, DB constraints, and idempotent imports."""

from __future__ import annotations

import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

EVAL_DIR = Path(__file__).resolve().parents[2] / "backend" / "evaluation" / "sentiment"
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from cloud_worker import _load_reusable_predictions, import_phase16_results  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.models.benchmark import BenchmarkPrediction, BenchmarkRun  # noqa: E402


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    engine = create_engine(f"sqlite:///{tmp_path / 'benchmark_worker.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_import_baseline_results_is_idempotent(sqlite_session: Session) -> None:
    out1 = import_phase16_results(sqlite_session)
    assert out1["status"] == "imported"
    out2 = import_phase16_results(sqlite_session)
    assert out2["status"] == "already_imported"
    assert out2["run_id"] == out1["run_id"]


def test_prediction_uniqueness_constraint_prevents_duplicates(sqlite_session: Session) -> None:
    run = BenchmarkRun(
        run_uid="bench-uniq-test",
        stage="smoke10",
        dataset_id="tfns:smoke10",
        dataset_hash="abc",
        status="running",
        selected_models=["existing_lexicon"],
    )
    sqlite_session.add(run)
    sqlite_session.flush()
    sqlite_session.add(
        BenchmarkPrediction(
            run_id=run.id,
            model_key="existing_lexicon",
            sample_id="tfns-0001",
            dataset_id="tfns:smoke10",
            true_label="positive",
            predicted_label="positive",
            status="success",
        )
    )
    sqlite_session.commit()

    sqlite_session.add(
        BenchmarkPrediction(
            run_id=run.id,
            model_key="existing_lexicon",
            sample_id="tfns-0001",
            dataset_id="tfns:smoke10",
            true_label="positive",
            predicted_label="neutral",
            status="success",
        )
    )
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()


def test_reuse_predictions_requires_matching_dataset_hash_and_success(
    sqlite_session: Session,
) -> None:
    prev_ok = BenchmarkRun(
        run_uid="bench-prev-ok",
        stage="pilot30",
        dataset_id="tfns:pilot30",
        dataset_hash="hash-match",
        status="completed",
        selected_models=["gemini-3.5-flash-lite"],
    )
    sqlite_session.add(prev_ok)
    sqlite_session.flush()
    sqlite_session.add(
        BenchmarkPrediction(
            run_id=prev_ok.id,
            model_key="gemini-3.5-flash-lite",
            sample_id="tfns-0001",
            dataset_id="tfns:pilot30",
            true_label="positive",
            predicted_label="positive",
            is_correct=True,
            status="success",
        )
    )
    sqlite_session.add(
        BenchmarkPrediction(
            run_id=prev_ok.id,
            model_key="gemini-3.5-flash-lite",
            sample_id="tfns-0002",
            dataset_id="tfns:pilot30",
            true_label="negative",
            predicted_label=None,
            is_correct=None,
            status="failed",
        )
    )
    sqlite_session.commit()

    mismatch = _load_reusable_predictions(
        sqlite_session,
        reuse_run_uids=["bench-prev-ok"],
        model_key="gemini-3.5-flash-lite",
        dataset_hash="hash-different",
        valid_sample_ids={"tfns-0001", "tfns-0002"},
    )
    assert mismatch == {}

    matched = _load_reusable_predictions(
        sqlite_session,
        reuse_run_uids=["bench-prev-ok"],
        model_key="gemini-3.5-flash-lite",
        dataset_hash="hash-match",
        valid_sample_ids={"tfns-0001", "tfns-0002"},
    )
    assert list(matched.keys()) == ["tfns-0001"]
