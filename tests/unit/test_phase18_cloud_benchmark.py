"""Phase 18 tests: cloud benchmark coordinator APIs, security gates, worker import & export."""

from __future__ import annotations

import sys
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

EVAL_DIR = Path(__file__).resolve().parents[2] / "backend" / "evaluation" / "sentiment"
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from cloud_worker import import_phase16_results  # noqa: E402

from app.core.config import Settings, get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.benchmark import BenchmarkPrediction, BenchmarkRun  # noqa: E402


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    engine = create_engine(f"sqlite:///{tmp_path / 'phase18.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _make_settings(*, secret: str = "test-bench-secret", gh_token: str = "ghp-mock") -> Settings:
    return Settings(
        app_env="test",
        rate_limit_enabled=False,
        benchmark_trigger_secret=secret,
        github_dispatch_token=gh_token,
        benchmark_lock_timeout_minutes=45,
    )


def _client(session: Session, settings: Settings) -> TestClient:
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: session
    return TestClient(app)


def test_overview_hides_secrets_and_declares_no_render_transformers(
    sqlite_session: Session,
) -> None:
    settings = _make_settings(secret="SUPER-SECRET-VALUE", gh_token="TOKEN-NEVER-EXPOSE")
    client = _client(sqlite_session, settings)
    resp = client.get("/api/v1/benchmark/overview")
    assert resp.status_code == 200
    raw = resp.text
    assert "SUPER-SECRET-VALUE" not in raw
    assert "TOKEN-NEVER-EXPOSE" not in raw
    body = resp.json()
    assert body["transformers_on_render"] is False
    assert body["paid_fallback_enabled"] is False
    assert body["trigger_configured"] is True
    assert body["summary"]["total_candidate_models"] == 8


def test_trigger_security_validation_conflict_and_dispatch_failure(
    sqlite_session: Session,
) -> None:
    # 1. Missing configured secret -> 503
    unconf_client = _client(sqlite_session, _make_settings(secret="", gh_token=""))
    r0 = unconf_client.post("/api/v1/benchmark/runs/trigger", json={"stage": "smoke10"})
    assert r0.status_code == 503

    # 2. Wrong header secret -> 403
    client = _client(sqlite_session, _make_settings())
    r_bad = client.post(
        "/api/v1/benchmark/runs/trigger",
        json={"stage": "smoke10"},
        headers={"X-Benchmark-Secret": "wrong"},
    )
    assert r_bad.status_code == 403

    # 3. Unknown model key -> 422
    r_unk = client.post(
        "/api/v1/benchmark/runs/trigger",
        json={"stage": "smoke10", "models": ["fake_paid_model"]},
        headers={"X-Benchmark-Secret": "test-bench-secret"},
    )
    assert r_unk.status_code == 422

    # 4. full450 Gemini requires explicit quota confirmation -> 400
    r_q = client.post(
        "/api/v1/benchmark/runs/trigger",
        json={
            "stage": "full450",
            "models": ["gemini-3.5-flash-lite"],
            "confirm_full_450_quota": False,
        },
        headers={"X-Benchmark-Secret": "test-bench-secret"},
    )
    assert r_q.status_code == 400

    # 5. Valid dispatch -> 202 and blocks overlapping run with 409
    with patch("app.api.routes.benchmark._dispatch_benchmark_workflow", return_value=(True, None)):
        r_ok = client.post(
            "/api/v1/benchmark/runs/trigger",
            json={"stage": "smoke10", "models": ["existing_lexicon", "prosus_finbert"]},
            headers={"X-Benchmark-Secret": "test-bench-secret"},
        )
        assert r_ok.status_code == 202
        assert r_ok.json()["accepted"] is True

        r_dup = client.post(
            "/api/v1/benchmark/runs/trigger",
            json={"stage": "smoke10"},
            headers={"X-Benchmark-Secret": "test-bench-secret"},
        )
        assert r_dup.status_code == 409
        assert r_dup.json()["reason"] == "already_running"

    # 6. Stale lock recovery clears expired active run and dispatch failure marks failed
    run = sqlite_session.scalar(select(BenchmarkRun))
    assert run is not None
    run.lock_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    sqlite_session.commit()

    with patch(
        "app.api.routes.benchmark._dispatch_benchmark_workflow",
        return_value=(False, "GitHub Actions dispatch returned HTTP 403."),
    ):
        r_fail = client.post(
            "/api/v1/benchmark/runs/trigger",
            json={"stage": "smoke10", "models": ["existing_lexicon"]},
            headers={"X-Benchmark-Secret": "test-bench-secret"},
        )
        assert r_fail.status_code == 503
    sqlite_session.refresh(run)
    assert run.status == "stale_recovered"


def test_import_phase16_results_and_export_and_errors(sqlite_session: Session) -> None:
    out1 = import_phase16_results(sqlite_session)
    assert out1["status"] == "imported"
    out2 = import_phase16_results(sqlite_session)
    assert out2["status"] == "already_imported"
    assert out2["run_id"] == out1["run_id"]

    client = _client(sqlite_session, _make_settings())
    detail = client.get(f"/api/v1/benchmark/runs/{out1['run_id']}")
    assert detail.status_code == 200
    body = detail.json()
    finbert_m = next(
        m
        for m in body["metrics"]
        if m["model_key"] == "prosus_finbert" and m["split_name"] == "full_450"
    )
    assert finbert_m["macro_f1"] == 0.6924

    # Error filter endpoint
    errs = client.get(
        f"/api/v1/benchmark/runs/{out1['run_id']}/errors",
        params={"model_key": "prosus_finbert"},
    )
    assert errs.status_code == 200
    assert errs.json()["total"] > 0

    # JSON & CSV exports
    j_exp = client.get(
        f"/api/v1/benchmark/runs/{out1['run_id']}/export", params={"format": "json"}
    )
    assert j_exp.status_code == 200
    assert "application/json" in j_exp.headers["content-type"]

    c_exp = client.get(
        f"/api/v1/benchmark/runs/{out1['run_id']}/export", params={"format": "csv"}
    )
    assert c_exp.status_code == 200
    assert "text/csv" in c_exp.headers["content-type"]
    assert "macro_f1" in c_exp.text
    assert "0.6924" in c_exp.text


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


def test_stale_recovery_handles_null_lock_and_reuse_checks_hash(
    sqlite_session: Session,
) -> None:
    from cloud_worker import _load_reusable_predictions

    from app.api.routes.benchmark import _recover_stale_runs

    # 1. Null lock_expires_at older than 65m must recover cleanly
    stale_run = BenchmarkRun(
        run_uid="bench-stale-null-lock",
        stage="smoke10",
        dataset_id="tfns:smoke10",
        dataset_hash="hash-v1",
        status="running",
        selected_models=["gemini-3.8-flash"],
        lock_expires_at=None,
        updated_at=datetime.now(UTC) - timedelta(minutes=80),
    )
    sqlite_session.add(stale_run)
    sqlite_session.commit()
    _recover_stale_runs(sqlite_session, datetime.now(UTC))
    sqlite_session.refresh(stale_run)
    assert stale_run.status == "stale_recovered"

    # 2. Reusable prediction loader requires matching dataset_hash & success status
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
