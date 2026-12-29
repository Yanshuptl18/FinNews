"""Reusable RSS/Atom feed connector for official releases and public financial feeds."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from time import struct_time
from typing import Any
from urllib.parse import urljoin

import feedparser
import httpx

from app.core.url_safety import UnsafeUrlError, validate_public_http_url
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
    DocumentType,
    FetchRequest,
    FetchResult,
    NormalizedDocument,
    SourceDefinition,
)

logger = logging.getLogger(__name__)


def _struct_time_to_utc(value: Any) -> datetime | None:
    if isinstance(value, struct_time):
        return datetime(*value[:6], tzinfo=UTC)
    return None


def _infer_document_type(feed_url: str, feed_title: str) -> DocumentType:
    combined = f"{feed_url} {feed_title}".lower()
    if any(
        token in combined
        for token in (
            "federalreserve",
            "ecb.europa",
            "bankofengland",
            "bis.org",
            "rbi.org.in",
            "central bank",
        )
    ):
        return "central_bank_release"
    if "sebi.gov.in" in combined:
        return "regulatory_filing"
    if "pressrelease" in combined or "press release" in combined or "sec.gov" in combined:
        return "press_release"
    return "news_article"


def parse_rss_feed(
    raw_content: str | bytes,
    *,
    feed_url: str,
    max_entries: int = 25,
) -> tuple[list[NormalizedDocument], int, list[str]]:
    """Parse an RSS/Atom XML payload into normalized documents."""
    parsed = feedparser.parse(raw_content)
    warnings: list[str] = []
    if parsed.get("bozo") and not parsed.get("entries"):
        bozo_exc = parsed.get("bozo_exception")
        detail = type(bozo_exc).__name__ if bozo_exc else "parse error"
        raise ProviderResponseError(f"Malformed RSS/Atom feed at {feed_url}: {detail}")

    feed_meta = parsed.get("feed") or {}
    feed_title = normalize_text(feed_meta.get("title"), max_length=255) or ""
    feed_language = normalize_language(feed_meta.get("language"))
    doc_type = _infer_document_type(feed_url, feed_title)

    documents: list[NormalizedDocument] = []
    failed = 0

    for entry in (parsed.get("entries") or [])[:max_entries]:
        try:
            raw_url = str(entry.get("link") or "").strip()
            title = normalize_text(entry.get("title"), max_length=1000)
            if not raw_url or not title or not raw_url.startswith(("http://", "https://")):
                failed += 1
                continue

            canonical_url = normalize_url(raw_url)
            source_field = entry.get("source")
            raw_pub = source_field.get("title") if isinstance(source_field, dict) else feed_title
            publisher = normalize_publisher(raw_pub, fallback_url=canonical_url)

            published_at = (
                _struct_time_to_utc(entry.get("published_parsed"))
                or _struct_time_to_utc(entry.get("updated_parsed"))
                or parse_to_utc(entry.get("published") or entry.get("updated"))
            )

            summary = normalize_text(
                entry.get("summary") or entry.get("description"), max_length=1200
            )
            completeness: ContentCompleteness = "snippet_only" if summary else "metadata_only"
            entry_id = normalize_text(
                str(entry.get("id") or entry.get("guid") or ""), max_length=255
            )
            language = normalize_language(entry.get("language")) or feed_language

            content_hash = compute_content_hash(
                title=title,
                publisher=publisher,
                snippet=summary,
            )

            documents.append(
                NormalizedDocument(
                    title=title,
                    original_url=raw_url,
                    canonical_url=canonical_url,
                    publisher=publisher,
                    content_hash=content_hash,
                    document_type=doc_type,
                    content_completeness=completeness,
                    external_id=entry_id or canonical_url[:255],
                    description=summary,
                    snippet=summary,
                    language=language,
                    published_at=published_at,
                    permitted_content=None,
                    license_metadata={
                        "source": "Public RSS/Atom Feed",
                        "feed_url": feed_url,
                        "access": "summary_only_no_full_reproduction",
                    },
                    metadata={
                        "feed_url": feed_url,
                        "feed_title": feed_title or None,
                        "similarity_fingerprint": compute_similarity_fingerprint(
                            f"{title} {summary or ''}"
                        ),
                    },
                )
            )
        except Exception as exc:
            failed += 1
            warnings.append(f"Skipped invalid entry in {feed_url}: {type(exc).__name__}")

    return documents, failed, warnings


class RssProvider(BaseProvider):
    """Fetches financial announcements and releases from configurable RSS/Atom feeds."""

    def __init__(
        self,
        *,
        feed_urls: list[str],
        user_agent: str = "FinNewsResearch/0.2 (contact@example.com)",
        timeout_seconds: float = 20.0,
        max_retries: int = 2,
        max_response_bytes: int = 5_000_000,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._feed_urls = feed_urls
        self._resolve_dns = http_client is None
        self._max_response_bytes = max_response_bytes
        # Conditional HTTP cache (ETag / Last-Modified) for unchanged feed skipping (HTTP 304).
        self._etag_cache: dict[str, str] = {}
        self._last_modified_cache: dict[str, str] = {}
        self._http = ResilientHttpClient(
            provider_name="RSS",
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            requests_per_second=2.0,
            headers={"User-Agent": user_agent},
            follow_redirects=False,
            client=http_client,
        )

    def _safe_get_rss(self, feed_url: str, *, max_redirects: int = 3) -> httpx.Response:
        current_url = validate_public_http_url(feed_url, resolve_dns=self._resolve_dns)
        cond_headers: dict[str, str] = {}
        if etag := self._etag_cache.get(feed_url):
            cond_headers["If-None-Match"] = etag
        if last_mod := self._last_modified_cache.get(feed_url):
            cond_headers["If-Modified-Since"] = last_mod

        for _ in range(max_redirects + 1):
            response = self._http.get(current_url, headers=cond_headers or None)
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location")
                if not location:
                    raise ProviderResponseError(
                        f"RSS redirect from '{current_url}' missing Location header."
                    )
                next_url = urljoin(current_url, location)
                current_url = validate_public_http_url(next_url, resolve_dns=self._resolve_dns)
                continue
            if response.status_code == 304:
                return response
            if len(response.content) > self._max_response_bytes:
                raise ProviderResponseError(
                    f"RSS feed '{feed_url}' exceeded max size ({self._max_response_bytes} bytes)."
                )
            if resp_etag := response.headers.get("etag"):
                self._etag_cache[feed_url] = resp_etag
            if resp_lm := response.headers.get("last-modified"):
                self._last_modified_cache[feed_url] = resp_lm
            return response
        raise ProviderResponseError(f"RSS feed '{feed_url}' exceeded max redirects.")

    @property
    def source_definition(self) -> SourceDefinition:
        return SourceDefinition(
            name="rss",
            provider_type="rss",
            base_url="https://www.federalreserve.gov/feeds/press_all.xml",
            description=(
                "Public RSS/Atom feeds from central banks, regulators, and official releases."
            ),
            polling_interval_minutes=30,
            requires_api_key=False,
            license_notes=(
                "Stores publisher-supplied RSS metadata and summaries only; does not treat RSS "
                "syndication as permission to republish full articles."
            ),
        )

    def fetch(self, request: FetchRequest) -> FetchResult:
        feeds = list(request.queries) if request.queries else list(self._feed_urls)
        if not feeds:
            return FetchResult(warnings=["No RSS feed URLs configured."])

        bounded_total = max(1, min(request.max_records, 250))
        per_feed_limit = max(1, min(bounded_total, (bounded_total + len(feeds) - 1) // len(feeds)))

        result = FetchResult(metadata={"feeds": feeds, "not_modified_count": 0})
        feeds_succeeded = 0

        for feed_url in feeds:
            try:
                response = self._safe_get_rss(feed_url)
                if response.status_code == 304:
                    result.metadata["not_modified_count"] = (
                        int(result.metadata.get("not_modified_count", 0)) + 1
                    )
                    feeds_succeeded += 1
                    continue
                docs, failed, feed_warnings = parse_rss_feed(
                    response.content,
                    feed_url=feed_url,
                    max_entries=per_feed_limit,
                )
                result.documents.extend(docs)
                result.records_discovered += len(docs) + failed
                result.records_failed += failed
                result.warnings.extend(feed_warnings)
                feeds_succeeded += 1
            except UnsafeUrlError as exc:
                logger.warning("Blocked unsafe RSS URL '%s': %s", feed_url, exc)
                result.warnings.append(f"Blocked unsafe RSS URL '{feed_url}': {exc}")
                result.records_failed += 1
            except Exception as exc:
                logger.warning("RSS feed '%s' failed: %s", feed_url, exc)
                result.warnings.append(f"RSS feed '{feed_url}' failed: {exc}")
                result.records_failed += 1

        if feeds_succeeded == 0 and result.warnings:
            raise ProviderResponseError("; ".join(result.warnings))

        result.documents = result.documents[:bounded_total]
        return result

    def close(self) -> None:
        self._http.close()
