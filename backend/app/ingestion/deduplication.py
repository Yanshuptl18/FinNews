"""Three-level deduplication utilities for normalized ingestion records.

Level 1: Canonical URL match (within the same source) — prevents refetch duplicates.
Level 2: Exact SHA-256 content hash — flags exact duplicate content.
Level 3: Similarity fingerprint preparation — deterministic token shingles stored
         as groundwork for future near-duplicate / syndication detection (Phase 3+).

Note: Legitimate publisher-specific articles reporting the same event are retained.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from app.ingestion.normalization import normalize_text
from app.ingestion.schemas import NormalizedDocument

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def compute_similarity_fingerprint(text: str, *, shingle_size: int = 3) -> list[str]:
    """Produce sorted compact token-shingle hashes for future near-duplicate checks."""
    normalized = (normalize_text(text) or "").lower()
    tokens = _TOKEN_RE.findall(normalized)
    if not tokens:
        return []
    if len(tokens) < shingle_size:
        shingles = [" ".join(tokens)]
    else:
        shingles = [
            " ".join(tokens[i : i + shingle_size])
            for i in range(len(tokens) - shingle_size + 1)
        ]
    hashed = {
        hashlib.blake2b(shingle.encode("utf-8"), digest_size=8).hexdigest()
        for shingle in shingles
    }
    return sorted(hashed)[:64]


@dataclass
class DeduplicationResult:
    """Batch deduplication output preserving source-distinct items."""

    unique_documents: list[NormalizedDocument]
    duplicate_count: int


def deduplicate_batch(
    documents: list[NormalizedDocument],
    *,
    existing_urls: set[str] | None = None,
    existing_hashes: set[str] | None = None,
) -> DeduplicationResult:
    """Filter exact URL and content-hash duplicates within a single ingestion batch.

    Publisher-specific articles covering the same event with distinct URLs and
    distinct text are preserved intentionally.
    """
    seen_urls: set[str] = set(existing_urls or ())
    seen_hashes: set[str] = set(existing_hashes or ())
    unique: list[NormalizedDocument] = []
    duplicates = 0

    for doc in documents:
        url_key = doc.canonical_url
        if not url_key:
            duplicates += 1
            continue

        # Level 1: canonical URL deduplication.
        if url_key in seen_urls:
            duplicates += 1
            continue

        # Level 2: exact normalized content hash deduplication.
        if doc.content_hash in seen_hashes:
            duplicates += 1
            continue

        seen_urls.add(url_key)
        seen_hashes.add(doc.content_hash)
        unique.append(doc)

    return DeduplicationResult(unique_documents=unique, duplicate_count=duplicates)
