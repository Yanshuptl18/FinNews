"""Module C: Financial event impact analysis reusing Phase 3 events & taxonomy."""

from app.research.event_analysis.service import (
    EventImpactAnalysis,
    QualitativeImpact,
    analyze_event_impact,
)

__all__ = [
    "EventImpactAnalysis",
    "QualitativeImpact",
    "analyze_event_impact",
]
