"""Factory creating configured cloud embedding providers without hard coupling."""

from app.core.config import Settings
from app.knowledge.embeddings.base import BaseEmbeddingProvider
from app.knowledge.embeddings.exceptions import EmbeddingConfigError
from app.knowledge.embeddings.gemini_provider import GeminiEmbeddingProvider


def build_embedding_provider(settings: Settings) -> BaseEmbeddingProvider:
    """Instantiate the configured embedding provider from typed settings."""
    provider = settings.embedding_provider.strip().lower()
    if provider == "gemini":
        return GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key,
            model=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
            batch_size=settings.embedding_batch_size,
            max_retries=settings.embedding_max_retries,
            timeout_seconds=settings.embedding_timeout_seconds,
            requests_per_second=settings.embedding_requests_per_second,
        )
    raise EmbeddingConfigError(f"Unsupported embedding provider '{provider}'.")
