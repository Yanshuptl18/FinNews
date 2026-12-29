"""Phase 17 unit tests for Gemini free-tier sentiment benchmark harness (zero live API calls)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest

EVAL_DIR = Path(__file__).resolve().parents[2] / "backend" / "evaluation" / "sentiment"
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

import gemini_benchmark as gb  # noqa: E402


def _ok_body(
    sentiment: str = "negative",
    evidence: str = "charged in fraud scheme",
    rationale: str = "Regulatory enforcement action.",
    prompt_tok: int = 120,
    out_tok: int = 35,
) -> dict[str, object]:
    return {
        "modelVersion": "gemini-3.5-flash-lite",
        "usageMetadata": {
            "promptTokenCount": prompt_tok,
            "candidatesTokenCount": out_tok,
            "totalTokenCount": prompt_tok + out_tok,
        },
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "sentiment": sentiment,
                                    "evidence_phrase": evidence,
                                    "rationale": rationale,
                                }
                            )
                        }
                    ]
                },
            }
        ],
    }


def test_parse_structured_sentiment_strict_validation() -> None:
    ok = gb.parse_structured_sentiment(
        json.dumps(
            {
                "sentiment": "Positive",
                "evidence_phrase": "revenue rose 18%",
                "rationale": "Strong revenue expansion.",
            }
        )
    )
    assert ok["sentiment"] == "positive"

    with pytest.raises(gb.GeminiBenchmarkError) as ei:
        gb.parse_structured_sentiment("")
    assert ei.value.category == "empty_response"

    with pytest.raises(gb.GeminiBenchmarkError) as ei2:
        gb.parse_structured_sentiment("{broken-json")
    assert ei2.value.category == "malformed_json"

    with pytest.raises(gb.GeminiBenchmarkError) as ei3:
        gb.parse_structured_sentiment(json.dumps({"sentiment": "bullish"}))
    assert ei3.value.category == "invalid_sentiment"


def test_missing_api_key_stops_without_network_call(tmp_path: Path) -> None:
    with pytest.raises(gb.GeminiBenchmarkError) as ei:
        gb.call_gemini_generate(
            client=httpx.Client(),
            api_key="",
            model_id="gemini-3.5-flash-lite",
            text="Apple reports record revenue.",
        )
    assert ei.value.category == "blocked_no_api_key"


def test_header_auth_and_no_api_key_leakage() -> None:
    secret_placeholder = "TEST-KEY-NEVER-LEAK-XYZ"
    captured_headers: dict[str, str] = {}
    captured_url: str = ""

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal captured_url
        captured_url = str(req.url)
        captured_headers.update(dict(req.headers))
        return httpx.Response(200, json=_ok_body("positive"))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        res = gb.call_gemini_generate(
            client=client,
            api_key=secret_placeholder,
            model_id="gemini-3.5-flash-lite",
            text="Earnings beat expectations.",
            max_retries=0,
        )
    assert res["sentiment"] == "positive"
    assert captured_headers.get("x-goog-api-key") == secret_placeholder
    assert secret_placeholder not in captured_url
    assert secret_placeholder not in json.dumps(res)


@pytest.mark.parametrize(
    ("status_code", "body", "expected_cat"),
    [
        (404, "model not found", "blocked_unavailable"),
        (403, "API key forbidden", "permission_denied"),
        (
            429,
            "Quota exceeded per day (RPD). Check your plan and billing details.",
            "daily_quota_exhausted",
        ),
        (429, "Rate limit exceeded. Check your plan and billing details.", "rate_limit_429"),
        (402, "Please enable billing / paid tier required", "billing_required"),
        (503, "Upstream unavailable", "upstream_error"),
    ],
)
def test_http_error_classification_no_paid_fallback(
    status_code: int, body: str, expected_cat: str
) -> None:
    err = gb.classify_http_error(status_code, body, api_key="SECRET-123")
    assert err.category == expected_cat
    assert "SECRET-123" not in str(err)


def test_timeout_and_empty_candidates_handled() -> None:
    def timeout_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    with (
        httpx.Client(transport=httpx.MockTransport(timeout_handler)) as client,
        pytest.raises(gb.GeminiBenchmarkError) as ei,
    ):
        gb.call_gemini_generate(
            client=client,
            api_key="dummy",
            model_id="gemini-3.5-flash-lite",
            text="Test text",
            max_retries=0,
        )
    assert ei.value.category == "timeout"

    def empty_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"candidates": []})

    with (
        httpx.Client(transport=httpx.MockTransport(empty_handler)) as client,
        pytest.raises(gb.GeminiBenchmarkError) as ei2,
    ):
        gb.call_gemini_generate(
            client=client,
            api_key="dummy",
            model_id="gemini-3.5-flash-lite",
            text="Test text",
            max_retries=0,
        )
    assert ei2.value.category == "empty_response"


def test_checkpoint_recovery_prevents_duplicate_api_calls(tmp_path: Path) -> None:
    cp_path = tmp_path / "cp.json"
    rows = [
        {"sample_id": "tfns-0001", "text": "Row 1 positive", "label": "positive"},
        {"sample_id": "tfns-0002", "text": "Row 2 negative", "label": "negative"},
        {"sample_id": "tfns-0003", "text": "Row 3 neutral", "label": "neutral"},
    ]
    calls = 0

    def handler_partial(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 2:
            return httpx.Response(429, text="Daily RPD quota exhausted")
        return httpx.Response(200, json=_ok_body("positive"))

    cp = gb.load_checkpoint(cp_path)
    with httpx.Client(transport=httpx.MockTransport(handler_partial)) as client:
        state1 = gb.run_model_stage(
            model_id="gemini-3.5-flash-lite",
            rows=rows,
            api_key="dummy-key",
            checkpoint=cp,
            checkpoint_path=cp_path,
            client=client,
            pacing_seconds=0.0,
            max_retries=0,
        )
    assert state1["status"] == "daily_quota_exhausted"
    assert len(state1["predictions"]) == 1
    assert "tfns-0001" in state1["predictions"]

    # Resume from saved checkpoint: tfns-0001 MUST NOT be called a second time.
    resumed_calls = 0

    def handler_resume(_req: httpx.Request) -> httpx.Response:
        nonlocal resumed_calls
        resumed_calls += 1
        return httpx.Response(200, json=_ok_body("negative"))

    cp2 = gb.load_checkpoint(cp_path)
    cp2["models"]["gemini-3.5-flash-lite"]["status"] = "in_progress"
    with httpx.Client(transport=httpx.MockTransport(handler_resume)) as client:
        state2 = gb.run_model_stage(
            model_id="gemini-3.5-flash-lite",
            rows=rows,
            api_key="dummy-key",
            checkpoint=cp2,
            checkpoint_path=cp_path,
            client=client,
            pacing_seconds=0.0,
            max_retries=0,
        )
    assert state2["status"] == "completed"
    assert resumed_calls == 2
    assert len(state2["predictions"]) == 3
    assert state2["predictions"]["tfns-0001"]["model_id"] == "gemini-3.5-flash-lite"


def test_gemini_summary_marks_probability_metrics_na() -> None:
    rows = [
        {"sample_id": "s1", "label": "positive"},
        {"sample_id": "s2", "label": "negative"},
        {"sample_id": "s3", "label": "neutral"},
    ]
    m_state = {
        "status": "completed",
        "blocked_reason": None,
        "predictions": {
            "s1": {"sentiment": "positive", "latency_ms": 400.0},
            "s2": {"sentiment": "negative", "latency_ms": 500.0},
            "s3": {"sentiment": "neutral", "latency_ms": 450.0},
        },
        "stats": {"prompt_tokens_observed": 300, "output_tokens_observed": 90},
    }
    summary = gb.compute_gemini_model_summary(
        model_id="gemini-3.5-flash-lite",
        m_state=m_state,
        full_rows=rows,
        test_ids={"s3"},
    )
    assert summary["metrics"]["macro_f1"] == 1.0
    assert summary["metrics"]["roc_auc_ovr"] is None
    assert summary["metrics"]["log_loss"] is None
    assert summary["metrics"]["brier_score"] is None
    assert summary["metrics"]["ece"] is None
    assert summary["actual_cost_inr"] == 0


def test_thinking_config_and_truncated_max_tokens_detection() -> None:
    captured_payload: dict[str, object] = {}

    def handler_truncated(req: httpx.Request) -> httpx.Response:
        captured_payload.update(json.loads(req.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "modelVersion": "gemini-3.8-flash",
                "usageMetadata": {
                    "promptTokenCount": 140,
                    "candidatesTokenCount": 0,
                    "thoughtsTokenCount": 1024,
                    "totalTokenCount": 1164,
                },
                "candidates": [
                    {
                        "finishReason": "MAX_TOKENS",
                        "content": {"parts": [{"text": '{"sentiment": "neg'}]},
                    }
                ],
            },
        )

    with (
        httpx.Client(transport=httpx.MockTransport(handler_truncated)) as client,
        pytest.raises(gb.GeminiBenchmarkError) as ei,
    ):
        gb.call_gemini_generate(
            client=client,
            api_key="dummy",
            model_id="gemini-3.8-flash",
            text="SEC charged firm in fraud scheme.",
            max_retries=0,
        )
    assert ei.value.category == "truncated_output"
    gen_cfg = captured_payload["generationConfig"]
    assert isinstance(gen_cfg, dict)
    assert gen_cfg["maxOutputTokens"] == 1024
    assert gen_cfg["thinkingConfig"] == {"thinkingLevel": "LOW"}

    err_400 = gb.classify_http_error(400, "INVALID_ARGUMENT bad thinkingLevel", api_key="SEC-KEY")
    assert err_400.category == "invalid_request"
    assert "SEC-KEY" not in str(err_400)
