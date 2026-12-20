"""Integration tests for Phase 7 research engine, APIs, migration 0004, and LLM safeguards."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.api.routes.assistant import get_quota_manager, get_response_cache
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.knowledge.bm25_index import index_chunk_bm25_postings
from app.llm.base import BaseLLMProvider
from app.llm.cache.response_cache import LLMResponseCache
from app.llm.exceptions import LLMBillingRequiredError, LLMQuotaError
from app.llm.models import LLMGenerationRequest, LLMGenerationResponse, TokenUsage
from app.llm.quota.manager import QuotaManager
from app.main import create_app
from app.models.company import Company, CompanyIdentifier
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.economic import EconomicObservation, EconomicSeries
from app.models.intelligence import DocumentEntity, Event, EventDocument, SentimentResult
from app.models.knowledge import DocumentChunk
from app.research.common import MARKET_PRICE_UNAVAILABLE_DISCLAIMER


class _FakeLLMProvider(BaseLLMProvider):
    """Deterministic fake cloud LLM provider — zero network, zero API key required."""

    def __init__(
        self,
        *,
        configured: bool = True,
        payload: dict[str, Any] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._configured = configured
        self._payload = payload
        self._error = error
        self.calls = 0

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return "gemini-3.5-flash-lite"

    def is_configured(self) -> tuple[bool, str | None]:
        return (True, None) if self._configured else (False, "GEMINI_API_KEY not set.")

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        self.calls += 1
        if self._error is not None:
            raise self._error
        return LLMGenerationResponse(
            text=json.dumps(self._payload or {}),
            provider_name=self.provider_name,
            model_name=self.model_name,
            usage=TokenUsage(prompt_tokens=120, output_tokens=60, total_tokens=180),
        )

    async def generate_structured(
        self,
        request: LLMGenerationRequest,
        output_model: type[Any],
    ) -> tuple[Any, LLMGenerationResponse]:
        resp = await self.generate(request)
        parsed = output_model.model_validate_json(resp.text)
        return parsed, resp

    async def count_tokens(self, text: str, *, system_instruction: str = "") -> int | None:
        return max(1, len(text) // 4)

    def health_check(self) -> tuple[bool, str]:
        return self.is_configured()[0], self.is_configured()[1] or "ok"


def _seed_research_db(db: Session) -> dict[str, Any]:
    now = datetime.now(UTC) - timedelta(days=2)
    src_rss = DataSource(name="sec_edgar", provider_type="filing", base_url="https://data.sec.gov")
    src_gdelt = DataSource(
        name="gdelt", provider_type="news", base_url="https://api.gdeltproject.org"
    )
    src_wb = DataSource(
        name="world_bank", provider_type="economic", base_url="https://api.worldbank.org"
    )
    db.add_all([src_rss, src_gdelt, src_wb])
    db.flush()

    alpha = Company(
        canonical_name="Alpha Tech Inc.",
        legal_name="Alpha Tech Incorporated",
        primary_ticker="ALPH",
        exchange="NASDAQ",
        country_code="USA",
        sector="Technology",
        industry="Software",
        cik="0001111111",
    )
    beta = Company(
        canonical_name="Beta Cloud Corp.",
        legal_name="Beta Cloud Corporation",
        primary_ticker="BETA",
        exchange="NASDAQ",
        country_code="USA",
        sector="Technology",
        industry="Cloud Services",
        cik="0002222222",
    )
    gamma = Company(
        canonical_name="Gamma Systems Inc.",
        primary_ticker="GAMA",
        exchange="NYSE",
        country_code="USA",
        sector="Technology",
        industry="Hardware",
        cik="0003333333",
    )
    amb1 = Company(
        canonical_name="Nova Energy Ltd.", primary_ticker="NOVA", exchange="NYSE", sector="Energy"
    )
    amb2 = Company(
        canonical_name="Nova Bio Inc.",
        primary_ticker="NOVA",
        exchange="NASDAQ",
        sector="Healthcare",
    )
    db.add_all([alpha, beta, gamma, amb1, amb2])
    db.flush()

    for c in (alpha, beta, gamma, amb1, amb2):
        db.add(
            CompanyIdentifier(
                company_id=c.id,
                identifier_type="ticker",
                identifier_value=c.primary_ticker or "",
                normalized_value=(c.primary_ticker or "").lower(),
                source="sec",
            )
        )

    # Alpha docs: 2 independent publishers reporting revenue contradiction + 1 syndicated duplicate
    d1 = Document(
        source_id=src_rss.id,
        document_type="regulatory_filing",
        title="Alpha Tech Q3 2026 earnings beat with revenue of $10.0 billion",
        snippet=(
            "Alpha Tech Inc. reported Q3 2026 revenue of $10.0 billion "
            "and faces an antitrust probe."
        ),
        original_url="https://www.sec.gov/Archives/alpha-10q",
        canonical_url="https://www.sec.gov/Archives/alpha-10q",
        publisher="SEC EDGAR",
        content_completeness="snippet_only",
        content_hash="a1" * 32,
        published_at=now,
        ingested_at=now,
    )
    d2 = Document(
        source_id=src_gdelt.id,
        document_type="news_article",
        title="Alpha Tech Q3 2026 revenue reported at $12.5 billion amid SEC investigation",
        snippet=(
            "Independent report cited Q3 2026 revenue of $12.5 billion "
            "and ongoing regulatory investigation."
        ),
        original_url="https://news.example.com/alpha-q3-alt",
        canonical_url="https://news.example.com/alpha-q3-alt",
        publisher="Financial Wire",
        content_completeness="snippet_only",
        content_hash="a2" * 32,
        published_at=now + timedelta(hours=2),
        ingested_at=now + timedelta(hours=2),
    )
    d3 = Document(
        source_id=src_gdelt.id,
        document_type="news_article",
        title="Alpha Tech Q3 2026 revenue reported at $12.5 billion (syndicated)",
        snippet="Syndicated copy discussing Alpha Tech Inc. regulatory investigation.",
        original_url="https://mirror.example.com/alpha-q3-copy",
        canonical_url="https://mirror.example.com/alpha-q3-copy",
        publisher="Mirror Press",
        content_completeness="snippet_only",
        content_hash="a3" * 32,
        published_at=now + timedelta(hours=3),
        ingested_at=now + timedelta(hours=3),
    )
    # Beta doc: different currency & period to test incompatibility guard
    d4 = Document(
        source_id=src_gdelt.id,
        document_type="news_article",
        title="Beta Cloud Corp. Q2 2026 revenue of €4.2 billion and launches new AI model",
        snippet=(
            "Beta Cloud Corp. reported Q2 2026 revenue of €4.2 billion "
            "and launched a new product platform."
        ),
        original_url="https://euro.example.com/beta-q2",
        canonical_url="https://euro.example.com/beta-q2",
        publisher="Euro Business",
        content_completeness="snippet_only",
        content_hash="b1" * 32,
        published_at=now + timedelta(hours=1),
        ingested_at=now + timedelta(hours=1),
    )
    db.add_all([d1, d2, d3, d4])
    db.flush()

    for d, comp in [(d1, alpha), (d2, alpha), (d3, alpha), (d4, beta)]:
        db.add(
            DocumentEntity(
                document_id=d.id,
                company_id=comp.id,
                entity_text=comp.canonical_name,
                entity_type="company",
                extraction_method="alias_dictionary",
                confidence=0.95,
                relevance_score=0.9,
                is_primary_company=True,
                resolution_status="resolved",
            )
        )
        chunk = DocumentChunk(
            document_id=d.id,
            chunk_index=0,
            chunking_version="chunk-v1",
            chunk_text=f"{d.title}. {d.snippet}",
            chunk_hash=d.content_hash,
            token_count=20,
            character_count=len(d.title) + len(d.snippet or ""),
            content_type="snippet_only",
            embedding_status="pending",
        )
        db.add(chunk)
        db.flush()
        index_chunk_bm25_postings(db, chunk_id=chunk.id, chunk_text=chunk.chunk_text)

    # Events (including syndicated duplicate on Alpha regulatory probe!)
    ev_reg = Event(
        event_type="regulatory_investigation",
        title="Regulatory probe into Alpha Tech Inc.",
        description="Antitrust and SEC scrutiny reported for Alpha Tech Inc.",
        primary_company_id=alpha.id,
        event_date=now.date(),
        first_reported_at=now,
        last_updated_at=now + timedelta(hours=3),
        confidence=0.88,
        importance_score=0.9,
        status="active",
    )
    ev_prod = Event(
        event_type="product_launch",
        title="Beta Cloud launches new AI model platform",
        description="Beta Cloud Corp. unveils a new enterprise cloud product.",
        primary_company_id=beta.id,
        event_date=now.date(),
        first_reported_at=now,
        last_updated_at=now + timedelta(hours=1),
        confidence=0.82,
        importance_score=0.68,
        status="active",
    )
    ev_empty = Event(
        event_type="layoffs",
        title="Unlinked rumor event with zero documents",
        description=None,
        primary_company_id=gamma.id,
        event_date=now.date(),
        first_reported_at=now,
        last_updated_at=now,
        confidence=0.5,
        importance_score=0.7,
        status="active",
    )
    db.add_all([ev_reg, ev_prod, ev_empty])
    db.flush()

    db.add_all(
        [
            EventDocument(
                event_id=ev_reg.id,
                document_id=d1.id,
                relationship_type="primary_report",
                relevance_score=1.0,
            ),
            EventDocument(
                event_id=ev_reg.id,
                document_id=d2.id,
                relationship_type="corroborating_report",
                relevance_score=0.9,
            ),
            EventDocument(
                event_id=ev_reg.id,
                document_id=d3.id,
                relationship_type="syndicated_duplicate",
                relevance_score=0.85,
            ),
            EventDocument(
                event_id=ev_prod.id,
                document_id=d4.id,
                relationship_type="primary_report",
                relevance_score=1.0,
            ),
        ]
    )

    db.add_all(
        [
            SentimentResult(
                document_id=d1.id,
                company_id=alpha.id,
                sentiment_label="positive",
                positive_score=0.65,
                negative_score=0.15,
                neutral_score=0.20,
                confidence=0.7,
                analysis_method="financial_lexicon",
                model_version="finnews-lexicon-v1",
                analyzed_at=now,
            ),
            SentimentResult(
                document_id=d2.id,
                company_id=alpha.id,
                sentiment_label="negative",
                positive_score=0.1,
                negative_score=0.7,
                neutral_score=0.2,
                confidence=0.75,
                analysis_method="financial_lexicon",
                model_version="finnews-lexicon-v1",
                analyzed_at=now + timedelta(hours=2),
            ),
            SentimentResult(
                document_id=d4.id,
                company_id=beta.id,
                sentiment_label="positive",
                positive_score=0.75,
                negative_score=0.05,
                neutral_score=0.2,
                confidence=0.8,
                analysis_method="financial_lexicon",
                model_version="finnews-lexicon-v1",
                analyzed_at=now,
            ),
        ]
    )

    series = EconomicSeries(
        source_id=src_wb.id,
        series_code="FP.CPI.TOTL.ZG",
        name="Inflation, consumer prices (annual %)",
        country_code="USA",
        unit="percent",
        frequency="annual",
    )
    db.add(series)
    db.flush()
    db.add_all(
        [
            EconomicObservation(
                series_id=series.id,
                observation_date=date(2025, 1, 1),
                value=Decimal("2.9"),
                unit="percent",
                retrieved_at=now,
            ),
            EconomicObservation(
                series_id=series.id,
                observation_date=date(2026, 1, 1),
                value=Decimal("2.6"),
                unit="percent",
                retrieved_at=now,
            ),
        ]
    )
    db.commit()

    return {
        "alpha": alpha,
        "beta": beta,
        "gamma": gamma,
        "ev_reg": ev_reg,
        "ev_prod": ev_prod,
        "ev_empty": ev_empty,
        "series": series,
    }


def _make_client(
    tmp_path: Path, *, max_rpm: int = 10
) -> tuple[TestClient, Session, dict[str, Any], QuotaManager, LLMResponseCache]:
    db_path = tmp_path / "phase7_api.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    seed_session = SessionLocal()
    refs = _seed_research_db(seed_session)

    settings = Settings(
        app_env="test",
        rate_limit_enabled=False,
        gemini_api_key="",
        llm_max_requests_per_minute=max_rpm,
        llm_max_requests_per_day=50,
        database_url=f"sqlite:///{db_path}",
    )
    quota = QuotaManager(
        max_requests_per_minute=max_rpm, max_requests_per_day=50, cooldown_seconds=60
    )
    cache = LLMResponseCache(ttl_seconds=600, max_entries=50)

    app = create_app(settings)

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_quota_manager] = lambda: quota
    app.dependency_overrides[get_response_cache] = lambda: cache
    return TestClient(app), seed_session, refs, quota, cache


def test_alembic_0004_upgrade_and_downgrade_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "mig_0004.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    get_settings.cache_clear()
    cfg = Config("backend/alembic.ini")
    cfg.set_main_option("script_location", "backend/alembic")
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

    try:
        command.upgrade(cfg, "head")
        engine = create_engine(f"sqlite:///{db_path}")
        assert "research_reports" in inspect(engine).get_table_names()

        command.downgrade(cfg, "0003_create_knowledge_base_schema")
        assert "research_reports" not in inspect(engine).get_table_names()
    finally:
        get_settings.cache_clear()


def test_company_intelligence_and_risk_opportunity_dedup(tmp_path: Path) -> None:
    client, db, refs, _, _ = _make_client(tmp_path)
    alpha_id = refs["alpha"].id

    resp = client.get(f"/api/v1/research/companies/{alpha_id}/profile?period=last_30_days")
    assert resp.status_code == 200
    body = resp.json()
    assert body["canonical_name"] == "Alpha Tech Inc."
    assert body["data_coverage"]["document_count"] == 3
    assert body["data_coverage"]["distinct_publishers"] == 3
    assert body["market_price_note"] == MARKET_PRICE_UNAVAILABLE_DISCLAIMER
    assert len(body["contradictions"]) >= 1

    # Risk extraction must deduplicate the 3 docs under the single regulatory_investigation event
    risks_resp = client.post(
        f"/api/v1/research/companies/{alpha_id}/risks", json={"period": "last_30_days"}
    )
    assert risks_resp.status_code == 200
    risks = risks_resp.json()["risks"]
    reg_risks = [r for r in risks if r["category"] == "regulatory_risk"]
    assert len(reg_risks) == 1
    assert reg_risks[0]["document_count"] == 3
    # Syndicated duplicate must NOT inflate independent_source_count
    assert reg_risks[0]["independent_source_count"] == 2
    assert len(reg_risks[0]["contradictory_evidence"]) >= 1

    # Paginated findings endpoint
    find_resp = client.get(
        f"/api/v1/research/companies/{alpha_id}/findings?finding_type=risk&page=1&page_size=2"
    )
    assert find_resp.status_code == 200
    assert find_resp.json()["page_size"] == 2
    assert find_resp.json()["total"] >= 1
    db.close()


def test_competitor_comparison_incompatibility_and_ambiguity(tmp_path: Path) -> None:
    client, db, _, _, _ = _make_client(tmp_path)

    # Ambiguous ticker returns candidates without silently picking one
    amb = client.post(
        "/api/v1/research/companies/compare",
        json={"companies": ["NOVA", "Alpha Tech Inc."]},
    )
    assert amb.status_code == 200
    assert amb.json()["status"] == "ambiguous_company"
    assert len(amb.json()["candidates"]) == 2

    # Valid comparison preserves incompatibility (USD Q3 vs EUR Q2) & discovers sector peer
    comp = client.post(
        "/api/v1/research/companies/compare",
        json={
            "companies": ["Alpha Tech Inc.", "Beta Cloud Corp."],
            "include_sector_candidates": True,
            "period": "last_30_days",
        },
    )
    assert comp.status_code == 200
    body = comp.json()
    rev_rows = [r for r in body["metric_comparison_table"] if r["metric_name"] == "revenue"]
    assert len(rev_rows) == 1
    assert rev_rows[0]["compatible"] is False
    assert any(c["canonical_name"] == "Gamma Systems Inc." for c in body["sector_candidates_note"])
    assert body["market_price_note"] == MARKET_PRICE_UNAVAILABLE_DISCLAIMER

    # Exceeding max company count rejected
    too_many = client.post(
        "/api/v1/research/companies/compare",
        json={"companies": ["ALPH", "BETA", "GAMA", "NOVA", "ExtraCo"]},
    )
    assert too_many.status_code == 422
    db.close()


def test_event_analysis_and_insufficient_evidence(tmp_path: Path) -> None:
    client, db, refs, _, _ = _make_client(tmp_path)

    ev_list = client.get("/api/v1/research/events?page=1&page_size=10")
    assert ev_list.status_code == 200
    assert ev_list.json()["total"] == 3

    ev_reg_id = refs["ev_reg"].id
    det = client.get(f"/api/v1/research/events/{ev_reg_id}")
    assert det.status_code == 200
    assert det.json()["document_count"] == 3

    analysis = client.post(f"/api/v1/research/events/{ev_reg_id}/analyze")
    assert analysis.status_code == 200
    ab = analysis.json()
    assert ab["qualitative_impact"] == "mixed"  # contradictions present
    assert ab["market_price_impact"] == MARKET_PRICE_UNAVAILABLE_DISCLAIMER
    assert ab["syndicated_count"] == 1
    assert ab["independent_source_estimate"] == 2
    assert len(ab["analytical_breakdown"]) == 8

    # Empty event returns insufficient_evidence
    ev_empty_id = refs["ev_empty"].id
    empty_res = client.post(f"/api/v1/research/events/{ev_empty_id}/analyze")
    assert empty_res.status_code == 200
    assert empty_res.json()["qualitative_impact"] == "insufficient_evidence"
    db.close()


def test_macro_endpoint_and_all_seven_report_types(tmp_path: Path) -> None:
    client, db, refs, _, _ = _make_client(tmp_path)

    macro = client.post(
        "/api/v1/research/macro/analyze",
        json={
            "series_ids": ["FP.CPI.TOTL.ZG", "MISSING_CODE"],
            "since": "2024-01-01T00:00:00Z",
            "until": "2026-12-31T00:00:00Z",
            "research_question": "How is US inflation trending?",
        },
    )
    assert macro.status_code == 200
    mb = macro.json()
    assert mb["not_found_series_ids"] == ["MISSING_CODE"]
    assert mb["indicators"][0]["latest_value"] == 2.6
    assert mb["indicators"][0]["trend"] == "falling"

    alpha_id = refs["alpha"].id
    ev_reg_id = refs["ev_reg"].id
    report_requests = [
        {"report_type": "company_intelligence", "company_id": alpha_id, "persist": True},
        {"report_type": "company_financial_news", "company_id": alpha_id, "persist": True},
        {"report_type": "competitor_comparison", "companies": ["ALPH", "BETA"], "persist": True},
        {"report_type": "financial_event_analysis", "event_id": ev_reg_id, "persist": True},
        {"report_type": "risk_and_opportunity", "company_id": alpha_id, "persist": True},
        {
            "report_type": "macroeconomic_intelligence",
            "series_ids": ["FP.CPI.TOTL.ZG"],
            "since": "2024-01-01T00:00:00Z",
            "until": "2026-12-31T00:00:00Z",
            "persist": True,
        },
        {"report_type": "sector_intelligence", "sector": "Technology", "persist": True},
    ]
    created_uids: list[str] = []
    for req in report_requests:
        r = client.post("/api/v1/research/reports/generate", json=req)
        assert r.status_code == 200, f"{req['report_type']} failed: {r.text}"
        body = r.json()
        assert body["persisted"] is True
        assert body["report"]["cover"]["brand"] == "FinNews"
        assert body["report"]["cover"]["report_type"] == req["report_type"]
        created_uids.append(body["report_uid"])

    listed = client.get("/api/v1/research/reports?page=1&page_size=4")
    assert listed.status_code == 200
    assert listed.json()["total"] == 7
    assert listed.json()["has_next"] is True

    fetched = client.get(f"/api/v1/research/reports/{created_uids[0]}")
    assert fetched.status_code == 200
    assert fetched.json()["report_uid"] == created_uids[0]
    assert len(fetched.json()["payload"]["references"]) >= 1
    db.close()


def test_orchestrator_llm_grounded_cache_quota_and_billing_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, db, refs, quota, _ = _make_client(tmp_path)
    billing_quota = QuotaManager(
        max_requests_per_minute=10, max_requests_per_day=50, cooldown_seconds=60
    )

    # 1. Invalid research_type returns 422
    bad = client.post("/api/v1/research/execute", json={"research_type": "unknown_mode"})
    assert bad.status_code == 422

    # 2. Ambiguous company stops cleanly without calling LLM
    amb = client.post(
        "/api/v1/research/execute",
        json={"research_type": "company_intelligence", "company": "NOVA", "use_llm": True},
    )
    assert amb.status_code == 200
    assert amb.json()["status"] == "ambiguous_company"
    assert amb.json()["plan"]["llm_used"] is False

    # 3. Grounded LLM synthesis via mocked Phase 6 provider + cache reuse
    valid_answer = {
        "answer": "Alpha Tech reported Q3 revenue with an ongoing regulatory probe.",
        "executive_summary": (
            "Mixed picture with conflicting revenue figures and regulatory scrutiny."
        ),
        "key_findings": [
            {
                "claim_id": "c1",
                "claim_text": "SEC filing cited Q3 2026 revenue of $10.0 billion.",
                "claim_type": "verified_evidence",
                "evidence_ids": ["ev-1"],
            }
        ],
        "company_analysis": ["Alpha Tech faces regulatory scrutiny."],
        "event_analysis": ["Clustered under regulatory_investigation."],
        "financial_metrics": [],
        "risks": ["Antitrust investigation."],
        "opportunities": [],
        "contradictions_summary": ["$10.0B vs $12.5B reported across two sources."],
        "limitations": ["Snippet-only evidence."],
    }
    fake = _FakeLLMProvider(payload=valid_answer)
    monkeypatch.setattr("app.api.routes.research.build_llm_provider", lambda _s: fake)

    first = client.post(
        "/api/v1/research/execute",
        json={
            "research_type": "company_intelligence",
            "company_id": refs["alpha"].id,
            "query": "Alpha Tech Q3 revenue regulatory probe",
            "use_llm": True,
        },
    )
    assert first.status_code == 200
    fb = first.json()
    assert fb["plan"]["llm_used"] is True
    assert fb["llm_synthesis"]["cache_hit"] is False
    assert fake.calls == 1

    second = client.post(
        "/api/v1/research/execute",
        json={
            "research_type": "company_intelligence",
            "company_id": refs["alpha"].id,
            "query": "Alpha Tech Q3 revenue regulatory probe",
            "use_llm": True,
        },
    )
    assert second.status_code == 200
    assert second.json()["llm_synthesis"]["cache_hit"] is True
    assert fake.calls == 1  # served from cache!

    # 4. Quota exhaustion degrades to evidence-only cleanly (never paid fallback)
    quota_err = _FakeLLMProvider(
        error=LLMQuotaError("Daily quota reached", category="daily_quota_exhausted")
    )
    monkeypatch.setattr("app.api.routes.research.build_llm_provider", lambda _s: quota_err)
    q_resp = client.post(
        "/api/v1/research/execute",
        json={
            "research_type": "risk_analysis",
            "company_id": refs["alpha"].id,
            "query": "Alpha Tech regulatory investigation risk",
            "use_llm": True,
        },
    )
    assert q_resp.status_code == 200
    qb = q_resp.json()
    assert qb["plan"]["llm_used"] is False
    assert qb["plan"]["llm_status"] == "evidence_only_quota_exceeded"
    assert len(qb["data"]["risks"]) >= 1

    # 5. Billing-required error permanently disables generation on a fresh QuotaManager
    client.app.dependency_overrides[get_quota_manager] = lambda: billing_quota
    billing_err = _FakeLLMProvider(error=LLMBillingRequiredError("Billing required"))
    monkeypatch.setattr("app.api.routes.research.build_llm_provider", lambda _s: billing_err)
    b_resp = client.post(
        "/api/v1/research/execute",
        json={
            "research_type": "opportunity_analysis",
            "company_id": refs["beta"].id,
            "query": "Beta Cloud AI product launch",
            "use_llm": True,
        },
    )
    assert b_resp.status_code == 200
    assert b_resp.json()["plan"]["llm_status"] == "evidence_only_billing_required"
    snap = billing_quota.snapshot()
    assert snap["disabled_category"] == "paid_billing_required"
    assert snap["paid_fallback_enabled"] is False
    assert snap["estimated_cost_inr"] == 0
    db.close()
