"""Module A: Company Intelligence Profile engine."""

from app.research.company_intelligence.service import (
    CompanyDevelopmentItem,
    CompanyEventSummary,
    CompanyIntelligenceProfile,
    build_company_intelligence_profile,
)

__all__ = [
    "CompanyDevelopmentItem",
    "CompanyEventSummary",
    "CompanyIntelligenceProfile",
    "build_company_intelligence_profile",
]
