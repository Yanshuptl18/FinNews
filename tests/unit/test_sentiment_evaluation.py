"""Phase 16 unit tests for sentiment evaluation harness (zero downloads, zero Gemini quota)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest

EVAL_DIR = Path(__file__).resolve().parents[2] / "backend" / "evaluation" / "sentiment"
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from metrics import (  # noqa: E402
    LABELS_3,
    bootstrap_macro_f1_ci,
    check_duplicates_and_leakage,
    compute_classification_metrics,
    holm_bonferroni,
    mcnemar_test,
    paired_bootstrap_delta_macro_f1,
)
from models import (  # noqa: E402
    ExistingLexiconWrapper,
    GeminiSentimentWrapper,
    normalize_label,
)


def test_label_normalization_handles_case_and_rejects_unknown() -> None:
    lmap = {"neutral": "neutral", "positive": "positive", "negative": "negative"}
    assert normalize_label("Neutral", lmap) == "neutral"
    assert normalize_label("POSITIVE", lmap) == "positive"
    with pytest.raises(ValueError, match="Unmapped raw label"):
        normalize_label("bearish_extreme", lmap)


def test_existing_lexicon_handles_empty_and_long_text() -> None:
    wrapper = ExistingLexiconWrapper()
    preds = wrapper.predict_batch(["", "   ", "Profit surge beats estimates. " * 200])
    assert len(preds) == 3
    assert preds[0].label == "neutral"
    assert preds[1].label == "neutral"
    assert preds[2].label == "positive"
    assert preds[2].probs is not None
    assert abs(sum(preds[2].probs.values()) - 1.0) < 1e-2


def test_metrics_confusion_matrix_and_calibration() -> None:
    y_true = ["positive", "positive", "negative", "negative", "neutral", "neutral"]
    y_pred = ["positive", "neutral", "negative", "negative", "neutral", "positive"]
    y_proba = [
        {"positive": 0.9, "negative": 0.05, "neutral": 0.05},
        {"positive": 0.3, "negative": 0.1, "neutral": 0.6},
        {"positive": 0.05, "negative": 0.9, "neutral": 0.05},
        {"positive": 0.1, "negative": 0.8, "neutral": 0.1},
        {"positive": 0.1, "negative": 0.1, "neutral": 0.8},
        {"positive": 0.6, "negative": 0.1, "neutral": 0.3},
    ]
    res = compute_classification_metrics(y_true, y_pred, labels=LABELS_3, y_proba=y_proba)
    assert res["accuracy"] == round(4 / 6, 4)
    assert res["confusion_matrix"]["positive"]["neutral"] == 1
    assert res["confusion_matrix"]["neutral"]["positive"] == 1
    assert res["roc_auc_ovr"] is not None
    assert res["log_loss"] is not None and res["log_loss"] > 0
    assert res["brier_score"] is not None and res["brier_score"] > 0
    assert res["ece"] is not None and 0.0 <= res["ece"] <= 1.0

    with pytest.raises(ValueError, match="Unknown ground-truth label"):
        compute_classification_metrics(["weird"], ["neutral"])


def test_bootstrap_ci_mcnemar_and_holm_bonferroni() -> None:
    y_true = ["positive"] * 10 + ["negative"] * 10 + ["neutral"] * 10
    pred_a = list(y_true)
    pred_b = ["neutral"] * 30
    ci_a = bootstrap_macro_f1_ci(y_true, pred_a, n_bootstrap=200, seed=7)
    ci_b = bootstrap_macro_f1_ci(y_true, pred_b, n_bootstrap=200, seed=7)
    assert ci_a["ci_95_low"] == 1.0 and ci_a["ci_95_high"] == 1.0
    assert ci_b["point_estimate"] < ci_a["point_estimate"]

    delta = paired_bootstrap_delta_macro_f1(y_true, pred_a, pred_b, n_bootstrap=200, seed=7)
    assert delta["significant_at_95"] is True
    assert delta["delta_point"] > 0.5

    mc = mcnemar_test(y_true, pred_a, pred_b)
    assert mc["a_only_correct"] == 20
    assert mc["b_only_correct"] == 0
    assert mc["p_value"] < 0.001
    assert holm_bonferroni([0.01, 0.04, 0.2]) == [0.03, 0.08, 0.2]


def test_duplicate_and_cross_split_leakage_detection() -> None:
    splits = {
        "dev": [
            {"text": "Apple beats Q4 earnings estimates!"},
            {"text": "apple beats q4 earnings estimates"},
        ],
        "test": [{"text": "Apple beats Q4 earnings estimates"}],
    }
    report = check_duplicates_and_leakage(splits)
    assert report["within_split_duplicates"]["dev"] == 1
    assert report["cross_split_overlaps"]["dev__test"] == 1
    assert report["leakage_detected"] is True


def test_gemini_wrapper_handles_valid_invalid_and_quota_429() -> None:
    # Valid structured JSON
    def ok_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 20},
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "sentiment": "negative",
                                            "subject": "Broad Street Capital",
                                            "evidence_phrase": "charged in $68M fraud scheme",
                                            "rationale": "Enforcement action for alleged fraud.",
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ],
            },
        )

    gw = GeminiSentimentWrapper(
        api_key="dummy-test-key", client=httpx.Client(transport=httpx.MockTransport(ok_handler))
    )
    out = gw.predict_one("SEC charges firm in $68M fraud scheme.")
    assert out.label == "negative"
    assert out.probs is None  # Never fabricate calibrated probabilities for Gemini
    assert gw.prompt_tokens == 50 and gw.output_tokens == 20
    gw.close()

    # HTTP 429 quota exceeded
    def q429_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "Quota exceeded"}})

    gw429 = GeminiSentimentWrapper(
        api_key="dummy-test-key", client=httpx.Client(transport=httpx.MockTransport(q429_handler))
    )
    with pytest.raises(RuntimeError, match="429"):
        gw429.predict_one("test")
    gw429.close()

    # Invalid JSON label
    gw_bad = GeminiSentimentWrapper(api_key="dummy-test-key")
    with pytest.raises(ValueError, match="Invalid Gemini sentiment label"):
        gw_bad.parse_response_json(json.dumps({"sentiment": "bullish"}))
    gw_bad.close()
