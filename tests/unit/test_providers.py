"""Deterministic fixture-based unit tests for all five provider parsers and HTTP errors."""

from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
import pytest

from app.ingestion.errors import ProviderConfigError, ProviderRateLimitError, ProviderResponseError
from app.ingestion.http import ResilientHttpClient
from app.ingestion.providers.fred import FredProvider, parse_fred_series
from app.ingestion.providers.gdelt import parse_gdelt_payload
from app.ingestion.providers.rss import parse_rss_feed
from app.ingestion.providers.sec_edgar import SecEdgarProvider, normalize_cik, parse_sec_submissions
from app.ingestion.providers.world_bank import parse_world_bank_date, parse_world_bank_payload
from app.ingestion.schemas import FetchRequest


def test_parse_gdelt_payload_extracts_metadata_and_skips_bad_rows() -> None:
    payload = {
        "articles": [
            {
                "url": "https://news.example.com/fed-update?utm_source=gdelt",
                "title": "Global Bond Yields Edge Lower After Policy Statement",
                "domain": "news.example.com",
                "seendate": "20261220T050000Z",
                "language": "English",
                "sourcecountry": "United States",
            },
            {"title": "Missing URL should fail"},
        ]
    }
    docs, failed = parse_gdelt_payload(payload, query="bond yields")
    assert len(docs) == 1
    assert failed == 1
    doc = docs[0]
    assert doc.canonical_url == "https://news.example.com/fed-update"
    assert doc.publisher == "news.example.com"
    assert doc.language == "en"
    assert doc.published_at == datetime(2026, 12, 20, 5, 0, 0, tzinfo=UTC)
    assert doc.content_completeness == "metadata_only"
    assert doc.permitted_content is None


def test_parse_gdelt_payload_rejects_non_list_articles() -> None:
    with pytest.raises(ProviderResponseError):
        parse_gdelt_payload({"articles": "unexpected"}, query="test")


def test_parse_rss_feed_normalizes_entries_and_infers_central_bank_type() -> None:
    xml = """<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0">
      <channel>
        <title>Federal Reserve Press Releases</title>
        <link>https://www.federalreserve.gov</link>
        <language>en-us</language>
        <item>
          <title>Federal Reserve issues FOMC statement</title>
          <link>https://www.federalreserve.gov/newsevents/pressreleases/monetary20261220a.htm</link>
          <guid>fed-2026-12-20</guid>
          <pubDate>Sun, 20 Dec 2026 14:00:00 GMT</pubDate>
          <description>&lt;p&gt;Summary statement text.&lt;/p&gt;</description>
        </item>
        <item>
          <title>Invalid item without link</title>
        </item>
      </channel>
    </rss>"""
    docs, failed, _warnings = parse_rss_feed(
        xml, feed_url="https://www.federalreserve.gov/feeds/press_all.xml"
    )
    assert len(docs) == 1
    assert failed == 1
    doc = docs[0]
    assert doc.document_type == "central_bank_release"
    assert doc.content_completeness == "snippet_only"
    assert doc.snippet == "Summary statement text."
    assert doc.language == "en"
    assert doc.published_at == datetime(2026, 12, 20, 14, 0, 0, tzinfo=UTC)


def test_parse_rss_feed_raises_on_malformed_xml_with_no_entries() -> None:
    with pytest.raises(ProviderResponseError):
        parse_rss_feed("<not-valid-xml", feed_url="https://example.com/bad.xml")


def test_parse_sec_submissions_filters_forms_and_builds_filing_url() -> None:
    payload = {
        "cik": "320193",
        "name": "Example Corp",
        "tickers": ["EXMP"],
        "filings": {
            "recent": {
                "form": ["10-K", "4", "8-K"],
                "filingDate": ["2026-11-01", "2026-11-05", "2026-11-10"],
                "accessionNumber": [
                    "0000320193-26-000101",
                    "0000320193-26-000102",
                    "0000320193-26-000103",
                ],
                "primaryDocument": ["exmp-10k.htm", "form4.xml", "exmp-8k.htm"],
                "reportDate": ["2026-09-30", "2026-11-04", "2026-11-09"],
                "primaryDocDescription": ["Annual Report", "Insider", "Current Report"],
            }
        },
    }
    assert normalize_cik("320193") == "0000320193"
    docs, failed = parse_sec_submissions(payload, allowed_forms={"10-K", "10-Q", "8-K"})
    assert failed == 0
    assert len(docs) == 2
    assert docs[0].document_type == "regulatory_filing"
    assert docs[0].content_completeness == "metadata_only"
    assert docs[0].external_id == "0000320193-26-000101"
    assert (
        docs[0].original_url
        == "https://www.sec.gov/Archives/edgar/data/320193/000032019326000101/exmp-10k.htm"
    )
    assert docs[0].metadata["cik"] == "0000320193"


def test_sec_provider_rejects_invalid_user_agent() -> None:
    provider = SecEdgarProvider(
        user_agent="BadAgentNoEmail",
        default_ciks=["0000320193"],
        form_types=["10-K"],
    )
    configured, reason = provider.is_configured()
    assert configured is False
    assert reason is not None
    with pytest.raises(ProviderConfigError):
        provider.fetch(FetchRequest())
    provider.close()


def test_parse_world_bank_payload_preserves_none_and_parses_dates() -> None:
    assert parse_world_bank_date("2025") == date(2025, 1, 1)
    assert parse_world_bank_date("2025Q2") == date(2025, 4, 1)
    assert parse_world_bank_date("2025M03") == date(2025, 3, 1)
    assert parse_world_bank_date("bad") is None

    payload = [
        {"page": 1, "pages": 2, "total": 2},
        [
            {
                "indicator": {"id": "FP.CPI.TOTL.ZG", "value": "Inflation, consumer prices"},
                "country": {"id": "US", "value": "United States"},
                "countryiso3code": "USA",
                "date": "2024",
                "value": 2.95,
                "unit": "%",
                "decimal": 1,
            },
            {
                "indicator": {"id": "FP.CPI.TOTL.ZG", "value": "Inflation, consumer prices"},
                "country": {"id": "US", "value": "United States"},
                "countryiso3code": "USA",
                "date": "2025",
                "value": None,
                "unit": "%",
                "decimal": 1,
            },
        ],
    ]
    series_list, total_pages, failed = parse_world_bank_payload(
        payload, fallback_indicator="FP.CPI.TOTL.ZG"
    )
    assert total_pages == 2
    assert failed == 0
    assert len(series_list) == 1
    obs = {item.observation_date: item.value for item in series_list[0].observations}
    assert obs[date(2024, 1, 1)] == Decimal("2.95")
    # Missing value must stay None, NEVER 0.
    assert obs[date(2025, 1, 1)] is None


def test_parse_fred_series_converts_dot_to_none() -> None:
    series_payload = {
        "seriess": [
            {
                "id": "CPIAUCSL",
                "title": "Consumer Price Index for All Urban Consumers",
                "units": "Index 1982-1984=100",
                "frequency": "Monthly",
                "notes": "Sample notes",
            }
        ]
    }
    obs_payload = {
        "observations": [
            {"date": "2026-10-01", "value": "315.42"},
            {"date": "2026-11-01", "value": "."},
            {"date": "bad-date", "value": "123"},
        ]
    }
    series, failed = parse_fred_series(series_payload, obs_payload, series_id="CPIAUCSL")
    assert failed == 1
    assert series.series_code == "CPIAUCSL"
    assert series.country_code == "USA"
    assert len(series.observations) == 2
    assert series.observations[0].value == Decimal("315.42")
    assert series.observations[1].value is None


def test_fred_provider_handles_missing_api_key_safely() -> None:
    provider = FredProvider(api_key="", default_series_ids=["CPIAUCSL"])
    configured, reason = provider.is_configured()
    assert configured is False
    assert "FRED_API_KEY" in (reason or "")
    with pytest.raises(ProviderConfigError):
        provider.fetch(FetchRequest())
    provider.close()


def test_resilient_http_client_retries_and_raises_rate_limit() -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429, headers={"Retry-After": "0"})

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as raw_client:
        client = ResilientHttpClient(
            provider_name="TestProvider",
            max_retries=2,
            requests_per_second=1000.0,
            backoff_base_seconds=0.0,
            client=raw_client,
        )
        with pytest.raises(ProviderRateLimitError):
            client.get("https://example.com/data")
    assert attempts == 3
