"""Deterministic unit tests for Phase 3 NLP/intelligence modules (no downloads)."""

from datetime import UTC, date, datetime

from app.intelligence.clustering import extract_keywords, jaccard_similarity
from app.intelligence.companies import normalize_company_name, parse_sec_company_tickers
from app.intelligence.events import detect_events
from app.intelligence.sentiment import LexiconFinancialSentimentAnalyzer, extract_company_context
from app.intelligence.summarizer import build_extractive_summary


def test_normalize_company_name_strips_legal_suffixes() -> None:
    assert normalize_company_name("Apple Inc.") == "apple"
    assert normalize_company_name("MICROSOFT CORPORATION") == "microsoft"
    assert normalize_company_name("Example Holdings PLC") == "example"


def test_parse_sec_company_tickers_deduplicates_ciks() -> None:
    payload = {
        "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
        "1": {"cik_str": "0000320193", "ticker": "AAPL", "title": "Apple Inc."},
        "2": {"cik_str": 789019, "ticker": "MSFT", "title": "MICROSOFT CORP"},
        "3": {"cik_str": "", "ticker": "BAD", "title": "Missing CIK"},
    }
    records = parse_sec_company_tickers(payload)
    assert len(records) == 2
    assert records[0].cik == "0000320193"
    assert records[0].primary_ticker == "AAPL"
    assert "apple" in records[0].aliases
    assert records[1].cik == "0000789019"


def test_lexicon_sentiment_classifies_positive_negative_neutral_and_empty() -> None:
    analyzer = LexiconFinancialSentimentAnalyzer()

    pos = analyzer.analyze("Company beats earnings estimates with strong revenue growth and profit")
    assert pos.sentiment_label == "positive"
    assert round(pos.positive_score + pos.negative_score + pos.neutral_score, 2) == 1.0
    assert 0.0 <= pos.confidence <= 1.0

    neg = analyzer.analyze("Regulator launches investigation after fraud and massive layoffs")
    assert neg.sentiment_label == "negative"
    assert neg.negative_score > neg.positive_score

    negated = analyzer.analyze("Management reported no layoffs and not a loss this quarter")
    assert negated.sentiment_label != "negative"

    neu = analyzer.analyze("The board held its scheduled quarterly administrative meeting today")
    assert neu.sentiment_label == "neutral"

    empty = analyzer.analyze("")
    assert empty.sentiment_label == "neutral"
    assert empty.neutral_score == 1.0


def test_extract_company_context_isolates_relevant_sentence() -> None:
    text = (
        "Alpha Corp posted strong profit growth. "
        "Meanwhile Beta Inc faced a major regulatory investigation and steep decline."
    )
    ctx = extract_company_context(text, ["Beta Inc"])
    assert "Beta Inc" in ctx
    assert "Alpha Corp" not in ctx


def test_detect_events_taxonomy_and_false_positive_protection() -> None:
    pub_dt = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)

    earnings = detect_events(
        title="Acme Corp beats Q4 earnings report as quarterly revenue rises",
        body="Net income expanded sharply during the quarter.",
        published_at=pub_dt,
        has_primary_company=True,
    )
    types = {evt.event_type for evt in earnings}
    assert "earnings_announcement" in types
    assert "revenue_update" in types
    assert "profit_loss_announcement" in types
    assert earnings[0].event_date == date(2026, 12, 20)

    rates = detect_events(
        title="Federal Reserve holds benchmark interest rate steady",
        body="FOMC statement cited cooling inflation and labor market balance.",
        published_at=pub_dt,
    )
    rate_types = {evt.event_type for evt in rates}
    assert "interest_rate_announcement" in rate_types

    # False-positive exclusions must suppress negated rumors.
    no_layoffs = detect_events(
        title="Company says it has no plans for layoffs this year",
        body="Executive clarified staffing remains stable.",
        published_at=pub_dt,
    )
    assert all(evt.event_type != "layoffs" for evt in no_layoffs)

    # Ambiguous phrase without context must not fire interest_rate_announcement.
    non_rate = detect_events(
        title="Adoption rate of electric scooters climbed in city parks",
        body="Local survey covered commuter habits.",
        published_at=pub_dt,
    )
    assert all(evt.event_type != "interest_rate_announcement" for evt in non_rate)


def test_extractive_summary_respects_completeness_and_length() -> None:
    headline = build_extractive_summary(
        document_id=1,
        title="Central bank releases policy minutes",
        snippet=None,
        description=None,
        permitted_content=None,
        content_completeness="metadata_only",
        processing_version="phase3-v1",
    )
    assert headline.summary_type == "headline_only"
    assert headline.summary_text == "Central bank releases policy minutes"

    snippet_sum = build_extractive_summary(
        document_id=2,
        title="Acme Corp announces quarterly dividend hike",
        snippet=(
            "Acme Corp announced a 10 percent quarterly dividend increase following strong cash "
            "flow generation. The board also reviewed long-term capital allocation priorities. "
            "Additional administrative footnotes appeared later in the release."
        ),
        description=None,
        permitted_content=None,
        content_completeness="snippet_only",
        processing_version="phase3-v1",
        max_sentences=2,
        max_chars=260,
    )
    assert snippet_sum.summary_type == "snippet_extractive"
    assert len(snippet_sum.summary_text) <= 260
    assert "dividend increase" in snippet_sum.summary_text


def test_keyword_jaccard_similarity() -> None:
    a = extract_keywords("Apple announces quarterly earnings beat and share buyback")
    b = extract_keywords("Apple reports quarterly earnings beat with buyback plan")
    c = extract_keywords("European central bank holds policy interest rate unchanged")
    assert jaccard_similarity(a, b) > 0.4
    assert jaccard_similarity(a, c) < 0.2
