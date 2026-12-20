"""Typed exceptions for cloud embedding providers."""


class EmbeddingError(Exception):
    """Base error raised by embedding providers."""


class EmbeddingConfigError(EmbeddingError):
    """Raised when required embedding API credentials or settings are missing."""


class EmbeddingQuotaError(EmbeddingError):
    """Raised when a free-tier embedding API returns HTTP 429 or quota exhaustion."""


class EmbeddingResponseError(EmbeddingError):
    """Raised when an embedding API returns an invalid status, payload, or vector."""
