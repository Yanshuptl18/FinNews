"""Inverted-index maintenance helpers for genuine SQL-backed Okapi BM25."""

from __future__ import annotations

import re
from collections import Counter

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
        "will",
        "with",
    }
)

_BM25_TOKEN_RE = re.compile(r"[a-z0-9]+")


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


def index_chunk_bm25_postings(session: Session, *, chunk_id: int, chunk_text: str) -> int:
    """Replace BM25 inverted-index postings for a single chunk idempotently."""
    remove_chunk_bm25_postings(session, chunk_id)
    session.flush()

    counts = Counter(tokenize_bm25(chunk_text))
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
