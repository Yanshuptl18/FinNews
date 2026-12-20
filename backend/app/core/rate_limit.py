"""Lightweight in-memory IP sliding-window rate limiter for public API access.

Known Phase 1 constraint: counters live in process memory and reset on restart
or spin-down. This matches single-instance free-tier deployment without Redis.
"""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Awaitable, Callable
from threading import Lock

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.exceptions import error_payload


class SlidingWindowLimiter:
    """Thread-safe per-client sliding-window request limiter."""

    def __init__(self, max_requests: int, window_seconds: int = 60, max_clients: int = 10_000):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_clients = max_clients
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()

    def allow(self, client_key: str, now: float | None = None) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        current = time.monotonic() if now is None else now
        cutoff = current - self.window_seconds

        with self._lock:
            self._prune_if_needed(cutoff)
            timestamps = self._hits.setdefault(client_key, deque())
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= self.max_requests:
                retry_after = max(1, math.ceil((timestamps[0] + self.window_seconds) - current))
                return False, retry_after

            timestamps.append(current)
            return True, 0

    def _prune_if_needed(self, cutoff: float) -> None:
        if len(self._hits) < self.max_clients:
            return
        stale_keys = [
            key for key, values in self._hits.items() if not values or values[-1] <= cutoff
        ]
        for key in stale_keys:
            del self._hits[key]


def extract_client_ip(request: Request, trusted_proxy_count: int) -> str:
    """Resolve client IP while limiting X-Forwarded-For spoofing."""
    if trusted_proxy_count > 0:
        forwarded_for = request.headers.get("x-forwarded-for", "")
        if forwarded_for:
            parts = [part.strip() for part in forwarded_for.split(",") if part.strip()]
            if parts:
                index = max(0, len(parts) - trusted_proxy_count)
                return parts[index]
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Applies per-IP rate limiting to public endpoints."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        enabled: bool = True,
        requests_per_minute: int = 60,
        trusted_proxy_count: int = 0,
        exempt_paths: set[str] | None = None,
    ) -> None:
        super().__init__(app)
        self.enabled = enabled
        self.trusted_proxy_count = trusted_proxy_count
        self.exempt_paths = exempt_paths or set()
        self.limiter = SlidingWindowLimiter(max_requests=requests_per_minute, window_seconds=60)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if not self.enabled or request.url.path in self.exempt_paths:
            return await call_next(request)

        client_ip = extract_client_ip(request, self.trusted_proxy_count)
        allowed, retry_after = self.limiter.allow(client_ip)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content=error_payload(
                    code="rate_limit_exceeded",
                    message=f"Too many requests. Please retry after {retry_after} seconds.",
                    status_code=429,
                ),
                headers={"Retry-After": str(retry_after)},
            )

        return await call_next(request)
