"""FRED (Federal Reserve Economic Data) API connector.

Requires a free API key from https://fred.stlouisfed.org/docs/api/api_key.html.
The platform remains fully functional when FRED_API_KEY is unset.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.ingestion.base import BaseProvider
from app.ingestion.errors import ProviderConfigError, ProviderResponseError
from app.ingestion.http import ResilientHttpClient
from app.ingestion.schemas import (
    FetchRequest,
    FetchResult,
    NormalizedEconomicObservation,
    NormalizedEconomicSeries,
    SourceDefinition,
)

logger = logging.getLogger(__name__)

FRED_SERIES_URL = "https://api.stlouisfed.org/fred/series"
FRED_OBSERVATIONS_URL = "https://api.stlouisfed.org/fred/series/observations"


def parse_fred_series(
    series_payload: dict[str, Any],
    observations_payload: dict[str, Any],
    *,
    series_id: str,
) -> tuple[NormalizedEconomicSeries, int]:
    """Parse FRED series metadata and observations payloads.

    Converts FRED missing-value marker '.' to None (never 0).
    """
    seriess = series_payload.get("seriess")
    meta = seriess[0] if isinstance(seriess, list) and seriess else {}

    raw_obs = observations_payload.get("observations")
    if raw_obs is None:
        raw_obs = []
    if not isinstance(raw_obs, list):
        raise ProviderResponseError("FRED response 'observations' field is not a list.")

    unit = str(meta.get("units") or "").strip() or None
    observations: list[NormalizedEconomicObservation] = []
    failed = 0

    for item in raw_obs:
        if not isinstance(item, dict):
            failed += 1
            continue
        raw_date = str(item.get("date") or "").strip()
        try:
            obs_date = date.fromisoformat(raw_date)
        except ValueError:
            failed += 1
            continue

        raw_value = str(item.get("value") if item.get("value") is not None else "").strip()
        if raw_value in ("", "."):
            parsed_value: Decimal | None = None
        else:
            try:
                parsed_value = Decimal(raw_value)
            except InvalidOperation:
                failed += 1
                continue

        observations.append(
            NormalizedEconomicObservation(
                observation_date=obs_date,
                value=parsed_value,
                unit=unit,
                metadata={
                    "realtime_start": item.get("realtime_start"),
                    "realtime_end": item.get("realtime_end"),
                },
            )
        )

    series = NormalizedEconomicSeries(
        series_code=series_id.upper(),
        name=str(meta.get("title") or series_id).strip(),
        description=str(meta.get("notes") or "").strip() or None,
        country_code="USA",
        unit=unit,
        frequency=str(meta.get("frequency") or "").strip() or None,
        metadata={
            "seasonal_adjustment": meta.get("seasonal_adjustment"),
            "last_updated": meta.get("last_updated"),
        },
        observations=tuple(observations),
    )
    return series, failed


class FredProvider(BaseProvider):
    """Fetches macroeconomic series and observations from the FRED API."""

    def __init__(
        self,
        *,
        api_key: str,
        default_series_ids: list[str],
        timeout_seconds: float = 20.0,
        max_retries: int = 3,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._default_series_ids = default_series_ids
        self._http = ResilientHttpClient(
            provider_name="FRED",
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            requests_per_second=1.5,
            headers={"User-Agent": "FinNewsResearch/0.2 (+https://github.com/finnews)"},
            client=http_client,
        )

    @property
    def source_definition(self) -> SourceDefinition:
        return SourceDefinition(
            name="fred",
            provider_type="fred",
            base_url="https://api.stlouisfed.org/fred/",
            description="Federal Reserve Economic Data (FRED) macroeconomic indicators.",
            polling_interval_minutes=1440,
            requires_api_key=True,
            license_notes=(
                "Requires free FRED_API_KEY (never exposed to frontend). Some series carry "
                "third-party copyright notices; check series notes before redistribution."
            ),
        )

    def is_configured(self) -> tuple[bool, str | None]:
        if not self._api_key:
            return (
                False,
                "FRED_API_KEY is not configured. Obtain a free key at "
                "https://fred.stlouisfed.org/docs/api/api_key.html.",
            )
        return True, None

    def fetch(self, request: FetchRequest) -> FetchResult:
        configured, reason = self.is_configured()
        if not configured:
            raise ProviderConfigError(reason or "FRED API key missing.")

        series_ids = list(request.queries) if request.queries else list(self._default_series_ids)
        if not series_ids:
            return FetchResult(warnings=["No FRED series IDs configured."])

        limit = max(1, min(request.max_records, 100))
        result = FetchResult(metadata={"series_ids": series_ids})
        succeeded = 0

        for series_id in series_ids:
            try:
                series_payload = self._http.get_json(
                    FRED_SERIES_URL,
                    params={
                        "series_id": series_id,
                        "api_key": self._api_key,
                        "file_type": "json",
                    },
                )
                obs_params: dict[str, Any] = {
                    "series_id": series_id,
                    "api_key": self._api_key,
                    "file_type": "json",
                    "sort_order": "desc",
                    "limit": limit,
                }
                if request.since is not None:
                    obs_params["observation_start"] = request.since.date().isoformat()
                if request.until is not None:
                    obs_params["observation_end"] = request.until.date().isoformat()

                obs_payload = self._http.get_json(FRED_OBSERVATIONS_URL, params=obs_params)
                if not isinstance(series_payload, dict) or not isinstance(obs_payload, dict):
                    raise ProviderResponseError("FRED returned unexpected JSON structure.")

                series, failed = parse_fred_series(
                    series_payload, obs_payload, series_id=series_id
                )
                result.economic_series.append(series)
                result.records_discovered += len(series.observations) + failed
                result.records_failed += failed
                succeeded += 1
            except Exception as exc:
                logger.warning("FRED series '%s' failed: %s", series_id, exc)
                result.warnings.append(f"FRED series '{series_id}' failed: {exc}")
                result.records_failed += 1

        if succeeded == 0 and result.warnings:
            raise ProviderResponseError("; ".join(result.warnings))

        return result

    def close(self) -> None:
        self._http.close()
