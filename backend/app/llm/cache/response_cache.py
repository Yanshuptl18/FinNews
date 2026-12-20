"""Bounded LRU TTL cache keyed on query, evidence hashes, model, prompt, and style.

Known single-instance limitation: cache lives in process memory and clears on restart.
Provider-side Gemini Context Caching is Paid-Tier ONLY and is intentionally NOT used.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any


def build_cache_key(
    *,
    normalized_query: str,
    evidence_ids: list[str],
    evidence_hashes: list[str],
    model_id: str,
    prompt_version: str,
    temperature: float,
    max_output_tokens: int,
    answer_style: str,
) -> str:
    """Compute a deterministic SHA-256 cache key preventing cross-evidence collisions."""
    material = {
        "q": " ".join(normalized_query.lower().split()),
        "ev": sorted(evidence_ids),
        "hashes": sorted(evidence_hashes),
        "model": model_id,
        "prompt": prompt_version,
        "temp": round(temperature, 3),
        "max_out": max_output_tokens,
        "style": answer_style,
    }
    encoded = json.dumps(material, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class CacheEntry:
    value: Any
    expires_at: float


class LLMResponseCache:
    """Thread-safe bounded LRU cache with TTL expiration."""

    def __init__(self, *, ttl_seconds: int = 1800, max_entries: int = 256) -> None:
        self.ttl_seconds = max(0, ttl_seconds)
        self.max_entries = max(1, max_entries)
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, CacheEntry] = OrderedDict()

    def get(self, key: str, *, now: float | None = None) -> Any | None:
        if self.ttl_seconds <= 0:
            return None
        current = time.monotonic() if now is None else now
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if current >= entry.expires_at:
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            return entry.value

    def set(self, key: str, value: Any, *, now: float | None = None) -> None:
        if self.ttl_seconds <= 0:
            return
        current = time.monotonic() if now is None else now
        with self._lock:
            self._entries[key] = CacheEntry(
                value=value,
                expires_at=current + self.ttl_seconds,
            )
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._entries)
