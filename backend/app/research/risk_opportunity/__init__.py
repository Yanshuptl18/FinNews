"""Module D: Evidence-grounded risk and opportunity intelligence."""

from app.research.risk_opportunity.service import (
    ConfidenceCategory,
    FindingRecord,
    RiskOpportunityResult,
    extract_company_findings,
)

__all__ = [
    "ConfidenceCategory",
    "FindingRecord",
    "RiskOpportunityResult",
    "extract_company_findings",
]
