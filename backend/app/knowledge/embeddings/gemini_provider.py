"""Google Gemini REST embedding provider (`gemini-embedding-001` via AI Studio).

Verified API details:
- Endpoint: POST https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents
- Auth header: `x-goog-api-key` (never passed in URL query string or logged).
- Output dimensionality: `outputDimensionality` supports 768 / 1536 / 3072 via MRL.
- Max input length: 2,048 tokens per request text.
- Free tier: $0 via Google AI Studio (strict RPM/TPM limits; not guaranteed permanent).
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.ingestion.http import IntervalRateLimiter
from app.knowledge.embeddings.base import BaseEmbeddingProvider, validate_embedding_vector
from app.knowledge.embeddings.exceptions import (
    EmbeddingConfigError,
    EmbeddingQuotaError,
    EmbeddingResponseError,
)

logger = logging.getLogger(__name__)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class GeminiEmbeddingProvider(BaseEmbeddingProvider):
    """Cloud embedding client for Google's Gemini embedding REST API."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-embedding-001",
        dimensions: int = 768,
        batch_size: int = 16,
        max_retries: int = 3,
        timeout_seconds: float = 30.0,
        requests_per_second: float = 1.0,
        backoff_base_seconds: float = 0.75,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._model = model.strip()
        self._dimensions = dimensions
        self._batch_size = max(1, min(batch_size, 100))
        self._max_retries = max_retries
        self._backoff_base = backoff_base_seconds
        self._rate_limiter = IntervalRateLimiter(requests_per_second)
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            timeout=httpx.Timeout(timeout_seconds, connect=min(timeout_seconds, 10.0)),
            follow_redirects=False,
        )

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def is_configured(self) -> tuple[bool, str | None]:
        if not self._api_key:
            return (
                False,
                "GEMINI_API_KEY is not configured. Obtain a free key from Google AI Studio "
                "to enable dense embeddings and semantic retrieval.",
            )
        if not self._model:
            return False, "EMBEDDING_MODEL is not configured."
        return True, None

    def embed_text(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        configured, reason = self.is_configured()
        if not configured:
            raise EmbeddingConfigError(reason or "Gemini embedding provider is not configured.")
        if not texts:
            return []

        all_vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            all_vectors.extend(self._request_batch(batch))
        return all_vectors

    def _request_batch(self, texts: list[str]) -> list[list[float]]:
        model_resource = (
            self._model if self._model.startswith("models/") else f"models/{self._model}"
        )
        url = f"{GEMINI_API_BASE}/{model_resource}:batchEmbedContents"
        payload: dict[str, Any] = {
            "requests": [
                {
                    "model": model_resource,
                    "content": {"parts": [{"text": text}]},
                    "outputDimensionality": self._dimensions,
                }
                for text in texts
            ]
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            self._rate_limiter.wait()
            try:
                response = self._client.post(url, json=payload, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt >= self._max_retries:
                    raise EmbeddingResponseError(
                        f"Gemini embedding request failed: {type(exc).__name__}"
                    ) from exc
                self._sleep_backoff(attempt)
                continue

            if response.status_code in RETRYABLE_STATUS_CODES:
                if attempt >= self._max_retries:
                    if response.status_code == 429:
                        raise EmbeddingQuotaError(
                            "Gemini embedding free-tier quota or rate limit exceeded (HTTP 429). "
                            "No paid fallback is enabled."
                        )
                    raise EmbeddingResponseError(
                        f"Gemini embedding API returned HTTP {response.status_code}."
                    )
                retry_after = self._parse_retry_after(response.headers.get("retry-after"))
                delay = (
                    min(retry_after, 30.0) if retry_after is not None else self._backoff(attempt)
                )
                time.sleep(delay)
                continue

            if response.status_code >= 400:
                raise EmbeddingResponseError(
                    f"Gemini embedding API returned HTTP {response.status_code}."
                )

            try:
                data = response.json()
            except ValueError as exc:
                raise EmbeddingResponseError(
                    "Gemini embedding API returned invalid JSON."
                ) from exc

            raw_embeddings = data.get("embeddings") if isinstance(data, dict) else None
            if not isinstance(raw_embeddings, list) or len(raw_embeddings) != len(texts):
                raise EmbeddingResponseError(
                    "Gemini embedding API returned an unexpected number of embeddings."
                )

            vectors: list[list[float]] = []
            for item in raw_embeddings:
                if not isinstance(item, dict) or not isinstance(item.get("values"), list):
                    raise EmbeddingResponseError("Gemini embedding entry missing 'values' list.")
                vectors.append(
                    validate_embedding_vector(
                        item["values"],
                        expected_dimensions=self._dimensions,
                        normalize_l2=True,
                    )
                )
            return vectors

        err_name = type(last_error).__name__ if last_error else "unknown"
        raise EmbeddingResponseError(f"Gemini embedding request failed: {err_name}")

    def _backoff(self, attempt: int) -> float:
        return float(min(self._backoff_base * (2**attempt), 15.0))

    def _sleep_backoff(self, attempt: int) -> None:
        delay = self._backoff(attempt)
        logger.debug("Gemini embeddings retrying in %.2fs (attempt %d)", delay, attempt + 1)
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
        if self._owns_client:
            self._client.close()
