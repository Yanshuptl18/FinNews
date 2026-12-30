"""Compliant SEC EDGAR submissions connector (10-K, 10-Q, 8-K, 20-F, 6-K metadata)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.ingestion.base import BaseProvider
from app.ingestion.deduplication import compute_similarity_fingerprint
from app.ingestion.errors import ProviderConfigError, ProviderResponseError
from app.ingestion.http import ResilientHttpClient
from app.ingestion.normalization import (
    compute_content_hash,
    normalize_text,
    normalize_url,
    parse_to_utc,
)
from app.ingestion.schemas import (
    FetchRequest,
    FetchResult,
    NormalizedDocument,
    SourceDefinition,
)

logger = logging.getLogger(__name__)

SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"


def normalize_cik(raw_cik: str) -> str:
    """Zero-pad a numeric CIK string to 10 digits as required by data.sec.gov."""
    digits = "".join(ch for ch in raw_cik.strip() if ch.isdigit())
    if not digits:
        raise ProviderConfigError(f"Invalid SEC CIK identifier: '{raw_cik}'.")
    return digits.zfill(10)


def parse_sec_submissions(
    payload: dict[str, Any],
    *,
    allowed_forms: set[str],
    max_filings: int = 25,
) -> tuple[list[NormalizedDocument], int]:
    """Parse SEC EDGAR company submissions JSON into normalized filing metadata."""
    raw_cik = str(payload.get("cik") or "").strip()
    if not raw_cik:
        raise ProviderResponseError("SEC EDGAR submissions payload missing 'cik'.")
    cik_padded = normalize_cik(raw_cik)
    cik_int = str(int(cik_padded))
    company_name = normalize_text(payload.get("name"), max_length=255) or f"CIK {cik_padded}"
    tickers = payload.get("tickers") if isinstance(payload.get("tickers"), list) else []

    recent = (payload.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    filing_dates = recent.get("filingDate") or []
    accession_numbers = recent.get("accessionNumber") or []
    primary_docs = recent.get("primaryDocument") or []
    report_dates = recent.get("reportDate") or []
    primary_descriptions = recent.get("primaryDocDescription") or []

    count = min(len(forms), len(accession_numbers), len(filing_dates))
    documents: list[NormalizedDocument] = []
    failed = 0

    for idx in range(count):
        if len(documents) >= max_filings:
            break
        form_type = str(forms[idx] or "").strip().upper()
        if allowed_forms and form_type not in allowed_forms:
            continue

        accession = str(accession_numbers[idx] or "").strip()
        if not accession:
            failed += 1
            continue

        accession_no_dash = accession.replace("-", "")
        primary_doc = str(primary_docs[idx] or "").strip() if idx < len(primary_docs) else ""
        if primary_doc:
            filing_url = f"{SEC_ARCHIVES_BASE}/{cik_int}/{accession_no_dash}/{primary_doc}"
        else:
            filing_url = f"{SEC_ARCHIVES_BASE}/{cik_int}/{accession_no_dash}/{accession}-index.htm"

        filing_date_str = str(filing_dates[idx] or "").strip()
        report_date_str = (
            str(report_dates[idx] or "").strip() if idx < len(report_dates) else ""
        )
        description = (
            normalize_text(primary_descriptions[idx], max_length=500)
            if idx < len(primary_descriptions)
            else None
        )
        title = f"{company_name} — Form {form_type} ({filing_date_str})"
        bare_labels = {form_type, f"FORM {form_type}", f"{form_type}/A"}
        if description and description.upper() not in bare_labels and len(description) >= 25:
            snippet = description
        else:
            snippet = f"Official SEC Form {form_type} filed by {company_name.rstrip('.')}."

        canonical_url = normalize_url(filing_url)
        published_at = parse_to_utc(filing_date_str)
        content_hash = compute_content_hash(
            title=title,
            publisher="U.S. Securities and Exchange Commission",
            snippet=snippet,
        )

        documents.append(
            NormalizedDocument(
                title=title,
                original_url=filing_url,
                canonical_url=canonical_url,
                publisher="U.S. Securities and Exchange Commission",
                content_hash=content_hash,
                document_type="regulatory_filing",
                content_completeness="metadata_only",
                external_id=accession,
                description=description,
                snippet=snippet,
                language="en",
                published_at=published_at,
                permitted_content=None,
                license_metadata={
                    "source": "SEC EDGAR public submissions",
                    "access": "public_domain_metadata_only",
                    "fair_access_policy": "https://www.sec.gov/os/accessing-edgar-data",
                },
                metadata={
                    "cik": cik_padded,
                    "company_name": company_name,
                    "tickers": tickers,
                    "form_type": form_type,
                    "accession_number": accession,
                    "filing_date": filing_date_str or None,
                    "report_date": report_date_str or None,
                    "primary_document": primary_doc or None,
                    "similarity_fingerprint": compute_similarity_fingerprint(
                        f"{title} {snippet}"
                    ),
                },
            )
        )

    return documents, failed


class SecEdgarProvider(BaseProvider):
    """Compliant SEC EDGAR filing metadata connector (strictly <= 10 req/s)."""

    def __init__(
        self,
        *,
        user_agent: str,
        default_ciks: list[str],
        form_types: list[str],
        timeout_seconds: float = 20.0,
        max_retries: int = 3,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._user_agent = user_agent.strip()
        self._default_ciks = default_ciks
        self._form_types = {form.strip().upper() for form in form_types if form.strip()}
        self._cache: dict[str, dict[str, Any]] = {}
        self._http = ResilientHttpClient(
            provider_name="SEC_EDGAR",
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            # Conservative 5 req/s cap — safely below SEC's 10 req/s fair-access limit.
            requests_per_second=5.0,
            headers={
                "User-Agent": self._user_agent,
                "Accept-Encoding": "gzip, deflate",
                "Accept": "application/json",
            },
            client=http_client,
        )

    @property
    def source_definition(self) -> SourceDefinition:
        return SourceDefinition(
            name="sec_edgar",
            provider_type="sec_edgar",
            base_url="https://data.sec.gov/",
            description=(
                "Official SEC EDGAR company submissions and 10-K/10-Q/8-K/20-F/6-K filing metadata."
            ),
            polling_interval_minutes=120,
            requires_api_key=False,
            license_notes=(
                "U.S. public regulatory filings. Requires descriptive User-Agent header and "
                "strictly <=10 requests/second fair-access compliance."
            ),
        )

    def is_configured(self) -> tuple[bool, str | None]:
        if not self._user_agent or "@" not in self._user_agent:
            return (
                False,
                "SEC_EDGAR_USER_AGENT must include an application name and contact email.",
            )
        return True, None

    def fetch(self, request: FetchRequest) -> FetchResult:
        configured, reason = self.is_configured()
        if not configured:
            raise ProviderConfigError(reason or "SEC EDGAR is not configured.")

        ciks = list(request.queries) if request.queries else list(self._default_ciks)
        if not ciks:
            return FetchResult(warnings=["No SEC EDGAR CIKs configured."])

        bounded_total = max(1, min(request.max_records, 250))
        per_cik_limit = max(1, min(bounded_total, (bounded_total + len(ciks) - 1) // len(ciks)))

        result = FetchResult(
            metadata={"ciks": ciks, "form_types": sorted(self._form_types)}
        )
        succeeded = 0

        for raw_cik in ciks:
            try:
                cik = normalize_cik(raw_cik)
                payload = self._cache.get(cik)
                if payload is None:
                    data = self._http.get_json(SEC_SUBMISSIONS_URL.format(cik=cik))
                    if not isinstance(data, dict):
                        raise ProviderResponseError("SEC EDGAR returned unexpected JSON structure.")
                    self._cache[cik] = data
                    payload = data

                docs, failed = parse_sec_submissions(
                    payload,
                    allowed_forms=self._form_types,
                    max_filings=per_cik_limit,
                )
                result.documents.extend(docs)
                result.records_discovered += len(docs) + failed
                result.records_failed += failed
                succeeded += 1
            except Exception as exc:
                logger.warning("SEC EDGAR CIK '%s' failed: %s", raw_cik, exc)
                result.warnings.append(f"SEC EDGAR CIK '{raw_cik}' failed: {exc}")
                result.records_failed += 1

        if succeeded == 0 and result.warnings:
            raise ProviderResponseError("; ".join(result.warnings))

        result.documents = result.documents[:bounded_total]
        return result

    def close(self) -> None:
        self._http.close()
