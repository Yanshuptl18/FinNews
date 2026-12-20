"""Thread-safe RPM, RPD, token, cooldown, and billing-block quota guard."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass

from app.llm.models import TokenUsage


@dataclass(frozen=True)
class QuotaCheckResult:
    """Result of checking local quota and cost-protection gates before calling an LLM."""

    allowed: bool
    category: str | None = None
    reason: str | None = None
    retry_after_seconds: int | None = None


class QuotaManager:
    """Enforces conservative free-tier limits independently from embedding quotas."""

    def __init__(
        self,
        *,
        max_requests_per_minute: int = 10,
        max_requests_per_day: int = 200,
        cooldown_seconds: int = 60,
    ) -> None:
        self.max_rpm = max(1, max_requests_per_minute)
        self.max_rpd = max(1, max_requests_per_day)
        self.cooldown_seconds = max(5, cooldown_seconds)

        self._lock = threading.Lock()
        self._minute_hits: deque[float] = deque()
        self._day_hits: deque[float] = deque()
        self._cooldown_until: float = 0.0
        self._disabled_reason: str | None = None
        self._disabled_category: str | None = None

        self._prompt_tokens: int = 0
        self._output_tokens: int = 0
        self._total_tokens: int = 0
        self._provider_errors: int = 0
        self._rate_limit_errors: int = 0
        self._quota_exhaustion_events: int = 0

    def check_and_reserve(self, now: float | None = None) -> QuotaCheckResult:
        """Atomically verify all local limits and reserve one request slot."""
        current = time.monotonic() if now is None else now
        with self._lock:
            if self._disabled_reason is not None:
                return QuotaCheckResult(
                    allowed=False,
                    category=self._disabled_category or "paid_billing_required",
                    reason=self._disabled_reason,
                )

            if current < self._cooldown_until:
                retry_after = max(1, int(self._cooldown_until - current))
                return QuotaCheckResult(
                    allowed=False,
                    category="rate_limit_exhausted",
                    reason="LLM provider is cooling down after a rate-limit response.",
                    retry_after_seconds=retry_after,
                )

            self._prune(current)

            if len(self._day_hits) >= self.max_rpd:
                self._quota_exhaustion_events += 1
                return QuotaCheckResult(
                    allowed=False,
                    category="daily_quota_exhausted",
                    reason=(
                        f"Local conservative daily limit ({self.max_rpd} RPD) reached. "
                        "No paid fallback is enabled."
                    ),
                )

            if len(self._minute_hits) >= self.max_rpm:
                retry_after = max(1, int((self._minute_hits[0] + 60.0) - current))
                return QuotaCheckResult(
                    allowed=False,
                    category="local_quota_exhausted",
                    reason=f"Local RPM limit ({self.max_rpm}/min) reached.",
                    retry_after_seconds=retry_after,
                )

            self._minute_hits.append(current)
            self._day_hits.append(current)
            return QuotaCheckResult(allowed=True)

    def record_usage(self, usage: TokenUsage) -> None:
        """Accumulate API-measured token usage (never invents missing values)."""
        with self._lock:
            if usage.prompt_tokens is not None:
                self._prompt_tokens += usage.prompt_tokens
            if usage.output_tokens is not None:
                self._output_tokens += usage.output_tokens
            if usage.total_tokens is not None:
                self._total_tokens += usage.total_tokens

    def record_error(self, category: str, *, now: float | None = None) -> None:
        """Trigger cooldown or permanent disablement on billing/quota failures."""
        current = time.monotonic() if now is None else now
        with self._lock:
            self._provider_errors += 1
            if category in ("paid_billing_required", "free_tier_unavailable"):
                self._disabled_category = category
                self._disabled_reason = (
                    "Generation disabled because the provider requires paid billing or "
                    "free tier is unavailable. FinNews will not switch to a paid plan."
                )
            elif category in ("rate_limit_exhausted", "token_quota_exhausted"):
                self._rate_limit_errors += 1
                self._cooldown_until = max(self._cooldown_until, current + self.cooldown_seconds)
            elif category == "daily_quota_exhausted":
                self._quota_exhaustion_events += 1
                self._cooldown_until = max(
                    self._cooldown_until, current + min(3600, self.cooldown_seconds * 10)
                )

    def _prune(self, current: float) -> None:
        while self._minute_hits and self._minute_hits[0] <= current - 60.0:
            self._minute_hits.popleft()
        while self._day_hits and self._day_hits[0] <= current - 86400.0:
            self._day_hits.popleft()

    def snapshot(self, now: float | None = None) -> dict[str, object]:
        """Return safe quota status without exposing credentials."""
        current = time.monotonic() if now is None else now
        with self._lock:
            self._prune(current)
            cooldown_remaining = max(0, int(self._cooldown_until - current))
            return {
                "max_requests_per_minute": self.max_rpm,
                "used_requests_last_minute": len(self._minute_hits),
                "max_requests_per_day": self.max_rpd,
                "used_requests_last_day": len(self._day_hits),
                "measured_prompt_tokens": self._prompt_tokens,
                "measured_output_tokens": self._output_tokens,
                "measured_total_tokens": self._total_tokens,
                "provider_errors": self._provider_errors,
                "rate_limit_errors": self._rate_limit_errors,
                "quota_exhaustion_events": self._quota_exhaustion_events,
                "cooldown_remaining_seconds": cooldown_remaining,
                "disabled_category": self._disabled_category,
                "disabled_reason": self._disabled_reason,
                "paid_fallback_enabled": False,
                "estimated_cost_inr": 0,
            }
