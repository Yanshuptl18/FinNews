"""Safe readiness reporting for cloud LLM integration (zero secret exposure)."""

from __future__ import annotations

from app.llm.base import BaseLLMProvider
from app.llm.quota.manager import QuotaManager

LLM_MODEL_VERIFICATION_DATE = "2026-12-20"


def build_llm_health_snapshot(
    provider: BaseLLMProvider,
    quota_manager: QuotaManager,
) -> dict[str, object]:
    """Return non-sensitive LLM configuration and cost-protection status."""
    configured, detail = provider.is_configured()
    quota_snap = quota_manager.snapshot()
    disabled_reason = quota_snap.get("disabled_reason")
    return {
        "provider": provider.provider_name,
        "model": provider.model_name,
        "model_verified_on": LLM_MODEL_VERIFICATION_DATE,
        "configured": configured,
        "available": configured and disabled_reason is None,
        "status_detail": disabled_reason or detail,
        "paid_fallback_enabled": False,
        "local_llm_enabled": False,
        "provider_context_caching_enabled": False,
    }
