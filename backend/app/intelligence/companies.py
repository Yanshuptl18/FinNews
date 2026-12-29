"""Company registry ingestion and name normalization.

Starts with SEC EDGAR's authoritative public company_tickers.json dataset and
exposes a CompanyDatasetLoader protocol so international exchanges/registries
can be added later without modifying existing resolution logic.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.errors import ProviderConfigError, ProviderResponseError
from app.ingestion.http import ResilientHttpClient
from app.models.company import Company, CompanyIdentifier

logger = logging.getLogger(__name__)

SEC_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"

# Legal suffixes stripped solely for normalized matching (original legal_name is preserved).
_LEGAL_SUFFIX_RE = re.compile(
    r",?\s*\b("
    r"incorporated|inc|corporation|corp|company|co|limited|ltd|"
    r"llc|lp|plc|holdings|holding|group|ag|sa|nv|se"
    r")\.?$",
    re.IGNORECASE,
)
_PUNCT_RE = re.compile(r"[^\w\s&]")
_WS_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class CompanySeedRecord:
    """Normalized record emitted by an authoritative company dataset loader."""

    canonical_name: str
    legal_name: str | None = None
    primary_ticker: str | None = None
    exchange: str | None = None
    country_code: str | None = None
    cik: str | None = None
    isin: str | None = None
    source: str = "sec_company_tickers"
    aliases: tuple[str, ...] = ()


class CompanyDatasetLoader(Protocol):
    """Extensible interface for adding global company registries in future phases."""

    def load(self, *, max_records: int | None = None) -> list[CompanySeedRecord]:
        """Return normalized company seed records."""


def normalize_company_name(name: str) -> str:
    """Normalize a company name for deterministic matching and alias dedup."""
    cleaned = _PUNCT_RE.sub(" ", name.strip())
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    while True:
        stripped = _LEGAL_SUFFIX_RE.sub("", cleaned).strip(" ,.-")
        if stripped == cleaned:
            break
        cleaned = stripped
    return cleaned.lower()


def clean_display_name(name: str) -> str:
    """Produce a tidy display string without inventing missing words."""
    return _WS_RE.sub(" ", name.strip())[:255]


def parse_sec_company_tickers(
    payload: dict[str, Any],
    *,
    max_records: int | None = None,
    target_ciks: set[str] | None = None,
) -> list[CompanySeedRecord]:
    """Parse SEC EDGAR company_tickers.json mapping into CompanySeedRecord objects."""
    if not isinstance(payload, dict):
        raise ProviderResponseError("SEC company_tickers payload must be a JSON object.")

    normalized_targets: set[str] | None = None
    if target_ciks is not None:
        normalized_targets = {
            "".join(ch for ch in raw if ch.isdigit()).zfill(10)
            for raw in target_ciks
            if any(ch.isdigit() for ch in raw)
        }
        if not normalized_targets:
            return []

    records: list[CompanySeedRecord] = []
    seen_ciks: set[str] = set()

    for entry in payload.values():
        if not isinstance(entry, dict):
            continue
        raw_cik = str(entry.get("cik_str") or "").strip()
        raw_ticker = str(entry.get("ticker") or "").strip().upper()
        raw_title = clean_display_name(str(entry.get("title") or ""))
        if not raw_cik or not raw_title:
            continue

        digits = "".join(ch for ch in raw_cik if ch.isdigit())
        if not digits:
            continue
        cik_padded = digits.zfill(10)
        if normalized_targets is not None and cik_padded not in normalized_targets:
            continue
        if cik_padded in seen_ciks:
            continue
        seen_ciks.add(cik_padded)

        normalized_short = normalize_company_name(raw_title)
        aliases: list[str] = []
        if normalized_short and normalized_short != raw_title.lower():
            aliases.append(normalized_short)

        records.append(
            CompanySeedRecord(
                canonical_name=raw_title,
                legal_name=raw_title,
                primary_ticker=raw_ticker or None,
                exchange=None,
                country_code="USA",
                cik=cik_padded,
                source="sec_company_tickers",
                aliases=tuple(aliases),
            )
        )
        if max_records is not None and len(records) >= max_records:
            break

    return records


class SecCompanyTickerLoader:
    """Compliant, disk-cached loader for SEC EDGAR's public company_tickers.json."""

    def __init__(
        self,
        *,
        user_agent: str,
        cache_path: str | Path = ".cache/sec_company_tickers.json",
        cache_ttl_hours: int = 168,
        timeout_seconds: float = 20.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._user_agent = user_agent.strip()
        self._cache_path = Path(cache_path)
        self._cache_ttl_seconds = cache_ttl_hours * 3600
        self._http = ResilientHttpClient(
            provider_name="SEC_TICKERS",
            timeout_seconds=timeout_seconds,
            max_retries=2,
            requests_per_second=2.0,
            headers={
                "User-Agent": self._user_agent,
                "Accept-Encoding": "gzip, deflate",
                "Accept": "application/json",
            },
            client=http_client,
        )

    def _read_cache(self) -> dict[str, Any] | None:
        if not self._cache_path.exists():
            return None
        age = time.time() - self._cache_path.stat().st_mtime
        if age > self._cache_ttl_seconds:
            return None
        try:
            data = json.loads(self._cache_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    def _write_cache(self, payload: dict[str, Any]) -> None:
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            self._cache_path.write_text(json.dumps(payload), encoding="utf-8")
        except OSError as exc:
            logger.warning("Could not write SEC tickers cache: %s", exc)

    def load(
        self,
        *,
        max_records: int | None = None,
        target_ciks: set[str] | None = None,
    ) -> list[CompanySeedRecord]:
        payload = self._read_cache()
        if payload is None:
            if not self._user_agent or "@" not in self._user_agent:
                raise ProviderConfigError(
                    "SEC_EDGAR_USER_AGENT must contain an app name and contact email."
                )
            data = self._http.get_json(SEC_COMPANY_TICKERS_URL)
            if not isinstance(data, dict):
                raise ProviderResponseError("Unexpected SEC company_tickers JSON payload.")
            payload = data
            self._write_cache(payload)

        return parse_sec_company_tickers(
            payload, max_records=max_records, target_ciks=target_ciks
        )

    def close(self) -> None:
        self._http.close()


def _upsert_identifier(
    session: Session,
    company_id: int,
    identifier_type: str,
    identifier_value: str,
    normalized_value: str,
    source: str,
    confidence: float = 1.0,
) -> bool:
    if not identifier_value or not normalized_value:
        return False
    existing = session.scalar(
        select(CompanyIdentifier).where(
            CompanyIdentifier.company_id == company_id,
            CompanyIdentifier.identifier_type == identifier_type,
            CompanyIdentifier.normalized_value == normalized_value,
        )
    )
    if existing is not None:
        return False
    session.add(
        CompanyIdentifier(
            company_id=company_id,
            identifier_type=identifier_type,
            identifier_value=identifier_value[:255],
            normalized_value=normalized_value[:255],
            source=source,
            confidence=confidence,
        )
    )
    return True


def upsert_company_records(
    session: Session,
    records: list[CompanySeedRecord],
) -> tuple[int, int, int]:
    """Persist company seed records idempotently.

    Returns (companies_inserted, companies_updated, identifiers_inserted).
    """
    inserted = 0
    updated = 0
    identifiers_inserted = 0

    for rec in records:
        company: Company | None = None
        if rec.cik:
            company = session.scalar(select(Company).where(Company.cik == rec.cik))
        if company is None and rec.isin:
            company = session.scalar(select(Company).where(Company.isin == rec.isin))
        if company is None:
            norm_name = normalize_company_name(rec.canonical_name)
            candidates = session.scalars(
                select(Company).where(Company.canonical_name == rec.canonical_name)
            ).all()
            if (
                len(candidates) == 1
                and normalize_company_name(candidates[0].canonical_name) == norm_name
            ):
                company = candidates[0]

        if company is None:
            company = Company(
                canonical_name=rec.canonical_name,
                legal_name=rec.legal_name,
                primary_ticker=rec.primary_ticker,
                exchange=rec.exchange,
                country_code=rec.country_code,
                cik=rec.cik,
                isin=rec.isin,
            )
            session.add(company)
            session.flush()
            inserted += 1
        else:
            changed = False
            if rec.primary_ticker and not company.primary_ticker:
                company.primary_ticker = rec.primary_ticker
                changed = True
            if rec.legal_name and not company.legal_name:
                company.legal_name = rec.legal_name
                changed = True
            if rec.exchange and not company.exchange:
                company.exchange = rec.exchange
                changed = True
            if rec.country_code and not company.country_code:
                company.country_code = rec.country_code
                changed = True
            if changed:
                updated += 1

        # Store provenance-tagged identifiers.
        if rec.cik and _upsert_identifier(
            session, company.id, "cik", rec.cik, rec.cik, rec.source
        ):
            identifiers_inserted += 1
        if rec.isin and _upsert_identifier(
            session, company.id, "isin", rec.isin, rec.isin.upper(), rec.source
        ):
            identifiers_inserted += 1
        if rec.primary_ticker and _upsert_identifier(
            session,
            company.id,
            "ticker",
            rec.primary_ticker,
            rec.primary_ticker.upper(),
            rec.source,
        ):
            identifiers_inserted += 1
        if rec.legal_name:
            norm_legal = normalize_company_name(rec.legal_name)
            if _upsert_identifier(
                session,
                company.id,
                "legal_name",
                rec.legal_name,
                norm_legal,
                rec.source,
            ):
                identifiers_inserted += 1
        for alias in rec.aliases:
            norm_alias = normalize_company_name(alias)
            if norm_alias and _upsert_identifier(
                session,
                company.id,
                "alias",
                alias,
                norm_alias,
                rec.source,
                confidence=0.9,
            ):
                identifiers_inserted += 1

    session.commit()
    return inserted, updated, identifiers_inserted
