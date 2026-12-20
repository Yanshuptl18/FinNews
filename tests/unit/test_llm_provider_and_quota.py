"""Unit tests for GeminiLLMProvider error classification, retries, and QuotaManager."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.llm.exceptions import (
    LLMBillingRequiredError,
    LLMConfigError,
    LLMError,
    LLMInvalidOutputError,
    LLMQuotaError,
)
from app.llm.gemini import GeminiLLMProvider, classify_gemini_error
from app.llm.models import LLMGenerationRequest, ModelStructuredAnswer, TokenUsage
from app.llm.quota.manager import QuotaManager


def _valid_answer_json() -> str:
    return json.dumps(
        {
            "answer": "Acme reported $10 billion revenue in Q3 2026.",
            "executive_summary": "Acme delivered Q3 2026 revenue of $10 billion.",
            "key_findings": [
                {
                    "claim_id": "c-1",
                    "claim_text": "Acme reported Q3 2026 revenue of $10 billion.",
                    "claim_type": "verified_evidence",
                    "evidence_ids": ["ev-1"],
                }
            ],
            "company_analysis": ["Acme showed steady revenue."],
            "event_analysis": ["Quarterly filing submitted."],
            "financial_metrics": [
                {
                    "metric_name": "Revenue",
                    "value": "10 billion",
                    "currency": "USD",
                    "unit": "billion",
                    "reporting_period": "Q3 2026",
                    "evidence_ids": ["ev-1"],
                }
            ],
            "risks": [],
            "opportunities": [],
            "contradictions_summary": [],
            "limitations": [],
        }
    )


def test_classify_gemini_error_distinguishes_all_free_tier_failures() -> None:
    assert (
        classify_gemini_error(403, "Enable billing to use this model").category
        == "paid_billing_required"
    )
    assert (
        classify_gemini_error(403, "Free tier is not available in your country").category
        == "free_tier_unavailable"
    )
    assert classify_gemini_error(401, "API key not valid").category == "invalid_request"
    assert classify_gemini_error(404, "Model not found").category == "model_unavailable"
    assert (
        classify_gemini_error(429, "Quota exceeded per day (RPD)").category
        == "daily_quota_exhausted"
    )
    assert (
        classify_gemini_error(429, "Tokens per minute (TPM) exceeded").category
        == "token_quota_exhausted"
    )
    assert classify_gemini_error(429, "Too many requests").category == "rate_limit_exhausted"
    assert classify_gemini_error(400, "Bad payload").category == "invalid_request"
    assert classify_gemini_error(503, "Service unavailable").category == "upstream_error"


def test_gemini_provider_missing_key_and_valid_structured_response() -> None:
    async def run() -> None:
        missing = GeminiLLMProvider(api_key="", model="gemini-3.5-flash-lite")
        ok, reason = missing.is_configured()
        assert ok is False
        assert "GEMINI_API_KEY" in (reason or "")
        with pytest.raises(LLMConfigError):
            await missing.generate(LLMGenerationRequest(system_instruction="sys", user_prompt="hi"))
        await missing.aclose()

        seen_headers: dict[str, str] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal seen_headers
            seen_headers = dict(request.headers)
            assert "key=" not in str(request.url)
            if ":countTokens" in str(request.url):
                return httpx.Response(200, json={"totalTokens": 42})
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {"parts": [{"text": _valid_answer_json()}]},
                            "finishReason": "STOP",
                        }
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 120,
                        "candidatesTokenCount": 80,
                        "totalTokenCount": 200,
                    },
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = GeminiLLMProvider(
                api_key="unit-test-key",
                model="gemini-3.5-flash-lite",
                async_client=client,
            )
            tokens = await provider.count_tokens("hello", system_instruction="rules")
            assert tokens == 42

            parsed, resp = await provider.generate_structured(
                LLMGenerationRequest(
                    system_instruction="rules",
                    user_prompt="question",
                    response_schema={"type": "OBJECT"},
                ),
                ModelStructuredAnswer,
            )
            assert seen_headers.get("x-goog-api-key") == "unit-test-key"
            assert parsed.key_findings[0].evidence_ids == ["ev-1"]
            assert resp.usage.total_tokens == 200

    asyncio.run(run())


def test_gemini_provider_handles_billing_429_timeout_truncation_and_bad_json() -> None:
    async def run() -> None:
        def billing_handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(403, text="Payment required: enable billing")

        async with httpx.AsyncClient(transport=httpx.MockTransport(billing_handler)) as client:
            p = GeminiLLMProvider(api_key="k", max_retries=2, async_client=client)
            with pytest.raises(LLMBillingRequiredError):
                await p.generate(LLMGenerationRequest(system_instruction="s", user_prompt="u"))

        attempts = 0

        def rpd_handler(_request: httpx.Request) -> httpx.Response:
            nonlocal attempts
            attempts += 1
            return httpx.Response(429, text="Daily quota exceeded per day")

        async with httpx.AsyncClient(transport=httpx.MockTransport(rpd_handler)) as client:
            p = GeminiLLMProvider(api_key="k", max_retries=3, async_client=client)
            with pytest.raises(LLMQuotaError) as exc_info:
                await p.generate(LLMGenerationRequest(system_instruction="s", user_prompt="u"))
            assert exc_info.value.category == "daily_quota_exhausted"
        # Non-retryable daily quota must NOT retry!
        assert attempts == 1

        def timeout_handler(_request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timeout")

        async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as client:
            p = GeminiLLMProvider(
                api_key="k", max_retries=1, backoff_base_seconds=0.0, async_client=client
            )
            with pytest.raises(LLMError) as err_t:
                await p.generate(LLMGenerationRequest(system_instruction="s", user_prompt="u"))
            assert err_t.value.category == "timeout"

        def trunc_handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {"parts": [{"text": '{"answer": "cut'}]},
                            "finishReason": "MAX_TOKENS",
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(trunc_handler)) as client:
            p = GeminiLLMProvider(api_key="k", async_client=client)
            with pytest.raises(LLMInvalidOutputError):
                await p.generate_structured(
                    LLMGenerationRequest(system_instruction="s", user_prompt="u"),
                    ModelStructuredAnswer,
                )

    asyncio.run(run())


def test_quota_manager_rpm_rpd_cooldown_and_billing_disable() -> None:
    qm = QuotaManager(max_requests_per_minute=2, max_requests_per_day=3, cooldown_seconds=30)

    assert qm.check_and_reserve(now=0.0).allowed is True
    assert qm.check_and_reserve(now=10.0).allowed is True
    rpm_block = qm.check_and_reserve(now=20.0)
    assert rpm_block.allowed is False
    assert rpm_block.category == "local_quota_exhausted"

    # After 60s window passes, 3rd daily slot allowed; 4th hits RPD limit.
    assert qm.check_and_reserve(now=61.0).allowed is True
    rpd_block = qm.check_and_reserve(now=122.0)
    assert rpd_block.allowed is False
    assert rpd_block.category == "daily_quota_exhausted"

    qm.record_usage(TokenUsage(prompt_tokens=100, output_tokens=50, total_tokens=150))
    qm.record_error("rate_limit_exhausted", now=200.0)
    cool = qm.check_and_reserve(now=210.0)
    assert cool.allowed is False
    assert cool.category == "rate_limit_exhausted"

    # Billing required permanently disables provider generation.
    qm.record_error("paid_billing_required", now=300.0)
    disabled = qm.check_and_reserve(now=5000.0)
    assert disabled.allowed is False
    assert disabled.category == "paid_billing_required"
    snap = qm.snapshot(now=5000.0)
    assert snap["paid_fallback_enabled"] is False
    assert snap["measured_total_tokens"] == 150
