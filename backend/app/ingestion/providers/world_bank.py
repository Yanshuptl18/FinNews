"""World Bank Open Data v2 API connector for global macroeconomic indicators."""

from __future__ import annotations

import logging
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.ingestion.base import BaseProvider
from app.ingestion.errors import ProviderResponseError
from app.ingestion.http import ResilientHttpClient
from app.ingestion.schemas import (
    FetchRequest,
    FetchResult,
    NormalizedEconomicObservation,
    NormalizedEconomicSeries,
    SourceDefinition,
)

logger = logging.getLogger(__name__)

WORLD_BANK_INDICATOR_URL = "https://api.worldbank.org/v2/country/{country}/indicator/{indicator}"

_QUARTER_RE = re.compile(r"^(\d{4})Q([1-4])$")
_MONTH_RE = re.compile(r"^(\d{4})M(\d{2})$")
_YEAR_RE = re.compile(r"^(\d{4})$")


def parse_world_bank_date(raw_date: str) -> date | None:
    """Convert World Bank annual/quarterly/monthly strings to canonical date."""
    value = raw_date.strip()
    if match := _YEAR_RE.match(value):
        return date(int(match.group(1)), 1, 1)
    if match := _QUARTER_RE.match(value):
        quarter_month = (int(match.group(2)) - 1) * 3 + 1
        return date(int(match.group(1)), quarter_month, 1)
    if match := _MONTH_RE.match(value):
        month = int(match.group(2))
        if 1 <= month <= 12:
            return date(int(match.group(1)), month, 1)
    return None


def parse_world_bank_payload(
    payload: Any,
    *,
    fallback_indicator: str,
) -> tuple[list[NormalizedEconomicSeries], int, int]:
    """Parse World Bank v2 JSON response into normalized series & observations.

    Returns (series_list, total_pages, failed_rows). Missing values remain None.
    """
    if not isinstance(payload, list) or len(payload) < 2:
        raise ProviderResponseError(
            "World Bank response did not match expected [meta, data] format."
        )

    meta = payload[0] if isinstance(payload[0], dict) else {}
    total_pages = int(meta.get("pages") or 1)
    rows = payload[1]
    if rows is None:
        return [], total_pages, 0
    if not isinstance(rows, list):
        raise ProviderResponseError("World Bank data element is not a list.")

    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    failed = 0

    for row in rows:
        if not isinstance(row, dict):
            failed += 1
            continue

        indicator_info = row.get("indicator") or {}
        country_info = row.get("country") or {}
        code = str(indicator_info.get("id") or fallback_indicator).strip()
        name = str(indicator_info.get("value") or code).strip()
        country_code = str(
            row.get("countryiso3code") or country_info.get("id") or ""
        ).strip().upper()
        obs_date = parse_world_bank_date(str(row.get("date") or ""))
        if not code or not country_code or obs_date is None:
            failed += 1
            continue

        raw_value = row.get("value")
        parsed_value: Decimal | None
        if raw_value is None or raw_value == "":
            parsed_value = None
        else:
            try:
                parsed_value = Decimal(str(raw_value))
            except (InvalidOperation, ValueError):
                failed += 1
                continue

        unit = str(row.get("unit") or "").strip() or None
        key = (code, country_code)
        bucket = grouped.setdefault(
            key,
            {
                "name": name,
                "unit": unit,
                "country_name": str(country_info.get("value") or "").strip() or None,
                "observations": [],
            },
        )
        bucket["observations"].append(
            NormalizedEconomicObservation(
                observation_date=obs_date,
                value=parsed_value,
                unit=unit,
                metadata={"raw_date": row.get("date"), "decimal": row.get("decimal")},
            )
        )

    series_list = [
        NormalizedEconomicSeries(
            series_code=code,
            name=data["name"],
            country_code=country_code,
            unit=data["unit"],
            frequency="annual",
            metadata={"country_name": data["country_name"]},
            observations=tuple(data["observations"]),
        )
        for (code, country_code), data in grouped.items()
    ]
    return series_list, total_pages, failed


class WorldBankProvider(BaseProvider):
    """Fetches public macroeconomic indicators from the World Bank Open Data API."""

    def __init__(
        self,
        *,
        indicators: list[str],
        countries: list[str],
        timeout_seconds: float = 20.0,
        max_retries: int = 3,
        max_pages: int = 3,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._indicators = indicators
        self._countries = countries
        self._max_pages = max_pages
        self._http = ResilientHttpClient(
            provider_name="WorldBank",
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            requests_per_second=2.0,
            headers={"User-Agent": "FinNewsResearch/0.2 (+https://github.com/finnews)"},
            client=http_client,
        )

    @property
    def source_definition(self) -> SourceDefinition:
        return SourceDefinition(
            name="world_bank",
            provider_type="world_bank",
            base_url="https://api.worldbank.org/v2/",
            description="World Bank Open Data global macroeconomic indicators.",
            polling_interval_minutes=1440,
            requires_api_key=False,
            license_notes="CC BY 4.0 World Bank Open Data; attribute original indicator codes.",
        )

    def fetch(self, request: FetchRequest) -> FetchResult:
        indicators = list(request.queries) if request.queries else list(self._indicators)
        if not indicators or not self._countries:
            return FetchResult(warnings=["World Bank indicators or countries not configured."])

        # Query per (indicator, country) using World Bank's native `mrv` (most recent values)
        # parameter. Multi-country semicolon queries are sorted alphabetically (DEU first),
        # so paginating a single combined request starved all non-DEU countries.
        mrv = max(5, min(request.max_records, 30))
        per_page = max(10, min(mrv, 100))
        result = FetchResult(
            metadata={"indicators": indicators, "countries": self._countries, "mrv": mrv}
        )
        succeeded = 0

        for indicator in indicators:
            merged: dict[tuple[str, str], NormalizedEconomicSeries] = {}
            indicator_succeeded = 0
            for country in self._countries:
                country_code = country.strip().upper()
                if not country_code:
                    continue
                url = WORLD_BANK_INDICATOR_URL.format(country=country_code, indicator=indicator)
                try:
                    page = 1
                    while page <= self._max_pages:
                        params: dict[str, Any] = {
                            "format": "json",
                            "mrv": mrv,
                            "per_page": per_page,
                            "page": page,
                        }
                        payload = self._http.get_json(url, params=params)
                        series_batch, total_pages, failed = parse_world_bank_payload(
                            payload, fallback_indicator=indicator
                        )
                        result.records_failed += failed
                        for series in series_batch:
                            key = (series.series_code, series.country_code)
                            if key in merged:
                                existing = merged[key]
                                merged[key] = NormalizedEconomicSeries(
                                    series_code=existing.series_code,
                                    name=existing.name,
                                    country_code=existing.country_code,
                                    description=existing.description,
                                    unit=existing.unit or series.unit,
                                    frequency=existing.frequency,
                                    metadata=existing.metadata,
                                    observations=existing.observations + series.observations,
                                )
                            else:
                                merged[key] = series
                            result.records_discovered += len(series.observations)

                        if page >= total_pages:
                            break
                        page += 1
                    indicator_succeeded += 1
                except Exception as exc:
                    logger.warning(
                        "World Bank indicator '%s' country '%s' failed: %s",
                        indicator,
                        country_code,
                        exc,
                    )
                    result.warnings.append(
                        f"World Bank indicator '{indicator}' country '{country_code}' failed: {exc}"
                    )
                    result.records_failed += 1

            result.economic_series.extend(merged.values())
            if indicator_succeeded > 0:
                succeeded += 1

        if succeeded == 0 and result.warnings:
            raise ProviderResponseError("; ".join(result.warnings))

        return result

    def close(self) -> None:
        self._http.close()
