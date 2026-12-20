"""Integration tests for Phase 6 AssistantService, claim verification, caching, and APIs."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.routes.assistant import get_quota_manager, get_response_cache
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.ingestion.normalization import compute_content_hash
from app.intelligence.companies import CompanySeedRecord, upsert_company_records
from app.intelligence.pipeline import IntelligencePipeline
from app.knowledge.pipeline import KnowledgeBasePipeline
from app.llm.base import BaseLLMProvider
from app.llm.cache.response_cache import LLMResponseCache
from app.llm.exceptions import LLMBillingRequiredError
from app.llm.models import (
    GroundedClaimDraft,
    LLMGenerationRequest,
    LLMGenerationResponse,
    ModelStructuredAnswer,
    TokenUsage,
)
from app.llm.quota.manager import QuotaManager
from app.llm.service import AssistantService
from app.main import create_app
from app.models.data_source import DataSource
from app.models.document import Document

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class MockLLMProvider(BaseLLMProvider):
    def __init__(
        self,
        *,
        configured: bool = True,
        raise_billing: bool = False,
        answer_factory: object = None,
    ) -> None:
        self._configured = configured
        self._raise_billing = raise_billing
        self._answer_factory = answer_factory
        self.calls = 0

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return "gemini-3.5-flash-lite"

    def is_configured(self) -> tuple[bool, str | None]:
        if not self._configured:
            return False, "GEMINI_API_KEY is not configured."
        return True, None

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        raise NotImplementedError

    async def generate_structured(
        self,
        request: LLMGenerationRequest,
        output_model: type[SchemaT],
    ) -> tuple[SchemaT, LLMGenerationResponse]:
        self.calls += 1
        if self._raise_billing:
            raise LLMBillingRequiredError("Paid billing required.")
        if callable(self._answer_factory):
            built = self._answer_factory()
        else:
            built = ModelStructuredAnswer(
                answer="Acme reported Q3 2026 revenue of $10 billion per SEC filing.",
                executive_summary="Acme Q3 2026 revenue was $10 billion.",
                key_findings=[
                    GroundedClaimDraft(
                        claim_id="c-1",
                        claim_text="Acme reported Q3 2026 revenue of $10 billion.",
                        claim_type="verified_evidence",
                        evidence_ids=["ev-1"],
                    )
                ],
                company_analysis=["Acme reported quarterly revenue."],
                event_analysis=["Form 10-Q released."],
                financial_metrics=[],
                risks=[],
                opportunities=[],
                contradictions_summary=[],
                limitations=[],
            )
        return built, LLMGenerationResponse(  # type: ignore[return-value]
            text="{}",
            provider_name="gemini",
            model_name="gemini-3.5-flash-lite",
            usage=TokenUsage(prompt_tokens=90, output_tokens=60, total_tokens=150),
        )


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_path = tmp_path / "finnews_phase6_test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _seed_grounded_corpus(session: Session) -> list[Document]:
    upsert_company_records(
        session,
        [
            CompanySeedRecord(
                canonical_name="Acme Semiconductor Inc.",
                primary_ticker="ACME",
                exchange="NASDAQ",
                country_code="USA",
                cik="0000100001",
                aliases=("Acme Semi",),
            )
        ],
    )
    sec = DataSource(name="sec_edgar", provider_type="sec_edgar", base_url="https://data.sec.gov/")
    rss = DataSource(name="rss", provider_type="rss", base_url="https://example.com/rss")
    session.add_all([sec, rss])
    session.flush()

    specs = [
        (
            sec.id,
            "Acme Semiconductor Q3 2026 earnings release reports revenue of $10 billion",
            "Official Form 10-Q reports Acme Q3 2026 revenue of $10 billion.",
            "U.S. Securities and Exchange Commission",
        ),
        (
            rss.id,
            "Acme Semiconductor confirms $10 billion Q3 2026 revenue result",
            "Financial Daily notes Acme posted $10 billion in Q3 2026 revenue.",
            "Financial Daily",
        ),
    ]
    docs: list[Document] = []
    for idx, (src_id, title, snippet, pub) in enumerate(specs, start=1):
        doc = Document(
            source_id=src_id,
            document_type="news_article",
            title=title,
            snippet=snippet,
            original_url=f"https://example.com/p6-{idx}",
            canonical_url=f"https://example.com/p6-{idx}",
            publisher=pub,
            language="en",
            published_at=datetime(2026, 12, 20, 9, idx, tzinfo=UTC),
            content_hash=compute_content_hash(title=title, publisher=pub, snippet=snippet),
            content_completeness="snippet_only",
        )
        session.add(doc)
        docs.append(doc)
    session.commit()

    IntelligencePipeline().process_batch(session, batch_size=10)
    KnowledgeBasePipeline(embedding_provider=None).run(session, batch_size=10, embed=False)
    return docs


def test_assistant_gates_insufficient_caches_and_verifies_citations(
    sqlite_session: Session,
) -> None:
    _seed_grounded_corpus(sqlite_session)
    settings = Settings(app_env="test", gemini_api_key="")
    llm = MockLLMProvider()
    quota = QuotaManager(max_requests_per_minute=10, max_requests_per_day=50)
    cache = LLMResponseCache(ttl_seconds=300, max_entries=16)
    svc = AssistantService(
        settings=settings, llm_provider=llm, quota_manager=quota, response_cache=cache
    )

    async def run() -> None:
        # 1. Insufficient evidence MUST skip LLM call completely.
        insuff = await svc.answer(sqlite_session, query="unrelated fusion reactor patent news")
        assert insuff.answer_status == "evidence_only_insufficient"
        assert llm.calls == 0

        # 2. Valid query generates grounded answer with server-validated DB citations.
        first = await svc.answer(sqlite_session, query="Acme Q3 2026 earnings revenue")
        assert first.answer_status in ("grounded", "grounded_with_limitations")
        assert first.cache_hit is False
        assert llm.calls == 1
        assert len(first.citations) == 1
        assert first.citations[0].source_url.startswith("https://example.com/")
        assert first.usage.total_tokens == 150

        # 3. Repeat identical query returns cached answer (0 new LLM calls!).
        second = await svc.answer(sqlite_session, query="Acme Q3 2026 earnings revenue")
        assert second.cache_hit is True
        assert llm.calls == 1

    asyncio.run(run())


def test_assistant_rejects_fabricated_ids_and_unsupported_numbers(
    sqlite_session: Session,
) -> None:
    _seed_grounded_corpus(sqlite_session)
    settings = Settings(app_env="test", gemini_api_key="")

    def bogus_answer() -> ModelStructuredAnswer:
        return ModelStructuredAnswer(
            answer="Acme earned $999 billion according to secret report.",
            executive_summary="Fabricated summary.",
            key_findings=[
                GroundedClaimDraft(
                    claim_id="f-1",
                    claim_text="Acme reported revenue of $999 billion.",
                    claim_type="verified_evidence",
                    evidence_ids=["ev-1"],
                ),
                GroundedClaimDraft(
                    claim_id="f-2",
                    claim_text="Secret report claims growth.",
                    claim_type="publisher_reported_claim",
                    evidence_ids=["ev-999"],
                ),
            ],
        )

    llm = MockLLMProvider(answer_factory=bogus_answer)
    svc = AssistantService(
        settings=settings,
        llm_provider=llm,
        quota_manager=QuotaManager(),
        response_cache=LLMResponseCache(),
    )
    res = asyncio.run(svc.answer(sqlite_session, query="Acme Q3 2026 revenue"))
    assert res.answer_status == "rejected_unverified_claims"
    assert res.answer is None
    statuses = {c.verification_status for c in res.key_findings}
    assert "unsupported" in statuses
    assert "invalid_reference" in statuses


def test_assistant_disables_on_billing_required(sqlite_session: Session) -> None:
    _seed_grounded_corpus(sqlite_session)
    settings = Settings(app_env="test", gemini_api_key="")
    llm = MockLLMProvider(raise_billing=True)
    quota = QuotaManager()
    svc = AssistantService(
        settings=settings,
        llm_provider=llm,
        quota_manager=quota,
        response_cache=LLMResponseCache(),
    )
    res = asyncio.run(svc.answer(sqlite_session, query="Acme Q3 2026 revenue"))
    assert res.answer_status == "evidence_only_billing_required"
    assert quota.snapshot()["disabled_category"] == "paid_billing_required"
    # Second request blocked locally without calling provider again.
    res2 = asyncio.run(svc.answer(sqlite_session, query="Acme Q3 2026 revenue"))
    assert res2.answer_status == "evidence_only_billing_required"
    assert llm.calls == 1


def test_assistant_public_apis_without_gemini_key(sqlite_session: Session) -> None:
    _seed_grounded_corpus(sqlite_session)
    settings = Settings(app_env="test", rate_limit_enabled=False, gemini_api_key="")
    quota = QuotaManager()
    cache = LLMResponseCache()
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: sqlite_session
    app.dependency_overrides[get_quota_manager] = lambda: quota
    app.dependency_overrides[get_response_cache] = lambda: cache

    with TestClient(app) as client:
        st = client.get("/api/v1/assistant/status")
        assert st.status_code == 200
        assert st.json()["llm"]["configured"] is False
        assert st.json()["llm"]["paid_fallback_enabled"] is False
        assert st.json()["llm"]["local_llm_enabled"] is False

        qt = client.get("/api/v1/assistant/quota")
        assert qt.status_code == 200
        assert qt.json()["quota"]["paid_fallback_enabled"] is False

        ans = client.post(
            "/api/v1/assistant/answer",
            json={"query": "Acme Q3 2026 revenue", "answer_style": "executive_brief"},
        )
        assert ans.status_code == 200
        body = ans.json()
        assert body["answer_status"] == "evidence_only_unavailable"
        assert body["answer"] is None
        assert body["evidence_count"] >= 1
