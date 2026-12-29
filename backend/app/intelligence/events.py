"""Rule-based contextual financial event detection covering 21 event categories."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class EventRule:
    """Contextual rule definition minimizing keyword-only false positives."""

    event_type: str
    patterns: tuple[str, ...]
    context_terms: tuple[str, ...] = ()
    exclude_patterns: tuple[str, ...] = ()
    base_importance: float = 0.6


EVENT_RULES: tuple[EventRule, ...] = (
    EventRule(
        event_type="earnings_announcement",
        patterns=(
            r"\bquarterly (?:earnings|results)\b",
            r"\bq[1-4]\s+(?:earnings|results|profit)\b",
            r"\bearnings (?:report|release|beat|miss|call|announcement)\b",
        ),
        base_importance=0.80,
    ),
    EventRule(
        event_type="annual_filing",
        patterns=(r"\bform\s+10-k(?:/a)?\b",),
        base_importance=0.78,
    ),
    EventRule(
        event_type="quarterly_filing",
        patterns=(r"\bform\s+10-q(?:/a)?\b",),
        base_importance=0.76,
    ),
    EventRule(
        event_type="current_report",
        patterns=(r"\bform\s+8-k(?:/a)?\b",),
        base_importance=0.72,
    ),
    EventRule(
        event_type="revenue_update",
        patterns=(
            r"\brevenue (?:rose|fell|grew|jumped|dropped|increased|declined)\b",
            r"\brevenue (?:guidance|forecast|outlook)\b",
            r"\b(?:quarterly|annual|full[- ]year) revenue\b",
            r"\bsales (?:rose|fell|beat|missed|forecast)\b",
        ),
        base_importance=0.72,
    ),
    EventRule(
        event_type="profit_loss_announcement",
        patterns=(
            r"\bnet (?:income|profit|loss)\b",
            r"\boperating (?:income|profit|loss)\b",
            r"\bprofit (?:warning|rose|fell|surged|dropped|slumped)\b",
            r"\bswung to a (?:profit|loss)\b",
        ),
        base_importance=0.76,
    ),
    EventRule(
        event_type="merger_acquisition",
        patterns=(
            r"\b(?:acquire|acquires|acquired|acquisition of)\b",
            r"\bmerger (?:with|agreement|talks|deal)\b",
            r"\bmerge with\b",
            r"\btakeover (?:bid|offer|deal)\b",
            r"\bbuyout\b",
        ),
        exclude_patterns=(r"\bno plans to acquire\b", r"\bdenies merger\b"),
        base_importance=0.90,
    ),
    EventRule(
        event_type="product_launch",
        patterns=(
            r"\b(?:launches|launched|unveils|unveiled|introduces|rolls out)\b",
            r"\bproduct launch\b",
        ),
        context_terms=(
            "product",
            "platform",
            "chip",
            "software",
            "model",
            "service",
            "device",
            "drug",
            "vehicle",
            "app",
            "feature",
            "cloud",
        ),
        base_importance=0.62,
    ),
    EventRule(
        event_type="product_failure",
        patterns=(
            r"\bproduct recall\b",
            r"\bsafety recall\b",
            r"\b(?:recalls|recalled)\s+[\d,]+",
            r"\b(?:major outage|service outage|critical defect)\b",
            r"\b(?:halted sales|halted shipments)\b",
        ),
        base_importance=0.78,
    ),
    EventRule(
        event_type="executive_appointment",
        patterns=(
            r"\b(?:names|named|appoints|appointed)\s+.{0,40}\b(?:ceo|cfo|coo|cto)\b",
            r"\b(?:names|named|appoints|appointed)\s+.{0,40}\b(?:president|chief executive)\b",
            r"\bnew (?:ceo|cfo|coo|chief executive|chief financial officer)\b",
        ),
        base_importance=0.74,
    ),
    EventRule(
        event_type="executive_departure",
        patterns=(
            r"\b(?:ceo|cfo|coo|cto|president|chief executive)\s+.{0,30}\b"
            r"(?:resigns|resigned|steps down|stepped down|departs|departed|ousted|retires)\b",
            r"\bexecutive departure\b",
        ),
        base_importance=0.78,
    ),
    EventRule(
        event_type="regulatory_investigation",
        patterns=(
            r"\b(?:sec|doj|ftc|fca|sebi|rbi|eu|antitrust)\s+"
            r"(?:probe|investigation|investigates|inquiry|charges)\b",
            r"\bregulatory (?:probe|investigation|inquiry|crackdown|scrutiny)\b",
            r"\bsubpoena\b",
        ),
        base_importance=0.86,
    ),
    EventRule(
        event_type="legal_proceeding",
        patterns=(
            r"\b(?:lawsuit|class[- ]action|indictment|litigation|sued|verdict)\b",
            r"\bsettlement agreement\b",
            r"\bcourt (?:rules|ruled|orders|ordered|dismisses)\b",
        ),
        context_terms=(
            "company",
            "corp",
            "inc",
            "bank",
            "regulator",
            "sec",
            "patent",
            "damages",
            "judge",
        ),
        base_importance=0.74,
    ),
    EventRule(
        event_type="government_policy_change",
        patterns=(
            r"\b(?:tariff|tariffs|export controls?|fiscal policy|tax reform)\b",
            r"\b(?:new regulation|subsidy|subsidies|policy bill|executive order)\b",
        ),
        context_terms=(
            "government",
            "federal",
            "ministry",
            "congress",
            "parliament",
            "treasury",
            "trade",
            "policy",
            "regulator",
        ),
        base_importance=0.80,
    ),
    EventRule(
        event_type="interest_rate_announcement",
        patterns=(
            r"\b(?:interest rate|policy rate|benchmark rate|fed funds rate|repo rate)\b",
            r"\b(?:rate cut|rate hike|holds rates|keeps rates)\b",
            r"\bfomc (?:statement|decision|meeting)\b",
            r"\bmonetary policy decision\b",
        ),
        context_terms=(
            "central bank",
            "federal reserve",
            "fed",
            "ecb",
            "boe",
            "rbi",
            "boj",
            "basis points",
            "bps",
            "fomc",
            "rates",
        ),
        base_importance=0.92,
    ),
    EventRule(
        event_type="inflation_development",
        patterns=(
            r"\b(?:consumer price index|cpi|ppi|pce|core inflation|headline inflation)\b",
            r"\binflation (?:rate|rose|fell|eased|cooled|accelerated|surged|ticked)\b",
        ),
        base_importance=0.82,
    ),
    EventRule(
        event_type="layoffs",
        patterns=(
            r"\b(?:layoffs|laid off|job cuts|workforce reduction|redundancies)\b",
            r"\b(?:cutting|cuts)\s+[\d,]+\s+jobs\b",
        ),
        exclude_patterns=(
            r"\bno plans for layoffs\b",
            r"\bruled out layoffs\b",
            r"\bavoids? layoffs\b",
        ),
        base_importance=0.80,
    ),
    EventRule(
        event_type="bankruptcy",
        patterns=(
            r"\b(?:chapter 11|chapter 7|bankruptcy filing|insolvency|administration)\b",
            r"\b(?:files|filed) for bankruptcy\b",
        ),
        exclude_patterns=(
            r"\bdenies bankruptcy\b",
            r"\bno bankruptcy\b",
            r"\bavoids? bankruptcy\b",
        ),
        context_terms=(
            "debt",
            "creditors",
            "court",
            "bankrupt",
            "protection",
            "filing",
            "restructuring",
            "company",
            "firm",
        ),
        base_importance=0.95,
    ),
    EventRule(
        event_type="debt_announcement",
        patterns=(
            r"\b(?:bond offering|debt offering|notes offering|senior notes)\b",
            r"\b(?:credit facility|refinancing|debt issuance|bond sale)\b",
        ),
        base_importance=0.72,
    ),
    EventRule(
        event_type="fundraising",
        patterns=(
            r"\b(?:series [a-f]|funding round|venture capital|capital raise)\b",
            r"\b(?:raises|raised)\s+\$[\d,.]+\b",
            r"\b(?:ipo filing|initial public offering)\b",
        ),
        base_importance=0.74,
    ),
    EventRule(
        event_type="stock_buyback",
        patterns=(
            r"\b(?:share buyback|stock buyback|share repurchase)\b",
            r"\b(?:stock repurchase|repurchase program)\b",
        ),
        base_importance=0.72,
    ),
    EventRule(
        event_type="dividend",
        patterns=(
            r"\b(?:quarterly dividend|special dividend|dividend hike)\b",
            r"\b(?:dividend increase|dividend cut|declares dividend|declared a dividend)\b",
        ),
        base_importance=0.68,
    ),
    EventRule(
        event_type="supply_chain_disruption",
        patterns=(
            r"\b(?:supply chain disruption|port strike|shipping delays?)\b",
            r"\b(?:component shortage|chip shortage|factory halt|plant shutdown)\b",
        ),
        base_importance=0.76,
    ),
    EventRule(
        event_type="geopolitical_development",
        patterns=(
            r"\b(?:sanctions|trade war|geopolitical tensions?|embargo)\b",
            r"\b(?:armed conflict|border closure|retaliatory tariff)\b",
        ),
        base_importance=0.82,
    ),
)

_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")


@dataclass(frozen=True)
class DetectedEvent:
    """Candidate financial event extracted from a single document."""

    event_type: str
    title: str
    description: str
    event_date: date | None
    confidence: float
    importance_score: float
    matched_evidence: tuple[str, ...]


def extract_event_date(
    *,
    published_at: datetime | None,
    text: str,
) -> date | None:
    """Prefer explicit publication date; fall back to an ISO date present in text."""
    if published_at is not None:
        return published_at.date()
    match = _ISO_DATE_RE.search(text)
    if match:
        try:
            return date.fromisoformat(match.group(1))
        except ValueError:
            return None
    return None


def detect_events(
    *,
    title: str,
    body: str,
    published_at: datetime | None = None,
    has_primary_company: bool = False,
    document_type: str = "news_article",
) -> list[DetectedEvent]:
    """Detect structured financial events using contextual regex rules."""
    combined = f"{title}\n{body}".strip()
    lower_title = title.lower()
    lower_combined = combined.lower()
    event_date = extract_event_date(published_at=published_at, text=combined)

    detected: list[DetectedEvent] = []
    for rule in EVENT_RULES:
        if any(re.search(pat, lower_combined) for pat in rule.exclude_patterns):
            continue

        matched_phrases: list[str] = []
        in_title = False
        for pat in rule.patterns:
            match = re.search(pat, lower_combined)
            if match:
                matched_phrases.append(match.group(0))
                if re.search(pat, lower_title):
                    in_title = True

        if not matched_phrases:
            continue

        # Require disambiguating context when a rule specifies context_terms.
        context_hits = 0
        if rule.context_terms:
            context_hits = sum(1 for term in rule.context_terms if term in lower_combined)
            if context_hits == 0:
                continue

        confidence = 0.55
        if in_title:
            confidence += 0.18
        confidence += min(0.15, (len(matched_phrases) - 1) * 0.08)
        confidence += min(0.10, context_hits * 0.04)
        if document_type in ("regulatory_filing", "central_bank_release"):
            confidence += 0.07
        confidence = round(min(0.96, confidence), 4)

        importance = rule.base_importance
        if has_primary_company:
            importance += 0.04
        if document_type in ("regulatory_filing", "central_bank_release"):
            importance += 0.05
        importance = round(min(1.0, importance), 4)

        clean_body = " ".join(body.split()).strip()
        clean_title = " ".join(title.split()).strip()
        # Avoid degenerate or bare form-code descriptions like "10-K" / "10-K 10-K".
        use_body = bool(
            clean_body
            and len(clean_body) >= 25
            and clean_body.lower() not in {"10-k", "10-q", "8-k", "10-k/a", "10-q/a", "8-k/a"}
        )
        description = clean_body[:300] if use_body else clean_title[:300]

        detected.append(
            DetectedEvent(
                event_type=rule.event_type,
                title=clean_title[:400],
                description=description,
                event_date=event_date,
                confidence=confidence,
                importance_score=importance,
                matched_evidence=tuple(matched_phrases[:5]),
            )
        )

    detected.sort(key=lambda evt: (-evt.importance_score, -evt.confidence, evt.event_type))
    return detected
