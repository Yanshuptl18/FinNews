"""Abstract interface for cloud-only LLM generation providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel

from app.llm.models import LLMGenerationRequest, LLMGenerationResponse

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class BaseLLMProvider(ABC):
    """Replaceable contract keeping generation independent from embeddings."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifier of the cloud provider (e.g., 'gemini')."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Configured model identifier (e.g., 'gemini-3.5-flash-lite')."""

    def is_configured(self) -> tuple[bool, str | None]:
        """Return (configured, reason_if_unavailable)."""
        return True, None

    @abstractmethod
    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        """Execute a raw text generation request."""

    @abstractmethod
    async def generate_structured(
        self,
        request: LLMGenerationRequest,
        output_model: type[SchemaT],
    ) -> tuple[SchemaT, LLMGenerationResponse]:
        """Generate structured JSON and independently validate it with Pydantic."""

    async def count_tokens(self, text: str, *, system_instruction: str = "") -> int | None:
        """Return exact token count when supported by the provider, else None."""
        return None

    def health_check(self) -> tuple[bool, str]:
        """Non-billing readiness check without consuming generation quota."""
        configured, reason = self.is_configured()
        if not configured:
            return False, reason or f"{self.provider_name} is not configured."
        return True, f"Configured ({self.provider_name}/{self.model_name})."

    async def aclose(self) -> None:
        """Release underlying async HTTP client resources."""
        return None
