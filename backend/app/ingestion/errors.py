"""Typed exceptions for ingestion providers and orchestration."""


class ProviderError(Exception):
    """Base error raised by an external data provider connector."""


class ProviderConfigError(ProviderError):
    """Raised when required provider credentials or configuration are missing."""


class ProviderRateLimitError(ProviderError):
    """Raised when a provider rejects a request due to rate limiting (HTTP 429)."""


class ProviderResponseError(ProviderError):
    """Raised when a provider returns an unexpected HTTP status or malformed payload."""
