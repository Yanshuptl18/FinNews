"""Macroeconomic intelligence reusing Phase 2 EconomicSeries and EconomicObservation rows.

Never invents, fills, or interpolates missing observations. Preserves null values,
units, frequency, source provenance, and data freshness explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.data_source import DataSource
from app.models.economic import EconomicObservation, EconomicSeries
from app.research.common import RESEARCH_DISCLAIMER

TrendDirection = Literal["rising", "falling", "stable", "mixed", "insufficient_data"]


@dataclass(frozen=True)
class IndicatorAnalysis:
    """Verified analysis of one macroeconomic series without value fabrication."""

    series_id: int
    series_code: str
    series_title: str
    country_code: str
    source_name: str
    unit: str | None
    frequency: str | None
    observation_count: int
    missing_observation_count: int
    earliest_date: date | None
    latest_date: date | None
    latest_value: float | None
    previous_date: date | None
    previous_value: float | None
    period_change_abs: float | None
    period_change_pct: float | None
    change_validity_note: str
    trend: TrendDirection
    last_retrieved_at: datetime | None
    freshness_days: int | None
    observations: list[dict[str, object]]


@dataclass(frozen=True)
class MacroAnalysisResult:
    """Aggregated macroeconomic research output preserving source provenance."""

    research_question: str | None
    sector_context: str | None
    indicators: list[IndicatorAnalysis]
    not_found_series_ids: list[str]
    observed_developments: list[str]
    potential_business_implications: list[str]
    contradictory_signals: list[str]
    limitations: list[str] = field(default_factory=list)
    disclaimer: str = RESEARCH_DISCLAIMER


def _compute_trend(non_null_values: list[float]) -> TrendDirection:
    if len(non_null_values) < 2:
        return "insufficient_data"
    first, last = non_null_values[0], non_null_values[-1]
    denom = max(abs(first), 1e-9)
    rel = (last - first) / denom
    diffs = [non_null_values[i] - non_null_values[i - 1] for i in range(1, len(non_null_values))]
    pos = sum(1 for d in diffs if d > 0)
    neg = sum(1 for d in diffs if d < 0)
    if abs(rel) < 0.01:
        return "stable"
    if pos > 0 and neg > 0 and abs(pos - neg) <= 1 and len(diffs) >= 3:
        return "mixed"
    return "rising" if last > first else "falling"


def analyze_macro_indicators(
    session: Session,
    *,
    series_ids: list[str] | None = None,
    since: date | None = None,
    until: date | None = None,
    research_question: str | None = None,
    sector_context: str | None = None,
    max_series: int = 10,
    max_observations_per_series: int = 60,
    reference_now: datetime | None = None,
) -> MacroAnalysisResult:
    """Analyze stored World Bank / FRED economic series without interpolating nulls."""
    now = reference_now or datetime.now(UTC)
    requested = [s.strip() for s in (series_ids or []) if s and s.strip()]
    not_found: list[str] = []
    matched_series: list[EconomicSeries] = []
    seen_ids: set[int] = set()

    if requested:
        for token in requested[:max_series]:
            found_row: EconomicSeries | None = None
            if token.isdigit():
                found_row = session.get(EconomicSeries, int(token))
            if found_row is None:
                found_row = session.scalars(
                    select(EconomicSeries).where(EconomicSeries.series_code.ilike(token))
                ).first()
            if found_row is None:
                not_found.append(token)
            elif found_row.id not in seen_ids:
                matched_series.append(found_row)
                seen_ids.add(found_row.id)
    else:
        matched_series = list(
            session.scalars(
                select(EconomicSeries).order_by(EconomicSeries.series_code.asc()).limit(max_series)
            ).all()
        )

    sources_by_id: dict[int, str] = {}
    if matched_series:
        for src in session.scalars(
            select(DataSource).where(DataSource.id.in_({s.source_id for s in matched_series}))
        ).all():
            sources_by_id[src.id] = src.name

    analyses: list[IndicatorAnalysis] = []
    developments: list[str] = []
    implications: list[str] = []
    contradictions: list[str] = []
    limitations: list[str] = []

    inflation_trends: list[str] = []
    rate_trends: list[str] = []

    for series in matched_series:
        obs_filters = [EconomicObservation.series_id == series.id]
        if since is not None:
            obs_filters.append(EconomicObservation.observation_date >= since)
        if until is not None:
            obs_filters.append(EconomicObservation.observation_date <= until)

        obs_rows = list(
            session.scalars(
                select(EconomicObservation)
                .where(*obs_filters)
                .order_by(EconomicObservation.observation_date.asc())
                .limit(max_observations_per_series)
            ).all()
        )

        valid_obs = [o for o in obs_rows if o.value is not None]
        missing_count = len(obs_rows) - len(valid_obs)
        values = [float(o.value) for o in valid_obs if o.value is not None]

        # Check unit consistency across observations.
        obs_units = {
            str(o.unit or series.unit) for o in valid_obs if (o.unit or series.unit) is not None
        }
        unit_consistent = len(obs_units) <= 1

        latest_obs = valid_obs[-1] if valid_obs else None
        prev_obs = valid_obs[-2] if len(valid_obs) >= 2 else None

        abs_change: float | None = None
        pct_change: float | None = None
        change_note = "Insufficient non-null observations for period-over-period change."
        if latest_obs is not None and prev_obs is not None:
            if not unit_consistent:
                change_note = (
                    f"Unit mismatch detected across observations ({sorted(obs_units)}); "
                    "period change omitted."
                )
            elif latest_obs.value is not None and prev_obs.value is not None:
                lv, pv = float(latest_obs.value), float(prev_obs.value)
                abs_change = round(lv - pv, 6)
                if abs(pv) > 1e-12:
                    pct_change = round(((lv - pv) / abs(pv)) * 100.0, 4)
                    change_note = (
                        f"Computed from {prev_obs.observation_date.isoformat()} "
                        f"to {latest_obs.observation_date.isoformat()}."
                    )
                else:
                    change_note = (
                        "Absolute change computed; percentage change undefined "
                        "due to zero prior value."
                    )

        retrieved_times = [o.retrieved_at for o in obs_rows if o.retrieved_at is not None]
        last_retrieved = max(retrieved_times) if retrieved_times else None
        freshness_days: int | None = None
        if latest_obs is not None:
            freshness_days = max(0, (now.date() - latest_obs.observation_date).days)

        trend = _compute_trend(values) if unit_consistent else "insufficient_data"
        source_name = sources_by_id.get(series.source_id, f"source-{series.source_id}")

        analyses.append(
            IndicatorAnalysis(
                series_id=series.id,
                series_code=series.series_code,
                series_title=series.name,
                country_code=series.country_code,
                source_name=source_name,
                unit=series.unit,
                frequency=series.frequency,
                observation_count=len(obs_rows),
                missing_observation_count=missing_count,
                earliest_date=obs_rows[0].observation_date if obs_rows else None,
                latest_date=latest_obs.observation_date if latest_obs else None,
                latest_value=float(latest_obs.value)
                if (latest_obs and latest_obs.value is not None)
                else None,
                previous_date=prev_obs.observation_date if prev_obs else None,
                previous_value=float(prev_obs.value)
                if (prev_obs and prev_obs.value is not None)
                else None,
                period_change_abs=abs_change,
                period_change_pct=pct_change,
                change_validity_note=change_note,
                trend=trend,
                last_retrieved_at=last_retrieved,
                freshness_days=freshness_days,
                observations=[
                    {
                        "observation_date": o.observation_date.isoformat(),
                        "value": float(o.value) if o.value is not None else None,
                        "unit": o.unit or series.unit,
                        "retrieved_at": o.retrieved_at.isoformat() if o.retrieved_at else None,
                    }
                    for o in obs_rows
                ],
            )
        )

        if latest_obs is not None and latest_obs.value is not None:
            unit_txt = f" {series.unit}" if series.unit else ""
            developments.append(
                f"{series.name} ({series.series_code}, {series.country_code or 'GLOBAL'}, "
                f"{source_name}): latest observed {float(latest_obs.value):g}{unit_txt} on "
                f"{latest_obs.observation_date.isoformat()} (trend: {trend})."
            )
        else:
            limitations.append(
                f"Series {series.series_code} has no non-null observations in the selected range."
            )
        if missing_count > 0:
            limitations.append(
                f"Series {series.series_code} contains {missing_count} missing (null) "
                "observation(s); values were preserved as null and not interpolated."
            )

        lower_name = f"{series.series_code} {series.name}".lower()
        if any(k in lower_name for k in ("cpi", "inflation")):
            inflation_trends.append(trend)
        if any(k in lower_name for k in ("fedfunds", "interest", "policy rate")):
            rate_trends.append(trend)

    if "rising" in inflation_trends and "falling" in rate_trends:
        contradictions.append(
            "Observed inflation series trends rising while policy-rate series trends falling; "
            "monitor lag effects and central-bank communications."
        )
    if "falling" in inflation_trends and "rising" in rate_trends:
        contradictions.append(
            "Observed inflation series trends falling while policy-rate series trends rising."
        )

    if analyses:
        implications.append(
            "Macroeconomic indicator shifts may influence borrowing costs, demand, and input "
            "margins; these are general analytical channels, not proof of impact on any specific "
            "company."
        )
        if sector_context:
            implications.append(
                f"Exposure assessment for sector '{sector_context}' requires company-specific "
                "disclosures and cannot be inferred from macro series alone."
            )

    if not_found:
        limitations.append(f"Requested series not found in database: {', '.join(not_found)}.")
    if not analyses:
        limitations.append("No macroeconomic series matched the request.")
    limitations.append(
        "Observations reflect only ingested World Bank and FRED series; FRED requires a free "
        "API key to ingest new data."
    )

    return MacroAnalysisResult(
        research_question=research_question,
        sector_context=sector_context,
        indicators=analyses,
        not_found_series_ids=not_found,
        observed_developments=developments,
        potential_business_implications=implications,
        contradictory_signals=contradictions,
        limitations=list(dict.fromkeys(limitations)),
    )
