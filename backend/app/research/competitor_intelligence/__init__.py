"""Module B: Competitor intelligence and compatibility-checked company comparison."""

from app.research.competitor_intelligence.service import (
    ALL_COMPARISON_DIMENSIONS,
    CompanyComparisonResult,
    MetricComparisonRow,
    compare_companies,
    discover_sector_candidates,
)

__all__ = [
    "ALL_COMPARISON_DIMENSIONS",
    "CompanyComparisonResult",
    "MetricComparisonRow",
    "compare_companies",
    "discover_sector_candidates",
]
