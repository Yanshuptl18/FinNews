"""Phase 20 unit tests: pre-fixes, graded metrics, numeric grounding, migration 0007 & APIs."""

from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.llm.exceptions import LLMBillingRequiredError, LLMQuotaError
from app.llm.gemini import classify_gemini_error
from app.main import create_app
from app.models.rag_eval import RagEvalMetric, RagEvalRun
from app.rag.evaluation import (
    abstention_confusion_matrix,
    hit_rate_at_k,
    ndcg_at_k,
    normalize_financial_numbers,
)


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    engine = create_engine(f"sqlite:///{tmp_path / 'phase20.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_classify_gemini_error_checks_429_before_billing_boilerplate() -> None:
    err_rpd = classify_gemini_error(
        429, "Quota exceeded per day (RPD). Please check your plan and billing details."
    )
    assert isinstance(err_rpd, LLMQuotaError)
    assert err_rpd.category == "daily_quota_exhausted"

    err_rpm = classify_gemini_error(
        429, "Rate limit exceeded. Check your plan and billing details."
    )
    assert isinstance(err_rpm, LLMQuotaError)
    assert err_rpm.category == "rate_limit_exhausted"

    err_bill = classify_gemini_error(402, "Payment required — enable billing.")
    assert isinstance(err_bill, LLMBillingRequiredError)


def test_graded_ndcg_hit_rate_and_abstention_matrix() -> None:
    grades = {1: 3, 2: 1}
    # Best possible ordering -> 1.0
    assert round(ndcg_at_k([1, 3, 2], grades, 5), 4) < 1.0
    assert ndcg_at_k([1, 2, 99], grades, 5) == 1.0
    assert hit_rate_at_k([99, 1], frozenset({1, 2}), 5) == 1.0
    assert hit_rate_at_k([99, 88], frozenset({1, 2}), 2) == 0.0

    # Binary frozenset backward compatibility preserved
    assert ndcg_at_k([1, 2], frozenset({1, 2}), 5) == 1.0

    mat = abstention_confusion_matrix(
        [
            (True, True),   # TP
            (True, True),   # TP
            (True, False),  # FN (failed to abstain)
            (False, False), # TN
            (False, False), # TN
            (False, False), # TN
            (False, True),  # FP (over-abstain)
        ]
    )
    assert mat["tp"] == 2
    assert mat["tn"] == 3
    assert mat["fp"] == 1
    assert mat["fn"] == 1
    assert mat["recall"] == round(2 / 3, 4)
    assert mat["over_abstention_rate"] == 0.25


def test_normalize_financial_numbers_handles_units_and_decimals() -> None:
    a = normalize_financial_numbers("SEC charges firm in $68M fraud scheme")
    b = normalize_financial_numbers("68 million dollar fraud scheme reported")
    assert "68000000" in a
    assert "68000000" in b
    assert "10" in normalize_financial_numbers("revenue of $10.0 billion".replace("billion", ""))
    assert "10000000000" in normalize_financial_numbers("$10.0 billion")
    assert "10000000000" in normalize_financial_numbers("10 bn")


def test_golden_query_set_is_valid_and_real_corpus_only() -> None:
    qpath = (
        Path(__file__).resolve().parents[2]
        / "backend"
        / "evaluation"
        / "rag"
        / "data"
        / "rag_eval_queries_v1.json"
    )
    data = json.loads(qpath.read_text(encoding="utf-8"))
    queries = data["queries"]
    assert len(queries) == 36
    keys = [q["query_key"] for q in queries]
    assert len(keys) == len(set(keys))
    ans = [q for q in queries if q["is_answerable"]]
    unans = [q for q in queries if not q["is_answerable"]]
    assert len(ans) == 23
    assert len(unans) == 13
    # Every answerable doc_id must reference real live Neon docs 1..17
    for q in ans:
        assert len(q["relevant_doc_grades"]) >= 1
        for did, grade in q["relevant_doc_grades"].items():
            assert 1 <= int(did) <= 17
            assert grade in (1, 2, 3)


def test_alembic_0007_upgrade_downgrade_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "alembic_0007.db"
    sqlite_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", sqlite_url)
    get_settings.cache_clear()
    backend_dir = Path(__file__).resolve().parents[2] / "backend"
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", sqlite_url)

    try:
        command.upgrade(cfg, "0007_phase20_rag_eval_tables")
        eng = create_engine(sqlite_url)
        tables = set(inspect(eng).get_table_names())
        assert {
            "rag_eval_runs",
            "rag_eval_queries",
            "rag_eval_retrieval_results",
            "rag_eval_answer_results",
            "rag_eval_metrics",
        }.issubset(tables)
        eng.dispose()

        command.downgrade(cfg, "0006_phase18_benchmark_tables")
        eng2 = create_engine(sqlite_url)
        tables2 = set(inspect(eng2).get_table_names())
        assert "rag_eval_runs" not in tables2
        assert "benchmark_runs" in tables2
        eng2.dispose()

        command.upgrade(cfg, "0007_phase20_rag_eval_tables")
    finally:
        get_settings.cache_clear()


def test_rag_eval_api_security_and_exports(sqlite_session: Session) -> None:
    settings = Settings(
        app_env="test",
        rate_limit_enabled=False,
        benchmark_trigger_secret="secret-p20",
        github_dispatch_token="ghp-mock",
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: sqlite_session
    client = TestClient(app)

    # Seed one completed run + overall metric
    run = RagEvalRun(
        run_uid="rageval-test-1",
        dataset_version="finnews-live-17-v1",
        corpus_snapshot_hash="abcd1234",
        corpus_doc_count=17,
        status="completed",
        retrieval_modes=["sparse_bm25"],
        total_queries=36,
        completed_queries=36,
        cost_inr=0.0,
    )
    sqlite_session.add(run)
    sqlite_session.flush()
    sqlite_session.add(
        RagEvalMetric(
            run_id=run.id,
            mode="sparse_bm25",
            scope="overall",
            n_queries=23,
            recall_at_5=0.913,
            recall_at_10=0.9565,
            mrr_at_10=0.8261,
            ndcg_at_5=0.84,
            ndcg_at_10=0.86,
            hit_at_1=0.78,
            hit_at_5=0.95,
        )
    )
    sqlite_session.commit()

    ov = client.get("/api/v1/rag-eval/overview")
    assert ov.status_code == 200
    assert ov.json()["paid_fallback_enabled"] is False
    assert ov.json()["latest_run"]["corpus_doc_count"] == 17

    exp_csv = client.get(f"/api/v1/rag-eval/runs/{run.id}/export", params={"format": "csv"})
    assert exp_csv.status_code == 200
    assert "ndcg_at_10" in exp_csv.text
    assert "0.86" in exp_csv.text

    # Wrong secret -> 403
    bad = client.post(
        "/api/v1/rag-eval/runs/trigger",
        json={"modes": ["sparse_bm25"]},
        headers={"X-Benchmark-Secret": "wrong"},
    )
    assert bad.status_code == 403

    # Valid trigger dispatches workflow -> 202
    with patch(
        "app.api.routes.rag_eval._dispatch_rag_workflow", return_value=(True, None)
    ):
        ok = client.post(
            "/api/v1/rag-eval/runs/trigger",
            json={"modes": ["sparse_bm25"]},
            headers={"X-Benchmark-Secret": "secret-p20"},
        )
        assert ok.status_code == 202
        created = sqlite_session.scalar(
            select(RagEvalRun).where(RagEvalRun.status == "queued")
        )
        assert created is not None

    # Dynamic rag/status flag reflects configured gemini_api_key
    s_rag = client.get("/api/v1/rag/status")
    assert s_rag.status_code == 200
    assert s_rag.json()["llm_answer_generation_enabled"] is bool(
        settings.gemini_api_key.strip()
    )
