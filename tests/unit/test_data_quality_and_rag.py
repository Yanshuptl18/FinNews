"""Phase 13 regression tests: World Bank, SEC entities, events, GDELT, and RAG abstention."""

from __future__ import annotations

import json
from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.ingestion.errors import ProviderRateLimitError
from app.ingestion.providers.gdelt import GdeltProvider
from app.ingestion.providers.sec_edgar import parse_sec_submissions
from app.ingestion.providers.world_bank import WorldBankProvider, parse_world_bank_payload
from app.ingestion.schemas import FetchRequest
from app.intelligence.companies import (
    CompanySeedRecord,
    parse_sec_company_tickers,
    upsert_company_records,
)
from app.intelligence.entities import CompanyEntityIndex, extract_and_resolve_entities
from app.intelligence.events import detect_events
from app.intelligence.pipeline import _extract_permitted_body
from app.models.document import Document
from app.rag.evidence.sufficiency import assess_evidence_sufficiency


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    engine = create_engine(f"sqlite:///{tmp_path / 'phase13.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


# ---------------------------------------------------------------------------
# 1. World Bank multi-country mapping
# ---------------------------------------------------------------------------


def test_world_bank_fetches_per_country_with_mrv_and_no_truncation() -> None:
    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        assert "mrv=" in str(request.url)
        # Extract single ISO3 country code from /v2/country/<ISO3>/indicator/<IND>
        parts = request.url.path.split("/")
        country = parts[3]
        indicator = parts[5]
        return httpx.Response(
            200,
            json=[
                {"page": 1, "pages": 1, "total": 2},
                [
                    {
                        "indicator": {"id": indicator, "value": f"Indicator {indicator}"},
                        "country": {"id": country[:2], "value": f"Country {country}"},
                        "countryiso3code": country,
                        "date": "2025",
                        "value": 2.5 if country != "JPN" else None,
                        "unit": "%",
                        "decimal": 1,
                    },
                    {
                        "indicator": {"id": indicator, "value": f"Indicator {indicator}"},
                        "country": {"id": country[:2], "value": f"Country {country}"},
                        "countryiso3code": country,
                        "date": "2024",
                        "value": 1.9,
                        "unit": "%",
                        "decimal": 1,
                    },
                ],
            ],
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    countries = ["WLD", "USA", "IND", "GBR", "JPN", "DEU"]
    provider = WorldBankProvider(
        indicators=["NY.GDP.MKTP.KD.ZG", "FP.CPI.TOTL.ZG"],
        countries=countries,
        http_client=client,
    )
    res = provider.fetch(FetchRequest(max_records=10))
    provider.close()

    keys = {(s.series_code, s.country_code) for s in res.economic_series}
    assert len(keys) == 12
    for ind in ("NY.GDP.MKTP.KD.ZG", "FP.CPI.TOTL.ZG"):
        for c in countries:
            assert (ind, c) in keys
    # Missing value for JPN 2025 stays None (never coerced to 0).
    jpn_series = next(
        s
        for s in res.economic_series
        if s.series_code == "NY.GDP.MKTP.KD.ZG" and s.country_code == "JPN"
    )
    obs_2025 = next(o for o in jpn_series.observations if o.observation_date.year == 2025)
    assert obs_2025.value is None


def test_world_bank_rejects_blank_country_code() -> None:
    payload: list[Any] = [
        {"pages": 1},
        [
            {
                "indicator": {"id": "NY.GDP.MKTP.KD.ZG", "value": "GDP"},
                "country": {"id": "", "value": "Unknown"},
                "countryiso3code": "",
                "date": "2025",
                "value": 1.0,
            }
        ],
    ]
    series, _pages, failed = parse_world_bank_payload(
        payload, fallback_indicator="NY.GDP.MKTP.KD.ZG"
    )
    assert series == []
    assert failed == 1


# ---------------------------------------------------------------------------
# 2. SEC company entity resolution
# ---------------------------------------------------------------------------


def test_sec_company_seeding_resolution_and_ambiguity_guards(sqlite_session: Session) -> None:
    raw_tickers = {
        "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
        "1": {"cik_str": 789019, "ticker": "MSFT", "title": "MICROSOFT CORP"},
        "2": {"cik_str": 1652044, "ticker": "GOOGL", "title": "Alphabet Inc."},
        "3": {"cik_str": "invalid", "ticker": "BAD", "title": "Invalid Co"},
    }
    selected = parse_sec_company_tickers(
        raw_tickers, target_ciks={"0000320193", "789019"}
    )
    assert {r.cik for r in selected} == {"0000320193", "0000789019"}
    assert {r.primary_ticker for r in selected} == {"AAPL", "MSFT"}

    ins1, upd1, idents1 = upsert_company_records(sqlite_session, selected)
    assert ins1 == 2 and upd1 == 0 and idents1 >= 6
    # Idempotent repeat.
    ins2, upd2, idents2 = upsert_company_records(sqlite_session, selected)
    assert ins2 == 0 and upd2 == 0 and idents2 == 0

    # Add two distinct companies sharing an ambiguous alias.
    upsert_company_records(
        sqlite_session,
        [
            CompanySeedRecord(
                canonical_name="Aurora Energy Corp.",
                cik="0009000001",
                aliases=("Aurora",),
            ),
            CompanySeedRecord(
                canonical_name="Aurora Biotech Inc.",
                cik="0009000002",
                aliases=("Aurora",),
            ),
        ],
    )
    idx = CompanyEntityIndex(sqlite_session)

    # Apple resolves via CIK metadata.
    aapl_ents = extract_and_resolve_entities(
        title="Apple Inc. — Form 10-K (2026-11-03)",
        body="Official SEC Form 10-K filed by Apple Inc.",
        index=idx,
        metadata={"cik": "0000320193"},
    )
    assert any(e.resolution_status == "resolved" and e.is_primary_company for e in aapl_ents)

    # Microsoft resolves via normalized legal name / CIK.
    msft_ents = extract_and_resolve_entities(
        title="MICROSOFT CORP — Form 8-K (2026-12-09)",
        body="Official SEC Form 8-K filed by MICROSOFT CORP.",
        index=idx,
        metadata={"cik": "0000789019"},
    )
    assert any(e.resolution_status == "resolved" and e.is_primary_company for e in msft_ents)

    # Ambiguous alias never silently picks one company.
    ambig_ents = extract_and_resolve_entities(
        title="Aurora reports quarterly update",
        body="Aurora expanded operations.",
        index=idx,
    )
    assert any(e.resolution_status == "ambiguous" and e.company_id is None for e in ambig_ents)

    # Unknown corporate entity remains unresolved.
    unk_ents = extract_and_resolve_entities(
        title="Quantum Mars Mining Corp. announces plans",
        body="Unlisted entity.",
        index=idx,
    )
    assert any(e.resolution_status == "unresolved" and e.company_id is None for e in unk_ents)


# ---------------------------------------------------------------------------
# 3. SEC event classification and duplicate description cleanup
# ---------------------------------------------------------------------------


def test_sec_filing_event_classification_and_no_duplicate_descriptions() -> None:
    pub = datetime(2026, 11, 3, tzinfo=UTC)

    ev_10k = detect_events(
        title="Apple Inc. — Form 10-K (2026-11-03)",
        body="10-K",
        published_at=pub,
        has_primary_company=True,
        document_type="regulatory_filing",
    )
    assert ev_10k[0].event_type == "annual_filing"
    assert all(e.event_type != "earnings_announcement" for e in ev_10k)
    assert ev_10k[0].description == "Apple Inc. — Form 10-K (2026-11-03)"

    ev_10q = detect_events(
        title="Apple Inc. — Form 10-Q (2026-08-01)",
        body="10-Q",
        published_at=pub,
        document_type="regulatory_filing",
    )
    assert ev_10q[0].event_type == "quarterly_filing"
    assert ev_10q[0].description == "Apple Inc. — Form 10-Q (2026-08-01)"

    ev_8k = detect_events(
        title="MICROSOFT CORP — Form 8-K (2026-12-09)",
        body="8-K",
        published_at=pub,
        document_type="regulatory_filing",
    )
    assert ev_8k[0].event_type == "current_report"
    assert ev_8k[0].description == "MICROSOFT CORP — Form 8-K (2026-12-09)"

    # Genuine earnings announcements still classify properly.
    ev_earn = detect_events(
        title="Acme beats quarterly earnings estimates",
        body="Acme reported Q4 earnings beat with strong margin expansion.",
        published_at=pub,
    )
    assert ev_earn[0].event_type == "earnings_announcement"

    # `_extract_permitted_body` deduplicates identical or overlapping snippet/description.
    doc_dup = Document(
        source_id=1,
        title="Apple Inc. — Form 10-K",
        snippet="10-K",
        description="10-K",
        original_url="https://example.com/10k",
        canonical_url="https://example.com/10k",
        publisher="SEC",
        content_hash="abc",
        content_completeness="metadata_only",
    )
    assert _extract_permitted_body(doc_dup) == "10-K"

    doc_overlap = Document(
        source_id=1,
        title="SEC Charges Firm",
        snippet="The SEC charged Broad Street Capital Markets LLC today in a fraud scheme.",
        description="The SEC charged Broad Street Capital Markets LLC today.",
        original_url="https://example.com/sec",
        canonical_url="https://example.com/sec",
        publisher="SEC",
        content_hash="def",
        content_completeness="snippet_only",
    )
    body = _extract_permitted_body(doc_overlap)
    assert body.count("Broad Street Capital Markets LLC") == 1

    # `parse_sec_submissions` avoids bare "10-K" snippet.
    docs, failed = parse_sec_submissions(
        {
            "cik": "320193",
            "name": "Apple Inc.",
            "tickers": ["AAPL"],
            "filings": {
                "recent": {
                    "form": ["10-K"],
                    "filingDate": ["2026-11-03"],
                    "accessionNumber": ["0000320193-26-000026"],
                    "primaryDocument": ["aapl-20260926.htm"],
                    "primaryDocDescription": ["10-K"],
                }
            },
        },
        allowed_forms={"10-K"},
    )
    assert failed == 0
    assert docs[0].snippet == "Official SEC Form 10-K filed by Apple Inc."


# ---------------------------------------------------------------------------
# 4. GDELT resilience (fast-fail, cooldown, stop batch on 429)
# ---------------------------------------------------------------------------


def test_gdelt_caps_retries_stops_batch_and_activates_cooldown() -> None:
    GdeltProvider.reset_cooldown()
    call_count = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(429, headers={"retry-after": "0"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = GdeltProvider(
        default_queries=["query one", "query two"],
        max_retries=5,  # Must be capped internally to 1.
        cooldown_seconds=60.0,
        http_client=client,
    )
    with pytest.raises(ProviderRateLimitError):
        provider.fetch(FetchRequest(max_records=5))

    # 1 initial attempt + 1 retry on first query; stops before second query.
    assert call_count == 2

    # Subsequent call fails fast from cooldown with ZERO additional HTTP calls.
    with pytest.raises(ProviderRateLimitError, match="temporarily paused"):
        provider.fetch(FetchRequest(max_records=5))
    assert call_count == 2
    provider.close()
    GdeltProvider.reset_cooldown()


# ---------------------------------------------------------------------------
# 5. Deterministic synthetic RAG relevance & abstention evaluation
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SufficiencyEvalCase:
    name: str
    category: str
    expected_status: str
    selected_count: int
    valid_citation_count: int
    distinct_publishers: int
    top_rerank_score: float
    required_company_ids: tuple[int, ...]
    covered_company_ids: tuple[int, ...]
    best_dense_score: float | None
    has_lexical_match: bool
    matched_query_term_ratio: float | None
    should_call_llm: bool


SYNTHETIC_EVAL_CASES: tuple[SufficiencyEvalCase, ...] = (
    SufficiencyEvalCase(
        "fed_capital_answerable",
        "clearly_answerable",
        "sufficient",
        3,
        3,
        2,
        0.72,
        (),
        (),
        0.71,
        True,
        0.75,
        True,
    ),
    SufficiencyEvalCase(
        "multi_company_one_missing",
        "partially_answerable",
        "partially_sufficient",
        2,
        2,
        2,
        0.65,
        (1, 2),
        (1,),
        0.68,
        True,
        0.55,
        True,
    ),
    SufficiencyEvalCase(
        "completely_unrelated_topic",
        "completely_unanswerable",
        "insufficient",
        8,
        8,
        3,
        0.54,  # High prior-inflated rerank score from recency/source priors.
        (),
        (),
        0.41,
        False,
        0.0,
        False,
    ),
    SufficiencyEvalCase(
        "lexical_exact_match_single_source",
        "lexical_match",
        "partially_sufficient",
        1,
        1,
        1,
        0.58,
        (),
        (),
        None,
        True,
        0.80,
        True,
    ),
    SufficiencyEvalCase(
        "semantic_paraphrase_strong_dense",
        "semantic_match",
        "sufficient",
        2,
        2,
        2,
        0.66,
        (),
        (),
        0.74,
        False,
        0.50,
        True,
    ),
    SufficiencyEvalCase(
        "unrelated_company_tesla_robotaxi",
        "unrelated_company",
        "insufficient",
        8,
        8,
        3,
        0.52,
        (),
        (),
        0.46,
        False,
        0.0,
        False,
    ),
    SufficiencyEvalCase(
        "future_unrecorded_event_2029",
        "future_event",
        "insufficient",
        5,
        5,
        2,
        0.49,
        (),
        (),
        0.44,
        False,
        0.0,
        False,
    ),
)


def test_synthetic_rag_relevance_and_abstention_evaluation() -> None:
    unnecessary_llm_calls = 0
    false_answers = 0
    correct_abstentions = 0
    total_unanswerable = 0

    for case in SYNTHETIC_EVAL_CASES:
        assessment = assess_evidence_sufficiency(
            retrieval_unavailable=False,
            selected_count=case.selected_count,
            valid_citation_count=case.valid_citation_count,
            distinct_publishers=case.distinct_publishers,
            top_rerank_score=case.top_rerank_score,
            required_company_ids=case.required_company_ids,
            covered_company_ids=case.covered_company_ids,
            has_potential_contradictions=False,
            metadata_only_fraction=0.25,
            degraded=False,
            best_dense_score=case.best_dense_score,
            has_lexical_match=case.has_lexical_match,
            matched_query_term_ratio=case.matched_query_term_ratio,
        )
        assert assessment.status == case.expected_status, f"{case.name}: {assessment}"
        would_call_llm = assessment.status in ("sufficient", "partially_sufficient")
        if not case.should_call_llm:
            total_unanswerable += 1
            if would_call_llm:
                unnecessary_llm_calls += 1
                false_answers += 1
            else:
                correct_abstentions += 1

    assert total_unanswerable == 3
    assert correct_abstentions == 3
    assert false_answers == 0
    assert unnecessary_llm_calls == 0
    # Emit compact summary line for test log readability (sanity check json serializable).
    assert json.dumps({"abstentions": correct_abstentions, "false_answers": false_answers})
