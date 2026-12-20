"""Deterministic financial query intent classifier (no LLM, unknown stays unknown)."""

from __future__ import annotations

import re
from dataclasses import dataclass

IntentLabel = str

INTENT_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "competitor_comparison",
        (r"\bcompare\b", r"\bcomparison\b", r"\bversus\b", r"\bvs\.?\b", r"\bpeer comparison\b"),
    ),
    (
        "earnings_analysis",
        (r"\bearnings\b", r"\beps\b", r"\bquarterly results\b", r"\b10-[kq]\b"),
    ),
    (
        "revenue_and_profitability",
        (r"\brevenue\b", r"\bsales\b", r"\bprofit\b", r"\bmargin\b", r"\bnet income\b"),
    ),
    (
        "mergers_and_acquisitions",
        (
            r"\bmerger\b",
            r"\bacquisition\b",
            r"\bacquire\b",
            r"\btakeover\b",
            r"\bbuyout\b",
            r"\bm&a\b",
        ),
    ),
    (
        "regulatory_developments",
        (
            r"\bregulatory\b",
            r"\bregulation\b",
            r"\bsec\b",
            r"\bantitrust\b",
            r"\binvestigation\b",
            r"\bprobe\b",
        ),
    ),
    (
        "legal_developments",
        (
            r"\blawsuit\b",
            r"\blitigation\b",
            r"\bcourt\b",
            r"\bverdict\b",
            r"\bsettlement\b",
            r"\blegal\b",
        ),
    ),
    (
        "interest_rate_developments",
        (
            r"\binterest rate\b",
            r"\bpolicy rate\b",
            r"\brate cut\b",
            r"\brate hike\b",
            r"\bfomc\b",
            r"\brepo rate\b",
        ),
    ),
    (
        "inflation_research",
        (r"\binflation\b", r"\bcpi\b", r"\bppi\b", r"\bpce\b", r"\bconsumer prices?\b"),
    ),
    (
        "macroeconomic_research",
        (
            r"\bgdp\b",
            r"\bmacroeconomic\b",
            r"\beconomy\b",
            r"\bunemployment\b",
            r"\brecession\b",
            r"\bcentral bank\b",
        ),
    ),
    (
        "event_timeline",
        (r"\btimeline\b", r"\bchronology\b", r"\bsequence of events\b", r"\bwhat happened\b"),
    ),
    (
        "risk_research",
        (
            r"\brisk\b",
            r"\brisks\b",
            r"\bheadwind\b",
            r"\bthreat\b",
            r"\bdownside\b",
            r"\bexposure\b",
        ),
    ),
    (
        "opportunity_research",
        (
            r"\bopportunity\b",
            r"\bopportunities\b",
            r"\bupside\b",
            r"\bcatalyst\b",
            r"\bgrowth driver\b",
        ),
    ),
    (
        "company_overview",
        (r"\boverview\b", r"\bprofile\b", r"\babout\b", r"\bsummary of\b"),
    ),
    (
        "company_specific_news",
        (r"\blatest news\b", r"\brecent developments?\b", r"\bupdates?\b", r"\bannouncements?\b"),
    ),
    (
        "general_financial_research",
        (
            r"\bmarket\b",
            r"\bmarkets\b",
            r"\bindustry\b",
            r"\bsector\b",
            r"\bfinancial\b",
            r"\bdividend\b",
            r"\bbuyback\b",
        ),
    ),
)

_EVENT_TO_INTENT: dict[str, str] = {
    "earnings_announcement": "earnings_analysis",
    "revenue_update": "revenue_and_profitability",
    "profit_loss_announcement": "revenue_and_profitability",
    "merger_acquisition": "mergers_and_acquisitions",
    "regulatory_investigation": "regulatory_developments",
    "legal_proceeding": "legal_developments",
    "interest_rate_announcement": "interest_rate_developments",
    "inflation_development": "inflation_research",
}


@dataclass(frozen=True)
class IntentClassification:
    """Deterministic primary and secondary query intents."""

    primary_intent: IntentLabel
    secondary_intents: tuple[IntentLabel, ...]
    matched_signals: tuple[str, ...]


def classify_intent(
    query: str,
    *,
    detected_event_types: tuple[str, ...] = (),
    company_count: int = 0,
) -> IntentClassification:
    """Classify financial query intent deterministically; never guess unknown queries."""
    lower = query.lower().strip()
    if not lower:
        return IntentClassification(
            primary_intent="unknown",
            secondary_intents=(),
            matched_signals=(),
        )

    matched: list[str] = []
    signals: list[str] = []

    for intent, patterns in INTENT_PATTERNS:
        for pat in patterns:
            hit = re.search(pat, lower)
            if hit:
                if intent not in matched:
                    matched.append(intent)
                signals.append(hit.group(0))
                break

    for event_type in detected_event_types:
        mapped = _EVENT_TO_INTENT.get(event_type)
        if mapped and mapped not in matched:
            matched.append(mapped)

    if (
        company_count >= 2
        and "competitor_comparison" not in matched
        and re.search(r"\b(?:compare|vs|versus|difference|differently)\b", lower)
    ):
        matched.insert(0, "competitor_comparison")

    if not matched:
        return IntentClassification(
            primary_intent="unknown",
            secondary_intents=(),
            matched_signals=(),
        )

    return IntentClassification(
        primary_intent=matched[0],
        secondary_intents=tuple(matched[1:5]),
        matched_signals=tuple(dict.fromkeys(signals)),
    )
