"""Normalization helpers for URLs, timestamps, text, publishers, and content hashes."""

from __future__ import annotations

import hashlib
import html
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Only strip well-known tracking parameters that never identify distinct content.
TRACKING_QUERY_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "utm_id",
        "fbclid",
        "gclid",
        "gclsrc",
        "dclid",
        "mc_cid",
        "mc_eid",
        "mkt_tok",
        "ref_src",
    }
)

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_GDELT_DATE_RE = re.compile(r"^\d{8}T\d{6}Z$")
_LANG_MAP = {
    "english": "en",
    "eng": "en",
    "en-us": "en",
    "en-gb": "en",
    "french": "fr",
    "fra": "fr",
    "german": "de",
    "deu": "de",
    "spanish": "es",
    "spa": "es",
    "japanese": "ja",
    "jpn": "ja",
    "chinese": "zh",
    "zho": "zh",
    "hindi": "hi",
    "hin": "hi",
}


def normalize_text(value: str | None, *, max_length: int | None = None) -> str | None:
    """Strip HTML tags, unescape entities, and collapse whitespace safely."""
    if not value:
        return None
    cleaned = html.unescape(_TAG_RE.sub(" ", value))
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    if not cleaned:
        return None
    if max_length is not None and len(cleaned) > max_length:
        return cleaned[:max_length].rstrip()
    return cleaned


def normalize_url(url: str) -> str:
    """Canonicalize an HTTP(S) URL for idempotent comparison and storage."""
    raw = url.strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    if netloc.endswith(":80") and scheme == "http":
        netloc = netloc[:-3]
    elif netloc.endswith(":443") and scheme == "https":
        netloc = netloc[:-4]

    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    filtered_query = [
        (key, val)
        for key, val in parse_qsl(parts.query, keep_blank_values=False)
        if key.lower() not in TRACKING_QUERY_PARAMS
    ]
    filtered_query.sort()
    query = urlencode(filtered_query, doseq=True)

    return urlunsplit((scheme, netloc, path, query, ""))


def normalize_publisher(publisher: str | None, fallback_url: str = "") -> str:
    """Normalize publisher display name without inventing unrelated entities."""
    cleaned = normalize_text(publisher)
    if cleaned:
        return cleaned[:255]
    if fallback_url:
        host = urlsplit(fallback_url).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        if host:
            return host[:255]
    return "Unknown Publisher"


def normalize_language(language: str | None) -> str | None:
    """Map common language names or locale tags to short lowercase ISO codes."""
    if not language:
        return None
    lowered = language.strip().lower()
    if not lowered:
        return None
    if lowered in _LANG_MAP:
        return _LANG_MAP[lowered]
    primary = lowered.split("-")[0].split("_")[0]
    if primary in _LANG_MAP:
        return _LANG_MAP[primary]
    if primary.isalpha() and 2 <= len(primary) <= 3:
        return primary
    return None


def parse_to_utc(value: str | datetime | None) -> datetime | None:
    """Parse common ISO, RFC-2822, YYYY-MM-DD, or GDELT timestamps into UTC datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    raw = value.strip()
    if not raw:
        return None

    # GDELT DOC API format: 20261220T063000Z
    if _GDELT_DATE_RE.match(raw):
        return datetime.strptime(raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)

    # ISO-8601 (supports trailing Z)
    try:
        iso_candidate = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
        parsed = datetime.fromisoformat(iso_candidate)
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    except ValueError:
        pass

    # RFC-2822 (common in RSS feeds)
    try:
        parsed_rfc = parsedate_to_datetime(raw)
        return (
            parsed_rfc.replace(tzinfo=UTC)
            if parsed_rfc.tzinfo is None
            else parsed_rfc.astimezone(UTC)
        )
    except (TypeError, ValueError, IndexError):
        return None


def compute_content_hash(
    *,
    title: str,
    publisher: str,
    snippet: str | None = None,
    permitted_content: str | None = None,
) -> str:
    """Generate a stable SHA-256 hash from normalized document text fields."""
    parts = [
        (normalize_text(title) or "").lower(),
        (normalize_text(publisher) or "").lower(),
        (normalize_text(snippet) or "").lower(),
        (normalize_text(permitted_content) or "").lower(),
    ]
    digest_input = "|".join(parts).encode("utf-8")
    return hashlib.sha256(digest_input).hexdigest()
