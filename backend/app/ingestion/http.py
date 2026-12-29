"""Reusable HTTP client helper with per-provider rate limiting and retry backoff."""

from __future__ import annotations

import logging
import random
import threading
import time
from typing import Any

import httpx

from app.ingestion.errors import ProviderRateLimitError, ProviderResponseError

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class IntervalRateLimiter:
    """Thread-safe minimum-interval limiter enforcing per-provider request caps."""

    def __init__(self, requests_per_second: float) -> None:
        if requests_per_second <= 0:
            raise ValueError("requests_per_second must be positive")
        self._min_interval = 1.0 / requests_per_second
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def wait(self) -> None:
        """Sleep only as long as required to respect the configured request rate."""
        with self._lock:
            now = time.monotonic()
            delay = self._next_allowed - now
            if delay > 0:
                time.sleep(delay)
                now = time.monotonic()
            self._next_allowed = now + self._min_interval


class ResilientHttpClient:
    """HTTPX wrapper providing connection reuse, rate limiting, and exponential backoff."""

    def __init__(
        self,
        *,
        provider_name: str,
        timeout_seconds: float = 20.0,
        max_retries: int = 3,
        requests_per_second: float = 2.0,
        backoff_base_seconds: float = 0.75,
        max_retry_after_seconds: float = 30.0,
        headers: dict[str, str] | None = None,
        follow_redirects: bool = True,
        client: httpx.Client | None = None,
    ) -> None:
        self.provider_name = provider_name
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self.max_retry_after_seconds = max_retry_after_seconds
        self._rate_limiter = IntervalRateLimiter(requests_per_second)
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(timeout_seconds, connect=min(timeout_seconds, 10.0)),
            headers=headers or {},
            follow_redirects=follow_redirects,
        )

    def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Execute a GET request with rate limiting and bounded exponential backoff."""
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._rate_limiter.wait()
            try:
                response = self._client.get(url, params=params, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    raise ProviderResponseError(
                        f"{self.provider_name} request failed after retries: {type(exc).__name__}"
                    ) from exc
                self._sleep_backoff(attempt)
                continue

            if response.status_code in RETRYABLE_STATUS_CODES:
                if attempt >= self.max_retries:
                    if response.status_code == 429:
                        raise ProviderRateLimitError(
                            f"{self.provider_name} rate limit exceeded (HTTP 429)."
                        )
                    raise ProviderResponseError(
                        f"{self.provider_name} returned HTTP {response.status_code}."
                    )
                retry_after = self._parse_retry_after(response.headers.get("retry-after"))
                if retry_after is not None:
                    time.sleep(min(retry_after, self.max_retry_after_seconds))
                else:
                    self._sleep_backoff(attempt)
                continue

            if response.status_code >= 400:
                raise ProviderResponseError(
                    f"{self.provider_name} returned HTTP {response.status_code}."
                )

            return response

        err_name = type(last_error).__name__ if last_error else "unknown"
        raise ProviderResponseError(f"{self.provider_name} request failed: {err_name}")

    def get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """Execute GET and decode JSON, raising ProviderResponseError on malformed payloads."""
        response = self.get(url, params=params, headers=headers)
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderResponseError(
                f"{self.provider_name} returned invalid JSON response."
            ) from exc

    def _sleep_backoff(self, attempt: int) -> None:
        base_delay = min(self.backoff_base_seconds * (2**attempt), 15.0)
        # Bounded jitter reduces synchronized retry bursts against public APIs.
        delay = base_delay * random.uniform(0.75, 1.25)
        logger.debug("%s retrying in %.2fs (attempt %d)", self.provider_name, delay, attempt + 1)
        time.sleep(delay)

    @staticmethod
    def _parse_retry_after(value: str | None) -> float | None:
        if not value:
            return None
        try:
            parsed = float(value.strip())
            return parsed if parsed >= 0 else None
        except ValueError:
            return None

    def close(self) -> None:
        """Close the underlying HTTPX client if owned by this wrapper."""
        if self._owns_client:
            self._client.close()
