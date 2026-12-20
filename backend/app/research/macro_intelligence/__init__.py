"""Module E: Macroeconomic intelligence built on World Bank and FRED observations."""

from app.research.macro_intelligence.service import (
    IndicatorAnalysis,
    MacroAnalysisResult,
    analyze_macro_indicators,
)

__all__ = [
    "IndicatorAnalysis",
    "MacroAnalysisResult",
    "analyze_macro_indicators",
]
