"""Shared research primitives: periods, company resolution, metrics, citations, and sentiment."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.intelligence.companies import normalize_company_name
from app.intelligence.entities import CompanyEntityIndex
from app.intelligence.sentiment import SENTIMENT_DISCLAIMER
from app.models.company import Company, CompanyIdentifier
from app.models.document import Document
from app.models.intelligence import SentimentResult
from app.models.knowledge import DocumentChunk
from app.rag.citations.validator import CitationInput, ValidatedCitation, validate_citations

ResearchPeriod = Literal[
    "last_24_hours",
    "last_7_days",
    "last_30_days",
    "last_90_days",
    "custom",
]

ValueBasis = Literal["actual", "estimated", "guidance", "unspecified"]

MARKET_PRICE_UNAVAILABLE_DISCLAIMER = (
    "Market-price impact was not evaluated because verified market-price data was unavailable."
)

RESEARCH_DISCLAIMER = (
    "FinNews provides evidence-grounded financial research, not personalized investment advice, "
    "buy/sell/hold recommendations, or guaranteed market forecasts. "
    "No paid billing fallback or local LLM inference is enabled."
)

_PERIOD_DELTAS: dict[str, timedelta] = {
    "last_24_hours": timedelta(hours=24),
    "last_7_days": timedelta(days=7),
    "last_30_days": timedelta(days=30),
    "last_90_days": timedelta(days=90),
}

_CURRENCY_MAP: dict[str, str] = {
    "$": "USD",
    "us$": "USD",
    "usd": "USD",
    "€": "EUR",
    "eur": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "₹": "INR",
    "inr": "INR",
    "¥": "JPY",
    "jpy": "JPY",
}

_UNIT_MAP: dict[str, str] = {
    "trillion": "trillion",
    "t": "trillion",
    "billion": "billion",
    "bn": "billion",
    "b": "billion",
    "million": "million",
    "m": "million",
    "thousand": "thousand",
    "%": "%",
    "percent": "%",
    "bps": "bps",
    "basis points": "bps",
}

_UNIT_MULTIPLIER: dict[str, float] = {
    "thousand": 1e3,
    "million": 1e6,
    "billion": 1e9,
    "trillion": 1e12,
    "%": 1.0,
    "bps": 1.0,
}

_FINANCIAL_METRIC_PATTERNS: tuple[tuple[str, str], ...] = (
    ("revenue", r"\b(?:total\s+)?revenue\b|\bnet sales\b"),
    ("net_income", r"\bnet\s+(?:income|profit|loss)\b"),
    ("operating_income", r"\boperating\s+(?:income|profit|loss)\b"),
    ("eps", r"\b(?:diluted\s+)?eps\b|\bearnings per share\b"),
    ("cash_flow", r"\b(?:free\s+)?cash flow\b|\boperating cash flow\b"),
    ("debt", r"\b(?:total\s+|long[- ]term\s+)?debt\b"),
    ("guidance", r"\b(?:revenue|earnings|eps|full[- ]year|quarterly)\s+guidance\b"),
    ("gross_margin", r"\bgross margin\b"),
    ("operating_margin", r"\boperating margin\b"),
)

_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9])(?P<curr>US\$|\$|€|£|₹|¥|USD|EUR|GBP|INR|JPY)?\s*"
    r"(?P<num>-?\d+(?:,\d{3})*(?:\.\d+)?)\s*"
    r"(?P<unit>trillion|billion|million|thousand|percent|basis points|bps|bn|%|m|b|t)?\b",
    re.IGNORECASE,
)

_PERIOD_LABEL_RE = re.compile(
    r"\b(Q[1-4]\s*20\d{2}|FY\s*20\d{2}|H[12]\s*20\d{2}|20\d{2})\b",
    re.IGNORECASE,
)

_GUIDANCE_TERMS = ("guidance", "outlook", "expects", "expected", "forecast", "projects", "target")
_ESTIMATE_TERMS = ("estimate", "estimated", "consensus", "analyst", "approx", "approximately")


@dataclass(frozen=True)
class TimeWindow:
    """Resolved UTC time range for research queries."""

    period_label: str
    since: datetime | None
    until: datetime | None


def resolve_time_window(
    period: ResearchPeriod | None = "last_30_days",
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    reference_now: datetime | None = None,
) -> TimeWindow:
    """Resolve a named or custom research window into UTC datetimes."""
    now = reference_now or datetime.now(UTC)
    if since is not None or until is not None:
        s_utc = (
            since.astimezone(UTC)
            if since and since.tzinfo
            else (since.replace(tzinfo=UTC) if since else None)
        )
        u_utc = (
            until.astimezone(UTC)
            if until and until.tzinfo
            else (until.replace(tzinfo=UTC) if until else now)
        )
        if s_utc and u_utc and s_utc > u_utc:
            raise ValueError("Start date ('since') must not be after end date ('until').")
        return TimeWindow(period_label="custom", since=s_utc, until=u_utc)

    chosen = period or "last_30_days"
    delta = _PERIOD_DELTAS.get(chosen)
    if delta is None:
        return TimeWindow(period_label="custom", since=None, until=now)
    return TimeWindow(period_label=chosen, since=now - delta, until=now)


@dataclass(frozen=True)
class CompanyCandidate:
    """Candidate company returned when resolution is ambiguous or partial."""

    company_id: int
    canonical_name: str
    primary_ticker: str | None
    exchange: str | None
    cik: str | None
    country_code: str | None
    sector: str | None
    match_reason: str


@dataclass(frozen=True)
class CompanyResolutionOutcome:
    """Strict company resolution outcome; never silently merges ambiguous matches."""

    status: Literal["resolved", "ambiguous", "not_found"]
    company: Company | None = None
    candidates: tuple[CompanyCandidate, ...] = ()
    message: str = ""


def _to_candidate(company: Company, reason: str) -> CompanyCandidate:
    return CompanyCandidate(
        company_id=company.id,
        canonical_name=company.canonical_name,
        primary_ticker=company.primary_ticker,
        exchange=company.exchange,
        cik=company.cik,
        country_code=company.country_code,
        sector=company.sector,
        match_reason=reason,
    )


def resolve_company_query(
    session: Session,
    *,
    company_id: int | None = None,
    query: str | None = None,
    exchange: str | None = None,
    cik: str | None = None,
) -> CompanyResolutionOutcome:
    """Resolve a company by ID, CIK, ticker, or name using Phase 3 CompanyEntityIndex."""
    if company_id is not None:
        comp = session.get(Company, company_id)
        if comp is None:
            return CompanyResolutionOutcome(
                status="not_found",
                message=f"Company id={company_id} not found.",
            )
        return CompanyResolutionOutcome(status="resolved", company=comp, message="Matched by id.")

    index = CompanyEntityIndex(session)

    # 1. Explicit CIK
    if cik and cik.strip():
        padded = cik.strip().zfill(10)
        ids = index.by_cik.get(padded, [])
        if len(ids) == 1:
            return CompanyResolutionOutcome(
                status="resolved",
                company=index.companies_by_id[ids[0]],
                message="Matched by CIK.",
            )
        if len(ids) > 1:
            return CompanyResolutionOutcome(
                status="ambiguous",
                candidates=tuple(
                    _to_candidate(index.companies_by_id[i], "cik_collision") for i in ids
                ),
                message=f"Multiple companies matched CIK {padded}.",
            )
        return CompanyResolutionOutcome(
            status="not_found",
            message=f"No company matched CIK {padded}.",
        )

    raw = (query or "").strip()
    if not raw:
        return CompanyResolutionOutcome(
            status="not_found",
            message="No company identifier or query was provided.",
        )

    # 2. Numeric string treated as company_id only if exact CIK is absent
    if raw.isdigit():
        if len(raw) >= 4:
            padded = raw.zfill(10)
            cik_ids = index.by_cik.get(padded, [])
            if len(cik_ids) == 1:
                return CompanyResolutionOutcome(
                    status="resolved",
                    company=index.companies_by_id[cik_ids[0]],
                    message="Matched by CIK.",
                )
        direct = session.get(Company, int(raw))
        if direct is not None:
            return CompanyResolutionOutcome(
                status="resolved", company=direct, message="Matched by id."
            )

    # 3. Ticker match (honoring optional exchange hint)
    ticker_key = raw.upper().lstrip("$")
    ticker_ids = list(index.by_ticker.get(ticker_key, []))
    if ticker_ids:
        if exchange:
            ex_hint = exchange.strip().upper()
            narrowed = [
                i
                for i in ticker_ids
                if (index.companies_by_id[i].exchange or "").upper() == ex_hint
            ]
            if len(narrowed) == 1:
                return CompanyResolutionOutcome(
                    status="resolved",
                    company=index.companies_by_id[narrowed[0]],
                    message="Matched by ticker and exchange.",
                )
            if len(narrowed) > 1:
                ticker_ids = narrowed
        if len(ticker_ids) == 1:
            return CompanyResolutionOutcome(
                status="resolved",
                company=index.companies_by_id[ticker_ids[0]],
                message="Matched by ticker.",
            )
        return CompanyResolutionOutcome(
            status="ambiguous",
            candidates=tuple(
                _to_candidate(index.companies_by_id[i], "ticker_collision") for i in ticker_ids
            ),
            message=(
                f"Ticker '{ticker_key}' matches multiple companies; "
                "refine with exchange or id."
            ),
        )

    # 4. Exact normalized canonical/alias/legal name
    norm = normalize_company_name(raw)
    name_ids = list(index.by_name.get(norm, []))
    if len(name_ids) == 1:
        return CompanyResolutionOutcome(
            status="resolved",
            company=index.companies_by_id[name_ids[0]],
            message="Matched by canonical name or alias.",
        )
    if len(name_ids) > 1:
        return CompanyResolutionOutcome(
            status="ambiguous",
            candidates=tuple(
                _to_candidate(index.companies_by_id[i], "name_collision") for i in name_ids
            ),
            message=f"Company name '{raw}' is ambiguous; please select a candidate company_id.",
        )

    # 5. Substring fallback across canonical names and identifiers (never auto-resolves if >1)
    partial_ids: list[int] = []
    seen: set[int] = set()
    lower_raw = raw.lower()
    for cid, comp in sorted(index.companies_by_id.items()):
        if (
            (norm and norm in normalize_company_name(comp.canonical_name))
            or lower_raw in (comp.legal_name or "").lower()
        ):
            partial_ids.append(cid)
            seen.add(cid)

    if len(partial_ids) < 10:
        idents = session.scalars(
            select(CompanyIdentifier).where(CompanyIdentifier.identifier_value.ilike(f"%{raw}%"))
        ).all()
        for ident in idents:
            if ident.company_id not in seen:
                partial_ids.append(ident.company_id)
                seen.add(ident.company_id)

    if len(partial_ids) == 1:
        return CompanyResolutionOutcome(
            status="resolved",
            company=index.companies_by_id[partial_ids[0]],
            message="Matched uniquely by partial name or identifier.",
        )
    if len(partial_ids) > 1:
        return CompanyResolutionOutcome(
            status="ambiguous",
            candidates=tuple(
                _to_candidate(index.companies_by_id[i], "partial_name_match")
                for i in partial_ids[:10]
            ),
            message=f"Query '{raw}' matched multiple companies; please select a candidate.",
        )

    return CompanyResolutionOutcome(
        status="not_found",
        message=f"No company matched '{raw}'.",
    )


@dataclass(frozen=True)
class ExtractedFinancialMetric:
    """Evidence-grounded financial figure preserving currency, unit, period, and basis."""

    metric_name: str
    value: float
    display_value: str
    currency: str | None
    unit: str | None
    normalized_value: float
    reporting_period: str | None
    value_basis: ValueBasis
    evidence_id: str
    document_id: int
    publisher: str
    source_url: str
    published_at: datetime | None
    excerpt: str


def extract_financial_metrics_from_documents(
    docs: list[Document],
    doc_evidence_ids: dict[int, str],
) -> list[ExtractedFinancialMetric]:
    """Extract structured financial figures strictly from permitted document text."""
    results: list[ExtractedFinancialMetric] = []
    seen: set[tuple[int, str, str | None, str]] = set()

    for doc in docs:
        text_parts = [doc.title]
        if doc.snippet:
            text_parts.append(doc.snippet)
        if doc.content_completeness == "permitted_full_text" and doc.permitted_content:
            text_parts.append(doc.permitted_content)
        elif doc.description:
            text_parts.append(doc.description)
        text = " ".join(p.strip() for p in text_parts if p and p.strip())
        if not text:
            continue

        ev_id = doc_evidence_ids.get(doc.id, f"doc-{doc.id}")
        doc_period_match = _PERIOD_LABEL_RE.search(text)
        doc_period = (
            doc_period_match.group(1).upper().replace(" ", "") if doc_period_match else None
        )

        for metric_name, pat in _FINANCIAL_METRIC_PATTERNS:
            for hit in re.finditer(pat, text, re.IGNORECASE):
                after = text[hit.end() : min(len(text), hit.end() + 70)]
                before = text[max(0, hit.start() - 35) : hit.start()]
                num_match = _NUM_RE.search(after) or _NUM_RE.search(before)
                if not num_match:
                    continue
                raw_num = num_match.group("num").replace(",", "")
                try:
                    value = float(raw_num)
                except ValueError:
                    continue

                raw_curr = (num_match.group("curr") or "").strip().lower()
                raw_unit = (num_match.group("unit") or "").strip().lower()
                if not raw_curr and not raw_unit and 1990 <= value <= 2100:
                    continue
                # Avoid pulling stray single-digit quarter numbers like "Q3" as raw values.
                if not raw_curr and not raw_unit and metric_name != "eps":
                    continue

                currency = _CURRENCY_MAP.get(raw_curr) if raw_curr else None
                unit = _UNIT_MAP.get(raw_unit) if raw_unit else None
                multiplier = _UNIT_MULTIPLIER.get(unit or "", 1.0)
                window_start = max(0, hit.start() - 30)
                window_end = min(len(text), hit.end() + 75)
                excerpt = text[window_start:window_end].strip()

                local_period_match = _PERIOD_LABEL_RE.search(excerpt)
                period = (
                    local_period_match.group(1).upper().replace(" ", "")
                    if local_period_match
                    else doc_period
                )

                lower_excerpt = excerpt.lower()
                basis: ValueBasis = "actual"
                if metric_name == "guidance" or any(t in lower_excerpt for t in _GUIDANCE_TERMS):
                    basis = "guidance"
                elif any(t in lower_excerpt for t in _ESTIMATE_TERMS):
                    basis = "estimated"

                display = num_match.group(0).strip()
                key = (doc.id, metric_name, period, display)
                if key in seen:
                    continue
                seen.add(key)

                results.append(
                    ExtractedFinancialMetric(
                        metric_name=metric_name,
                        value=value,
                        display_value=display,
                        currency=currency,
                        unit=unit,
                        normalized_value=value * multiplier,
                        reporting_period=period,
                        value_basis=basis,
                        evidence_id=ev_id,
                        document_id=doc.id,
                        publisher=doc.publisher,
                        source_url=doc.original_url,
                        published_at=doc.published_at,
                        excerpt=excerpt[:260],
                    )
                )
                break

    return results


@dataclass(frozen=True)
class EvidenceReference:
    """Trusted server-side source reference backed by stored Document (and optional Chunk)."""

    evidence_id: str
    document_id: int
    chunk_id: int | None
    title: str
    publisher: str
    source_url: str
    published_at: datetime | None
    retrieved_at: datetime
    content_completeness: str
    citation_validated: bool


def build_doc_evidence_references(
    session: Session,
    docs: list[Document],
) -> tuple[list[EvidenceReference], dict[int, str], int]:
    """Build deterministic evidence IDs and validate chunk citations when chunks exist."""
    if not docs:
        return [], {}, 0

    doc_ids = [d.id for d in docs]
    first_chunk_by_doc: dict[int, DocumentChunk] = {}
    for chunk in session.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id.in_(doc_ids))
        .order_by(DocumentChunk.document_id.asc(), DocumentChunk.chunk_index.asc())
    ).all():
        if chunk.document_id not in first_chunk_by_doc:
            first_chunk_by_doc[chunk.document_id] = chunk

    citation_inputs: list[CitationInput] = []
    ev_by_doc: dict[int, str] = {}
    for idx, doc in enumerate(docs, start=1):
        ev_id = f"ev-{idx}"
        ev_by_doc[doc.id] = ev_id
        doc_chunk = first_chunk_by_doc.get(doc.id)
        if doc_chunk is not None:
            citation_inputs.append(
                CitationInput(
                    citation_id=f"cit-{idx}",
                    document_id=doc.id,
                    chunk_id=doc_chunk.id,
                    source_url=doc.original_url,
                    content_type=doc_chunk.content_type,
                )
            )

    validated_by_doc: dict[int, ValidatedCitation] = {}
    if citation_inputs:
        report = validate_citations(session, citation_inputs)
        for item in report.results:
            if item.is_valid and item.citation is not None:
                validated_by_doc[item.document_id] = item.citation

    refs: list[EvidenceReference] = []
    validated_count = 0
    for doc in docs:
        ev_id = ev_by_doc[doc.id]
        vc = validated_by_doc.get(doc.id)
        has_valid_url = bool(
            doc.original_url and doc.original_url.startswith(("http://", "https://"))
        )
        is_validated = vc is not None or (has_valid_url and bool(doc.publisher.strip()))
        if vc is not None:
            validated_count += 1
        refs.append(
            EvidenceReference(
                evidence_id=ev_id,
                document_id=doc.id,
                chunk_id=vc.chunk_id if vc else None,
                title=vc.title if vc else doc.title,
                publisher=vc.publisher if vc else doc.publisher,
                source_url=vc.source_url if vc else doc.original_url,
                published_at=vc.published_at if vc else doc.published_at,
                retrieved_at=vc.retrieved_at if vc else doc.ingested_at,
                content_completeness=vc.source_completeness if vc else doc.content_completeness,
                citation_validated=is_validated,
            )
        )

    return refs, ev_by_doc, validated_count


@dataclass(frozen=True)
class SentimentSnapshot:
    """Observed sentiment distribution and trend computed from Phase 3 records."""

    total: int
    positive: int
    negative: int
    neutral: int
    positive_ratio: float
    negative_ratio: float
    neutral_ratio: float
    recent_trend: Literal["improving", "deteriorating", "stable", "mixed", "insufficient_data"]
    earliest_at: datetime | None
    latest_at: datetime | None
    analysis_method: str
    model_version: str
    disclaimer: str = SENTIMENT_DISCLAIMER
    timeline: list[dict[str, object]] = field(default_factory=list)


def summarize_sentiment_rows(rows: list[SentimentResult]) -> SentimentSnapshot:
    """Summarize Phase 3 sentiment rows without implying stock-price outcomes."""
    if not rows:
        return SentimentSnapshot(
            total=0,
            positive=0,
            negative=0,
            neutral=0,
            positive_ratio=0.0,
            negative_ratio=0.0,
            neutral_ratio=0.0,
            recent_trend="insufficient_data",
            earliest_at=None,
            latest_at=None,
            analysis_method="none",
            model_version="none",
            timeline=[],
        )

    ordered = sorted(rows, key=lambda r: r.analyzed_at)
    total = len(ordered)
    pos = sum(1 for r in ordered if r.sentiment_label == "positive")
    neg = sum(1 for r in ordered if r.sentiment_label == "negative")
    neu = sum(1 for r in ordered if r.sentiment_label == "neutral")

    trend: Literal["improving", "deteriorating", "stable", "mixed", "insufficient_data"]
    if total < 2:
        trend = "insufficient_data"
    else:
        mid = total // 2
        early = ordered[:mid]
        late = ordered[mid:]

        def net_score(items: list[SentimentResult]) -> float:
            return sum(r.positive_score - r.negative_score for r in items) / max(1, len(items))

        diff = net_score(late) - net_score(early)
        if diff >= 0.15:
            trend = "improving"
        elif diff <= -0.15:
            trend = "deteriorating"
        elif abs(diff) < 0.08:
            trend = "stable"
        else:
            trend = "mixed"

    buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {"positive": 0, "negative": 0, "neutral": 0}
    )
    for row in ordered:
        day_key = row.analyzed_at.date().isoformat()
        buckets[day_key][row.sentiment_label] += 1

    timeline: list[dict[str, object]] = [
        {"date": day, **counts} for day, counts in sorted(buckets.items())
    ]

    latest = ordered[-1]
    return SentimentSnapshot(
        total=total,
        positive=pos,
        negative=neg,
        neutral=neu,
        positive_ratio=round(pos / total, 4),
        negative_ratio=round(neg / total, 4),
        neutral_ratio=round(neu / total, 4),
        recent_trend=trend,
        earliest_at=ordered[0].analyzed_at,
        latest_at=latest.analyzed_at,
        analysis_method=latest.analysis_method,
        model_version=latest.model_version,
        timeline=timeline,
    )


def stable_finding_id(prefix: str, *parts: object) -> str:
    """Create a deterministic, collision-resistant finding identifier."""
    material = "|".join(str(p) for p in parts)
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


def permitted_document_text(doc: Document) -> str:
    """Return ONLY text permitted by Phase 2 content-completeness rules."""
    parts = [doc.title]
    if doc.content_completeness == "permitted_full_text" and doc.permitted_content:
        parts.append(doc.permitted_content)
    elif doc.content_completeness == "snippet_only" and doc.snippet:
        parts.append(doc.snippet)
    elif doc.description:
        parts.append(doc.description)
    return " ".join(p.strip() for p in parts if p and p.strip())
