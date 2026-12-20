"""Typed cloud LLM exceptions distinguishing billing, quota, free-tier, and HTTP errors."""

from __future__ import annotations

from typing import Literal

LLMErrorCategory = Literal[
    "api_key_missing",
    "paid_billing_required",
    "free_tier_unavailable",
    "model_unavailable",
    "rate_limit_exhausted",
    "daily_quota_exhausted",
    "token_quota_exhausted",
    "upstream_error",
    "invalid_request",
    "invalid_output",
    "timeout",
    "local_quota_exhausted",
]


class LLMError(Exception):
    """Base error raised by cloud LLM providers with an explicit failure category."""

    def __init__(
        self,
        message: str,
        *,
        category: LLMErrorCategory = "upstream_error",
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.category: LLMErrorCategory = category
        self.status_code = status_code
        self.retryable = retryable


class LLMConfigError(LLMError):
    """Raised when API key or required configuration is missing or invalid."""

    def __init__(self, message: str, *, category: LLMErrorCategory = "api_key_missing") -> None:
        super().__init__(message, category=category, retryable=False)


class LLMBillingRequiredError(LLMError):
    """Raised when a provider requires paid billing activation (strictly prohibited)."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message, category="paid_billing_required", status_code=403, retryable=False
        )


class LLMQuotaError(LLMError):
    """Raised when RPM, RPD, TPM, or free-tier quota limits are reached."""

    def __init__(
        self,
        message: str,
        *,
        category: LLMErrorCategory = "rate_limit_exhausted",
        status_code: int | None = 429,
        retryable: bool = False,
    ) -> None:
        super().__init__(message, category=category, status_code=status_code, retryable=retryable)


class LLMInvalidOutputError(LLMError):
    """Raised when structured output fails JSON decoding or Pydantic validation."""

    def __init__(self, message: str) -> None:
        super().__init__(message, category="invalid_output", retryable=False)
