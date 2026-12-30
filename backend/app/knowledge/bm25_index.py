"""Inverted-index maintenance helpers for genuine SQL-backed Okapi BM25."""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.knowledge import Bm25Posting, Bm25Term

BM25_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "how",
        "did",
        "does",
        "do",
        "will",
        "with",
    }
)

_BM25_TOKEN_RE = re.compile(r"[a-z0-9]+")
_ISO_DATE_IN_TEXT_RE = re.compile(r"\b(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b")

_MONTH_NAMES: dict[int, tuple[str, str]] = {
    1: ("january", "jan"),
    2: ("february", "feb"),
    3: ("march", "mar"),
    4: ("april", "apr"),
    5: ("may", "may"),
    6: ("june", "jun"),
    7: ("july", "jul"),
    8: ("august", "aug"),
    9: ("september", "sep"),
    10: ("october", "oct"),
    11: ("november", "nov"),
    12: ("december", "dec"),
}

_REGULATOR_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("reserve bank of india", ("rbi",)),
    ("securities and exchange board of india", ("sebi",)),
    ("securities and exchange commission", ("sec",)),
    ("federal reserve", ("fed", "frb")),
    ("european central bank", ("ecb",)),
    ("bank of england", ("boe",)),
    ("bank for international settlements", ("bis",)),
)


def extract_bm25_alias_tokens(
    chunk_text: str,
    *,
    publisher: str | None = None,
    source_name: str | None = None,
    published_at: datetime | None = None,
) -> list[str]:
    """Derive canonical date & regulator alias tokens for BM25 without modifying chunk_text.

    Ensures ISO dates like '2026-11-09' match 'november 2026' and full regulator names like
    'Reserve Bank of India' match 'rbi' while preserving stored provenance text untouched.
    """
    aliases: list[str] = []
    combined_lower = f"{chunk_text} {publisher or ''}".lower()

    for phrase, extra_tokens in _REGULATOR_ALIASES:
        if phrase in combined_lower:
            aliases.extend(extra_tokens)

    if source_name and source_name.strip().lower() == "sec_edgar":
        aliases.extend(("sec", "edgar", "filings", "filing"))

    # Expand ISO dates present inside chunk text (e.g., '2026-11-09' -> 'november', 'nov')
    for _year, month_s, _day in _ISO_DATE_IN_TEXT_RE.findall(chunk_text):
        month_i = int(month_s)
        full_m, short_m = _MONTH_NAMES[month_i]
        aliases.append(full_m)
        if short_m != full_m:
            aliases.append(short_m)

    # Expand structured published_at month/year when available
    if isinstance(published_at, datetime):
        pub_utc = (
            published_at.replace(tzinfo=UTC)
            if published_at.tzinfo is None
            else published_at.astimezone(UTC)
        )
        full_m, short_m = _MONTH_NAMES[pub_utc.month]
        aliases.append(full_m)
        if short_m != full_m:
            aliases.append(short_m)
        aliases.append(str(pub_utc.year))

    return aliases


def tokenize_bm25(text: str) -> list[str]:
    """Tokenize text deterministically for Okapi BM25 indexing and querying."""
    return [
        tok
        for tok in _BM25_TOKEN_RE.findall(text.lower())
        if len(tok) >= 2 and len(tok) <= 128 and tok not in BM25_STOPWORDS
    ]


def remove_chunk_bm25_postings(session: Session, chunk_id: int) -> None:
    """Decrement document frequencies and remove existing BM25 postings for a chunk."""
    existing = session.scalars(
        select(Bm25Posting).where(Bm25Posting.chunk_id == chunk_id)
    ).all()
    if not existing:
        return

    terms = [row.term for row in existing]
    term_rows = {
        row.term: row
        for row in session.scalars(select(Bm25Term).where(Bm25Term.term.in_(terms))).all()
    }
    session.execute(delete(Bm25Posting).where(Bm25Posting.chunk_id == chunk_id))
    for term_key in terms:
        term_row = term_rows.get(term_key)
        if term_row is not None:
            term_row.doc_freq = max(0, term_row.doc_freq - 1)
            if term_row.doc_freq == 0:
                session.delete(term_row)


def index_chunk_bm25_postings(
    session: Session,
    *,
    chunk_id: int,
    chunk_text: str,
    publisher: str | None = None,
    source_name: str | None = None,
    published_at: datetime | None = None,
) -> int:
    """Replace BM25 inverted-index postings for a single chunk idempotently."""
    remove_chunk_bm25_postings(session, chunk_id)
    session.flush()

    base_tokens = tokenize_bm25(chunk_text)
    alias_tokens = extract_bm25_alias_tokens(
        chunk_text,
        publisher=publisher,
        source_name=source_name,
        published_at=published_at,
    )
    # Deduplicate alias tokens per chunk so each alias adds at most tf=1 (never overwhelms text).
    counts = Counter(base_tokens)
    for tok in dict.fromkeys(alias_tokens):
        if tok not in counts:
            counts[tok] = 1
    if not counts:
        return 0

    existing_terms = {
        row.term: row
        for row in session.scalars(
            select(Bm25Term).where(Bm25Term.term.in_(list(counts.keys())))
        ).all()
    }
    for term in counts:
        term_row = existing_terms.get(term)
        if term_row is None:
            term_row = Bm25Term(term=term, doc_freq=1)
            session.add(term_row)
            existing_terms[term] = term_row
        else:
            term_row.doc_freq += 1

    session.flush()
    for term, freq in counts.items():
        session.add(Bm25Posting(term=term, chunk_id=chunk_id, term_freq=freq))

    return sum(counts.values())
