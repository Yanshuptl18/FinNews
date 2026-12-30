"""Google Gemini Developer API async REST provider (free-tier safe, no billing fallback).

Verified on 2026-12-20 against Google AI Studio REST docs:
- Recommended default stable free-tier text model: `gemini-3.5-flash-lite`
  (Note: `gemini-2.5-flash` began automatic rerouting on Dec 1, 2026.)
- Optional free-tier alternative: `gemini-3.8-flash`
- Endpoint: POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent
- Token count endpoint (free, no RPM/TPM/RPD consumed): .../{model}:countTokens
- Auth header: `x-goog-api-key` (never passed in URL query strings or logs).
- Provider-side Context Caching is Paid-Tier ONLY and is intentionally NOT used.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.llm.base import BaseLLMProvider
from app.llm.exceptions import (
    LLMBillingRequiredError,
    LLMConfigError,
    LLMError,
    LLMInvalidOutputError,
    LLMQuotaError,
)
from app.llm.models import LLMGenerationRequest, LLMGenerationResponse, TokenUsage

logger = logging.getLogger(__name__)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
SchemaT = TypeVar("SchemaT", bound=BaseModel)


def classify_gemini_error(status_code: int, body_text: str) -> LLMError:
    """Map Gemini HTTP error codes and messages into strict cost-safe error categories."""
    lower = body_text.lower()

    # Check HTTP 429 BEFORE substring matching "billing", because Google's standard
    # free-tier 429 quota boilerplate includes "plan and billing details".
    if status_code == 429:
        if "per day" in lower or "daily" in lower or "rpd" in lower:
            return LLMQuotaError(
                "Gemini daily free-tier request quota exhausted. No paid fallback enabled.",
                category="daily_quota_exhausted",
                status_code=429,
                retryable=False,
            )
        if "token" in lower or "tpm" in lower:
            return LLMQuotaError(
                "Gemini free-tier token quota exhausted. No paid fallback enabled.",
                category="token_quota_exhausted",
                status_code=429,
                retryable=False,
            )
        return LLMQuotaError(
            "Gemini free-tier rate limit reached (HTTP 429). No paid fallback enabled.",
            category="rate_limit_exhausted",
            status_code=429,
            retryable=True,
        )

    if status_code == 402 or any(
        phrase in lower for phrase in ("payment required", "enable billing", "paid tier required")
    ):
        return LLMBillingRequiredError(
            "Gemini reported that paid billing is required for this model/project. "
            "FinNews strictly refuses paid billing and has disabled generation."
        )

    if status_code in (401, 403):
        if "free tier" in lower or "free_tier" in lower or "not available in your country" in lower:
            return LLMError(
                "Gemini free tier is unavailable for this project or region.",
                category="free_tier_unavailable",
                status_code=status_code,
                retryable=False,
            )
        return LLMConfigError(
            "Gemini authentication failed (invalid or unauthorized API key).",
            category="invalid_request",
        )

    if status_code == 404:
        return LLMError(
            "Configured Gemini model is unavailable or not found.",
            category="model_unavailable",
            status_code=404,
            retryable=False,
        )

    if status_code == 400:
        return LLMError(
            "Gemini rejected the request as invalid.",
            category="invalid_request",
            status_code=400,
            retryable=False,
        )

    if status_code >= 500:
        return LLMError(
            f"Gemini upstream service error (HTTP {status_code}).",
            category="upstream_error",
            status_code=status_code,
            retryable=True,
        )

    return LLMError(
        f"Unexpected Gemini API response (HTTP {status_code}).",
        category="upstream_error",
        status_code=status_code,
        retryable=False,
    )


class GeminiLLMProvider(BaseLLMProvider):
    """Async REST client for Google Gemini Developer API free tier."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        backoff_base_seconds: float = 0.75,
        async_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._model = model.strip()
        self._max_retries = max_retries
        self._backoff_base = backoff_base_seconds
        self._owns_client = async_client is None
        self._client = async_client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=min(timeout_seconds, 10.0)),
            follow_redirects=False,
        )

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    def is_configured(self) -> tuple[bool, str | None]:
        if not self._api_key:
            return (
                False,
                "GEMINI_API_KEY is not configured. Add an eligible free-tier Google AI Studio "
                "key to enable grounded cloud answer generation.",
            )
        if not self._model:
            return False, "GEMINI_GENERATION_MODEL is not configured."
        return True, None

    def _model_resource(self) -> str:
        return self._model if self._model.startswith("models/") else f"models/{self._model}"

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        configured, reason = self.is_configured()
        if not configured:
            raise LLMConfigError(reason or "Gemini API key is missing.", category="api_key_missing")

        url = f"{GEMINI_API_BASE}/{self._model_resource()}:generateContent"
        generation_config: dict[str, Any] = {
            "temperature": request.temperature,
            "maxOutputTokens": request.max_output_tokens,
        }
        if request.response_schema is not None:
            generation_config["responseMimeType"] = "application/json"
            generation_config["responseSchema"] = request.response_schema

        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": request.system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": request.user_prompt}]}],
            "generationConfig": generation_config,
        }

        last_error: LLMError | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.post(url, json=payload, headers=self._headers())
            except httpx.TimeoutException as exc:
                last_error = LLMError(
                    "Gemini request timed out.",
                    category="timeout",
                    retryable=True,
                )
                if attempt >= self._max_retries:
                    raise last_error from exc
                await asyncio.sleep(self._backoff(attempt))
                continue
            except httpx.TransportError as exc:
                last_error = LLMError(
                    f"Gemini network error: {type(exc).__name__}.",
                    category="upstream_error",
                    retryable=True,
                )
                if attempt >= self._max_retries:
                    raise last_error from exc
                await asyncio.sleep(self._backoff(attempt))
                continue

            if response.status_code >= 400:
                err = classify_gemini_error(response.status_code, response.text)
                if not err.retryable or attempt >= self._max_retries:
                    raise err
                last_error = err
                retry_after = self._parse_retry_after(response.headers.get("retry-after"))
                await asyncio.sleep(
                    min(retry_after, 15.0) if retry_after is not None else self._backoff(attempt)
                )
                continue

            return self._parse_generate_response(response)

        raise last_error or LLMError("Gemini generation failed after bounded retries.")

    def _parse_generate_response(self, response: httpx.Response) -> LLMGenerationResponse:
        try:
            data = response.json()
        except ValueError as exc:
            raise LLMInvalidOutputError("Gemini returned non-JSON HTTP response.") from exc

        candidates = data.get("candidates") if isinstance(data, dict) else None
        if not isinstance(candidates, list) or not candidates:
            raise LLMInvalidOutputError("Gemini response contained no candidates.")

        first = candidates[0] if isinstance(candidates[0], dict) else {}
        finish_reason = str(first.get("finishReason")) if first.get("finishReason") else None
        raw_content = first.get("content")
        content: dict[str, Any] = raw_content if isinstance(raw_content, dict) else {}
        raw_parts = content.get("parts")
        parts: list[Any] = raw_parts if isinstance(raw_parts, list) else []
        text = "".join(
            str(part.get("text", "")) for part in parts if isinstance(part, dict)
        ).strip()
        if not text:
            raise LLMInvalidOutputError("Gemini returned empty generated text.")

        usage_raw = data.get("usageMetadata") if isinstance(data.get("usageMetadata"), dict) else {}
        usage = TokenUsage(
            prompt_tokens=self._opt_int(usage_raw.get("promptTokenCount")),
            output_tokens=self._opt_int(usage_raw.get("candidatesTokenCount")),
            total_tokens=self._opt_int(usage_raw.get("totalTokenCount")),
        )
        truncated = finish_reason == "MAX_TOKENS"
        return LLMGenerationResponse(
            text=text,
            provider_name=self.provider_name,
            model_name=self.model_name,
            finish_reason=finish_reason,
            usage=usage,
            truncated=truncated,
        )

    async def generate_structured(
        self,
        request: LLMGenerationRequest,
        output_model: type[SchemaT],
    ) -> tuple[SchemaT, LLMGenerationResponse]:
        raw = await self.generate(request)
        if raw.truncated:
            raise LLMInvalidOutputError("Gemini structured output was truncated (MAX_TOKENS).")
        try:
            parsed_json = json.loads(raw.text)
        except ValueError as exc:
            raise LLMInvalidOutputError("Gemini structured output was invalid JSON.") from exc
        try:
            validated = output_model.model_validate(parsed_json)
        except ValidationError as exc:
            raise LLMInvalidOutputError(
                f"Gemini structured output failed schema validation: {exc.error_count()} error(s)."
            ) from exc
        return validated, raw

    async def count_tokens(self, text: str, *, system_instruction: str = "") -> int | None:
        configured, _reason = self.is_configured()
        if not configured:
            return None
        url = f"{GEMINI_API_BASE}/{self._model_resource()}:countTokens"
        body: dict[str, Any] = {
            "generateContentRequest": {
                "model": self._model_resource(),
                "contents": [{"role": "user", "parts": [{"text": text}]}],
            }
        }
        if system_instruction:
            body["generateContentRequest"]["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }
        try:
            response = await self._client.post(url, json=body, headers=self._headers())
            if response.status_code != 200:
                return None
            data = response.json()
            return self._opt_int(data.get("totalTokens")) if isinstance(data, dict) else None
        except Exception:
            return None

    def _backoff(self, attempt: int) -> float:
        return float(min(self._backoff_base * (2**attempt), 10.0))

    @staticmethod
    def _parse_retry_after(value: str | None) -> float | None:
        if not value:
            return None
        try:
            parsed = float(value.strip())
            return parsed if parsed >= 0 else None
        except ValueError:
            return None

    @staticmethod
    def _opt_int(value: Any) -> int | None:
        if isinstance(value, bool) or value is None:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
