"""Unit tests for URL/text/timestamp normalization and three-level deduplication."""

from datetime import UTC, datetime

from app.ingestion.deduplication import (
    compute_similarity_fingerprint,
    deduplicate_batch,
)
from app.ingestion.normalization import (
    compute_content_hash,
    normalize_language,
    normalize_publisher,
    normalize_text,
    normalize_url,
    parse_to_utc,
)
from app.ingestion.schemas import NormalizedDocument


def _make_doc(
    url: str,
    title: str,
    publisher: str = "Example News",
    snippet: str = "Text",
) -> NormalizedDocument:
    canonical = normalize_url(url)
    return NormalizedDocument(
        title=title,
        original_url=url,
        canonical_url=canonical,
        publisher=publisher,
        content_hash=compute_content_hash(title=title, publisher=publisher, snippet=snippet),
        snippet=snippet,
        content_completeness="snippet_only",
    )


def test_normalize_url_strips_tracking_params_and_normalizes_host() -> None:
    raw = "HTTPS://Example.COM:443/markets/report/?utm_source=x&b=2&fbclid=abc&a=1#section"
    assert normalize_url(raw) == "https://example.com/markets/report?a=1&b=2"


def test_normalize_text_strips_html_and_whitespace() -> None:
    raw = "<p>Central bank &amp; treasury <b>update</b>\n\nreleased.</p>"
    assert normalize_text(raw) == "Central bank & treasury update released."


def test_normalize_language_and_publisher() -> None:
    assert normalize_language("English") == "en"
    assert normalize_language("en-US") == "en"
    assert normalize_language("German") == "de"
    assert normalize_language("") is None
    assert normalize_publisher(None, fallback_url="https://www.reuters.com/world") == "reuters.com"


def test_parse_to_utc_handles_gdelt_iso_and_rfc2822() -> None:
    assert parse_to_utc("20261220T063000Z") == datetime(2026, 12, 20, 6, 30, 0, tzinfo=UTC)
    assert parse_to_utc("2026-12-20T08:30:00+02:00") == datetime(
        2026, 12, 20, 6, 30, 0, tzinfo=UTC
    )
    assert parse_to_utc("Sun, 20 Dec 2026 06:30:00 GMT") == datetime(
        2026, 12, 20, 6, 30, 0, tzinfo=UTC
    )
    assert parse_to_utc("not-a-date") is None


def test_deduplicate_batch_removes_url_and_hash_dupes_but_keeps_distinct_publishers() -> None:
    d1 = _make_doc(
        "https://example.com/story?utm_source=rss",
        "Rates held steady",
        publisher="Publisher A",
        snippet="Summary A",
    )
    d2 = _make_doc(
        "https://example.com/story",
        "Rates held steady",
        publisher="Publisher A",
        snippet="Summary A",
    )
    d3 = _make_doc(
        "https://mirror.example.org/other-url",
        "Rates held steady",
        publisher="Publisher A",
        snippet="Summary A",
    )
    # Same topic, different publisher and snippet — must be preserved!
    d4 = _make_doc(
        "https://second.example.net/rates-analysis",
        "Rates held steady",
        publisher="Publisher B",
        snippet="Independent reporting from Publisher B",
    )

    result = deduplicate_batch([d1, d2, d3, d4])
    assert len(result.unique_documents) == 2
    assert result.duplicate_count == 2
    assert {doc.publisher for doc in result.unique_documents} == {"Publisher A", "Publisher B"}


def test_similarity_fingerprint_is_deterministic() -> None:
    fp1 = compute_similarity_fingerprint("Federal Reserve holds benchmark rate unchanged")
    fp2 = compute_similarity_fingerprint("Federal Reserve holds benchmark rate unchanged!")
    assert fp1 == fp2
    assert len(fp1) > 0
