"""Factory creating configured cloud LLM providers (strictly no Ollama)."""

from app.core.config import Settings
from app.llm.base import BaseLLMProvider
from app.llm.exceptions import LLMConfigError
from app.llm.gemini import GeminiLLMProvider


def build_llm_provider(settings: Settings) -> BaseLLMProvider:
    """Instantiate the configured cloud generation provider from typed settings."""
    provider = settings.llm_provider.strip().lower()
    if provider == "gemini":
        return GeminiLLMProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_generation_model,
            timeout_seconds=settings.llm_request_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
    raise LLMConfigError(
        f"Unsupported cloud LLM provider '{provider}'.",
        category="invalid_request",
    )
