"""GDELT DOC API v2 connector for global financial news discovery."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.ingestion.base import BaseProvider
from app.ingestion.deduplication import compute_similarity_fingerprint
from app.ingestion.errors import ProviderResponseError
from app.ingestion.http import ResilientHttpClient
from app.ingestion.normalization import (
    compute_content_hash,
    normalize_language,
    normalize_publisher,
    normalize_text,
    normalize_url,
    parse_to_utc,
)
from app.ingestion.schemas import (
    ContentCompleteness,
    FetchRequest,
    FetchResult,
    NormalizedDocument,
    SourceDefinition,
)

logger = logging.getLogger(__name__)

GDELT_DOC_ENDPOINT = "https://api.gdeltproject.org/api/v2/doc/doc"


def parse_gdelt_payload(
    payload: dict[str, Any],
    *,
    query: str,
) -> tuple[list[NormalizedDocument], int]:
    """Parse a GDELT DOC API v2 JSON response into normalized metadata documents."""
    raw_articles = payload.get("articles")
    if raw_articles is None:
        return [], 0
    if not isinstance(raw_articles, list):
        raise ProviderResponseError("GDELT response 'articles' field is not a list.")

    documents: list[NormalizedDocument] = []
    failed = 0

    for item in raw_articles:
        if not isinstance(item, dict):
            failed += 1
            continue

        raw_url = str(item.get("url") or "").strip()
        title = normalize_text(item.get("title"), max_length=1000)
        if not raw_url or not title or not raw_url.startswith(("http://", "https://")):
            failed += 1
            continue

        canonical_url = normalize_url(raw_url)
        publisher = normalize_publisher(item.get("domain"), fallback_url=canonical_url)
        published_at = parse_to_utc(item.get("seendate"))
        language = normalize_language(item.get("language"))
        snippet = normalize_text(
            item.get("snippet") or item.get("socialimage_caption"), max_length=800
        )
        completeness: ContentCompleteness = "snippet_only" if snippet else "metadata_only"

        content_hash = compute_content_hash(
            title=title,
            publisher=publisher,
            snippet=snippet,
        )

        documents.append(
            NormalizedDocument(
                title=title,
                original_url=raw_url,
                canonical_url=canonical_url,
                publisher=publisher,
                content_hash=content_hash,
                document_type="news_article",
                content_completeness=completeness,
                external_id=canonical_url[:255],
                description=None,
                snippet=snippet,
                language=language,
                published_at=published_at,
                permitted_content=None,
                license_metadata={
                    "source": "GDELT Project DOC API v2",
                    "access": "metadata_or_snippet_only",
                    "attribution_url": raw_url,
                },
                metadata={
                    "query": query,
                    "source_country": item.get("sourcecountry"),
                    "domain": item.get("domain"),
                    "similarity_fingerprint": compute_similarity_fingerprint(
                        f"{title} {snippet or ''}"
                    ),
                },
            )
        )

    return documents, failed


class GdeltProvider(BaseProvider):
    """Fetches global financial news metadata from the public GDELT DOC API."""

    def __init__(
        self,
        *,
        default_queries: list[str],
        timespan: str = "24h",
        timeout_seconds: float = 20.0,
        max_retries: int = 3,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._default_queries = default_queries
        self._timespan = timespan
        self._http = ResilientHttpClient(
            provider_name="GDELT",
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            # GDELT recommends gentle pacing on the free public DOC endpoint.
            requests_per_second=0.5,
            headers={"User-Agent": "FinNewsResearch/0.2 (+https://github.com/finnews)"},
            client=http_client,
        )

    @property
    def source_definition(self) -> SourceDefinition:
        return SourceDefinition(
            name="gdelt",
            provider_type="gdelt",
            base_url=GDELT_DOC_ENDPOINT,
            description="GDELT DOC API v2 global financial and economic news discovery.",
            polling_interval_minutes=30,
            requires_api_key=False,
            license_notes=(
                "Metadata discovery only; stores original publisher URLs and never scrapes "
                "or stores unauthorized full article text."
            ),
        )

    def fetch(self, request: FetchRequest) -> FetchResult:
        queries = list(request.queries) if request.queries else list(self._default_queries)
        if not queries:
            return FetchResult(warnings=["No GDELT search queries configured."])

        bounded_total = max(1, min(request.max_records, 250))
        per_query_limit = max(
            1, min(bounded_total, (bounded_total + len(queries) - 1) // len(queries))
        )

        result = FetchResult(metadata={"queries": queries, "timespan": self._timespan})
        for query in queries:
            params: dict[str, Any] = {
                "query": query,
                "mode": "ArtList",
                "format": "json",
                "sort": "DateDesc",
                "maxrecords": per_query_limit,
            }
            if request.since is not None:
                params["startdatetime"] = request.since.strftime("%Y%m%d%H%M%S")
            if request.until is not None:
                params["enddatetime"] = request.until.strftime("%Y%m%d%H%M%S")
            if request.since is None and request.until is None:
                params["timespan"] = self._timespan

            try:
                payload = self._http.get_json(GDELT_DOC_ENDPOINT, params=params)
                if not isinstance(payload, dict):
                    raise ProviderResponseError("GDELT returned unexpected JSON structure.")
                docs, failed = parse_gdelt_payload(payload, query=query)
                result.documents.extend(docs)
                result.records_discovered += len(docs) + failed
                result.records_failed += failed
            except Exception as exc:
                logger.warning("GDELT query '%s' failed: %s", query, exc)
                result.warnings.append(f"GDELT query '{query}' failed: {exc}")
                result.records_failed += 1

        if result.documents:
            result.documents = result.documents[:bounded_total]
        elif result.warnings and result.records_discovered == 0:
            raise ProviderResponseError("; ".join(result.warnings))

        return result

    def close(self) -> None:
        self._http.close()
