"""Deterministic company entity extraction and ambiguity-aware resolution."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.intelligence.companies import normalize_company_name
from app.models.company import Company, CompanyIdentifier

ResolutionStatus = Literal["resolved", "ambiguous", "unresolved"]

# Common short words that frequently collide with tickers or company short names.
AMBIGUOUS_COMMON_WORDS = frozenset(
    {
        "a",
        "all",
        "am",
        "an",
        "and",
        "any",
        "are",
        "at",
        "be",
        "best",
        "big",
        "by",
        "can",
        "cat",
        "do",
        "for",
        "free",
        "go",
        "good",
        "has",
        "he",
        "in",
        "is",
        "it",
        "low",
        "me",
        "my",
        "new",
        "no",
        "now",
        "of",
        "on",
        "one",
        "or",
        "out",
        "real",
        "run",
        "see",
        "so",
        "target",
        "the",
        "to",
        "up",
        "us",
        "we",
        "work",
    }
)

_CIK_RE = re.compile(r"\bCIK[:\s#]*0*(\d{4,10})\b", re.IGNORECASE)
_EXPLICIT_TICKER_RE = re.compile(
    r"(?:\$([A-Z]{1,5})\b|\b(?:NASDAQ|NYSE|AMEX|NSE|BSE|LSE):\s*([A-Z]{1,5})\b|\(([A-Z]{2,5})\))"
)
_CORP_SUFFIX_MENTION_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9&.\-]*(?:\s+[A-Z][A-Za-z0-9&.\-]*){0,3}\s+"
    r"(?:Inc\.?|Corp\.?|Corporation|Ltd\.?|Limited|LLC|PLC|Holdings))\b"
)


@dataclass(frozen=True)
class ExtractedEntity:
    """Resolved, ambiguous, or unresolved company mention extracted from a document."""

    entity_text: str
    company_id: int | None
    entity_type: str
    extraction_method: str
    confidence: float
    relevance_score: float
    is_primary_company: bool
    resolution_status: ResolutionStatus


class CompanyEntityIndex:
    """In-memory lookup index built from companies + company_identifiers tables."""

    def __init__(self, session: Session) -> None:
        self.companies_by_id: dict[int, Company] = {}
        self.by_cik: dict[str, list[int]] = defaultdict(list)
        self.by_ticker: dict[str, list[int]] = defaultdict(list)
        self.by_name: dict[str, list[int]] = defaultdict(list)
        self._load(session)

    def _load(self, session: Session) -> None:
        for company in session.scalars(select(Company)).all():
            self.companies_by_id[company.id] = company
            if company.cik:
                self._add_unique(self.by_cik, company.cik, company.id)
            if company.primary_ticker:
                self._add_unique(self.by_ticker, company.primary_ticker.upper(), company.id)
            norm = normalize_company_name(company.canonical_name)
            if norm:
                self._add_unique(self.by_name, norm, company.id)

        for ident in session.scalars(select(CompanyIdentifier)).all():
            if ident.identifier_type == "cik":
                self._add_unique(self.by_cik, ident.normalized_value, ident.company_id)
            elif ident.identifier_type == "ticker":
                self._add_unique(self.by_ticker, ident.normalized_value.upper(), ident.company_id)
            elif (
                ident.identifier_type in ("alias", "legal_name", "alternative_name")
                and ident.normalized_value
            ):
                self._add_unique(self.by_name, ident.normalized_value, ident.company_id)

    @staticmethod
    def _add_unique(bucket: dict[str, list[int]], key: str, company_id: int) -> None:
        if company_id not in bucket[key]:
            bucket[key].append(company_id)

    def resolve_cik(self, cik: str) -> tuple[int | None, ResolutionStatus]:
        padded = cik.strip().zfill(10)
        candidates = self.by_cik.get(padded, [])
        if len(candidates) == 1:
            return candidates[0], "resolved"
        if len(candidates) > 1:
            return None, "ambiguous"
        return None, "unresolved"

    def resolve_ticker(
        self,
        ticker: str,
        *,
        exchange_hint: str | None = None,
    ) -> tuple[int | None, ResolutionStatus]:
        key = ticker.strip().upper()
        candidates = self.by_ticker.get(key, [])
        if len(candidates) == 1:
            return candidates[0], "resolved"
        if len(candidates) > 1:
            if exchange_hint:
                hint = exchange_hint.upper()
                narrowed = [
                    cid
                    for cid in candidates
                    if (self.companies_by_id[cid].exchange or "").upper() == hint
                ]
                if len(narrowed) == 1:
                    return narrowed[0], "resolved"
            return None, "ambiguous"
        return None, "unresolved"

    def resolve_name(self, name: str) -> tuple[int | None, ResolutionStatus]:
        norm = normalize_company_name(name)
        if not norm:
            return None, "unresolved"
        candidates = self.by_name.get(norm, [])
        if len(candidates) == 1:
            return candidates[0], "resolved"
        if len(candidates) > 1:
            return None, "ambiguous"
        return None, "unresolved"


def _compute_relevance(
    *,
    entity_text: str,
    title: str,
    body: str,
    base_confidence: float,
) -> float:
    pattern = re.compile(rf"\b{re.escape(entity_text)}\b", re.IGNORECASE)
    in_title = bool(pattern.search(title))
    occurrences = len(pattern.findall(f"{title} {body}"))
    score = (0.5 if in_title else 0.2) + min(0.3, occurrences * 0.1) + (base_confidence * 0.2)
    return round(min(1.0, max(0.05, score)), 4)


def extract_and_resolve_entities(
    *,
    title: str,
    body: str,
    index: CompanyEntityIndex,
    metadata: dict[str, object] | None = None,
) -> list[ExtractedEntity]:
    """Extract and resolve company entities with strict ambiguity protection."""
    combined = f"{title}\n{body}".strip()
    found: dict[tuple[str, str], ExtractedEntity] = {}

    def record(
        text: str,
        company_id: int | None,
        entity_type: str,
        method: str,
        confidence: float,
        status: ResolutionStatus,
    ) -> None:
        clean = text.strip()[:255]
        if not clean:
            return
        key = (clean.lower(), entity_type)
        existing = found.get(key)
        if existing is not None and existing.confidence >= confidence:
            return
        rel = _compute_relevance(
            entity_text=clean, title=title, body=body, base_confidence=confidence
        )
        found[key] = ExtractedEntity(
            entity_text=clean,
            company_id=company_id,
            entity_type=entity_type,
            extraction_method=method,
            confidence=round(confidence, 4),
            relevance_score=rel,
            is_primary_company=False,
            resolution_status=status,
        )

    # 1. Explicit CIK from metadata (e.g. SEC EDGAR filings) or document text.
    if metadata and isinstance(metadata.get("cik"), str):
        meta_cik = str(metadata["cik"])
        cid, status = index.resolve_cik(meta_cik)
        if status == "resolved" and cid is not None:
            record(meta_cik, cid, "company", "sec_metadata_cik", 0.99, "resolved")

    for match in _CIK_RE.finditer(combined):
        cik_digits = match.group(1)
        cid, status = index.resolve_cik(cik_digits)
        if status != "unresolved":
            record(f"CIK {cik_digits.zfill(10)}", cid, "company", "cik_pattern", 0.98, status)

    # 2. Explicit ticker mentions ($AAPL, NASDAQ:MSFT, (GOOGL)).
    for match in _EXPLICIT_TICKER_RE.finditer(combined):
        ticker = (match.group(1) or match.group(2) or match.group(3) or "").upper()
        if not ticker:
            continue
        exchange_hint = None
        full_match = match.group(0)
        if ":" in full_match:
            exchange_hint = full_match.split(":", 1)[0].strip().upper()
        cid, status = index.resolve_ticker(ticker, exchange_hint=exchange_hint)
        if status == "resolved":
            conf = 0.95 if (full_match.startswith("$") or exchange_hint) else 0.82
            record(ticker, cid, "company", "explicit_ticker", conf, "resolved")
        elif status == "ambiguous":
            record(ticker, None, "company", "explicit_ticker", 0.40, "ambiguous")

    # 3. Corporate-suffix phrases (e.g., "Apple Inc.", "Microsoft Corporation").
    for match in _CORP_SUFFIX_MENTION_RE.finditer(combined):
        phrase = match.group(1).strip()
        cid, status = index.resolve_name(phrase)
        if status == "resolved":
            record(phrase, cid, "company", "legal_name_pattern", 0.94, "resolved")
        elif status == "ambiguous":
            record(phrase, None, "company", "legal_name_pattern", 0.45, "ambiguous")
        else:
            record(phrase, None, "company", "legal_name_pattern", 0.35, "unresolved")

    # 4. Known canonical names / aliases with strict word-boundary and ambiguity guard.
    lower_combined = combined.lower()
    for norm_name, company_ids in index.by_name.items():
        if len(norm_name) < 3:
            continue
        if norm_name in AMBIGUOUS_COMMON_WORDS:
            continue
        if norm_name not in lower_combined:
            continue
        pattern = re.compile(rf"\b{re.escape(norm_name)}\b", re.IGNORECASE)
        name_match = pattern.search(combined)
        if name_match is None:
            continue
        matched_text = name_match.group(0)
        # Skip single-word all-lowercase matches for short names to avoid common-word collisions.
        if " " not in norm_name and matched_text.islower():
            continue
        if len(company_ids) == 1:
            cid = company_ids[0]
            already_resolved = any(
                ent.company_id == cid and ent.resolution_status == "resolved"
                for ent in found.values()
            )
            if not already_resolved:
                record(matched_text, cid, "company", "alias_dictionary", 0.85, "resolved")
        else:
            record(matched_text, None, "company", "alias_dictionary", 0.40, "ambiguous")

    # Assign primary company to the highest-scoring resolved entity.
    entities = list(found.values())
    resolved_entities = [e for e in entities if e.resolution_status == "resolved" and e.company_id]
    if resolved_entities:
        primary = max(resolved_entities, key=lambda e: (e.relevance_score, e.confidence))
        entities = [
            ExtractedEntity(
                entity_text=e.entity_text,
                company_id=e.company_id,
                entity_type=e.entity_type,
                extraction_method=e.extraction_method,
                confidence=e.confidence,
                relevance_score=e.relevance_score,
                is_primary_company=(e is primary),
                resolution_status=e.resolution_status,
            )
            for e in entities
        ]

    entities.sort(key=lambda e: (not e.is_primary_company, -e.relevance_score, e.entity_text))
    return entities
