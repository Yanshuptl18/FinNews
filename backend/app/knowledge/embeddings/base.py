"""Abstract embedding provider interface and vector validation utilities."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections.abc import Sequence

from app.knowledge.embeddings.exceptions import EmbeddingResponseError


def validate_embedding_vector(
    vector: Sequence[float],
    *,
    expected_dimensions: int,
    normalize_l2: bool = True,
) -> list[float]:
    """Validate dimension, finiteness, and optionally L2-normalize (for MRL truncation)."""
    if len(vector) != expected_dimensions:
        raise EmbeddingResponseError(
            f"Embedding dimension mismatch: expected {expected_dimensions}, got {len(vector)}."
        )

    cleaned: list[float] = []
    norm_sq = 0.0
    for val in vector:
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise EmbeddingResponseError("Embedding contains non-numeric element.")
        fval = float(val)
        if not math.isfinite(fval):
            raise EmbeddingResponseError("Embedding contains NaN or infinite value.")
        cleaned.append(fval)
        norm_sq += fval * fval

    if norm_sq == 0.0:
        raise EmbeddingResponseError("Embedding vector has zero magnitude.")

    if normalize_l2:
        norm = math.sqrt(norm_sq)
        cleaned = [x / norm for x in cleaned]

    return cleaned


class BaseEmbeddingProvider(ABC):
    """Replaceable contract for cloud embedding APIs (independent of Phase 6 LLM)."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return the remote embedding model identifier."""

    @property
    @abstractmethod
    def dimensions(self) -> int:
        """Return the validated output vector dimensionality."""

    def is_configured(self) -> tuple[bool, str | None]:
        """Return (configured, reason_if_missing)."""
        return True, None

    @abstractmethod
    def embed_text(self, text: str) -> list[float]:
        """Embed a single text string and return a validated vector."""

    @abstractmethod
    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed a bounded batch of texts in order."""

    def health_check(self) -> tuple[bool, str]:
        """Check configuration readiness without consuming API quota."""
        configured, reason = self.is_configured()
        if not configured:
            return False, reason or "Embedding provider is not configured."
        return True, f"Configured ({self.model_name}, {self.dimensions} dims)."

    def close(self) -> None:
        """Release underlying HTTP resources."""
        return None
