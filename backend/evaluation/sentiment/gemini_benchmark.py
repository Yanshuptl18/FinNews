"""Phase 17 resumable, quota-aware Gemini free-tier financial sentiment benchmark.

STRICT RULES:
- Uses `GEMINI_API_KEY` via `x-goog-api-key` HTTP header ONLY (never URL query param,
  never printed, never logged, never saved to any JSON artifact).
- Uses standard Gemini Developer API `generateContent` endpoint ONLY (no paid batch,
  no billing fallback, no grounding/RAG/external knowledge).
- Preserves all Phase 16 artifacts untouched.
- Supports Stage A (smoke10), Stage B (pilot30), and Stage C (full450 + finnews17)
  with resumable JSON checkpointing and duplicate-sample prevention.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import statistics
import sys
import time
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

EVAL_DIR = Path(__file__).resolve().parent
DATA_DIR = EVAL_DIR / "data"
CHARTS_DIR = EVAL_DIR / "charts"
PHASE16_RESULTS_PATH = EVAL_DIR / "results.json"
TFNS_PATH = DATA_DIR / "tfns_splits_450.json"
FINNEWS17_PATH = DATA_DIR / "finnews_corpus_17.json"

GEMINI_RESULTS_PATH = EVAL_DIR / "gemini_results.json"
GEMINI_PREDICTIONS_PATH = EVAL_DIR / "gemini_predictions.json"
GEMINI_METADATA_PATH = EVAL_DIR / "gemini_metadata.json"
GEMINI_CHECKPOINT_PATH = EVAL_DIR / "gemini_checkpoint.json"

sys.path.insert(0, str(EVAL_DIR))

from metrics import (  # noqa: E402
    LABELS_3,
    bootstrap_macro_f1_ci,
    compute_classification_metrics,
    holm_bonferroni,
    mcnemar_test,
    paired_bootstrap_delta_macro_f1,
)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
PROMPT_VERSION = "phase17-gemini-v1"
VERIFIED_DATE = "2026-12-29"

CANDIDATE_MODELS: tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
)

MODEL_DISPLAY_NAMES: dict[str, str] = {
    "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite",
    "gemini-3.8-flash": "Gemini 3.8 Flash",
    "gemini-4-hydrogen": "Gemini 4 Hydrogen",
}

# Per-model cloud generation settings. Every model receives the exact same
# PHASE17_SYSTEM_INSTRUCTION, RESPONSE_SCHEMA, temperature=0.0, and input text.
# Reasoning models (3.8-flash, 4-hydrogen) count internal thinking tokens inside
# maxOutputTokens and reject thinkingLevel="MINIMAL"; use "LOW" + larger cap.
MODEL_PROFILES: dict[str, dict[str, Any]] = {
    "gemini-3.5-flash-lite": {
        "max_output_tokens": 512,
        "timeout_seconds": 45.0,
        "thinking_level": None,
    },
    "gemini-3.8-flash": {
        "max_output_tokens": 1024,
        "timeout_seconds": 60.0,
        "thinking_level": "LOW",
    },
    "gemini-4-hydrogen": {
        "max_output_tokens": 1024,
        "timeout_seconds": 60.0,
        "thinking_level": "LOW",
    },
}


def get_model_profile(model_id: str) -> dict[str, Any]:
    return dict(
        MODEL_PROFILES.get(
            model_id,
            {"max_output_tokens": 1024, "timeout_seconds": 60.0, "thinking_level": None},
        )
    )

PHASE17_SYSTEM_INSTRUCTION = (
    "You are a financial-news sentiment classification system. Classify the financial "
    "sentiment of the supplied financial-news text into exactly one of three classes: "
    "positive, negative, or neutral.\n\n"
    "Positive means the text communicates a clearly favourable financial development for "
    "its primary subject.\n\n"
    "Negative means the text communicates a clearly adverse financial development, including "
    "fraud, enforcement, losses, penalties, financial distress or deterioration.\n\n"
    "Neutral means the text is factual, routine, ambiguous or does not communicate a clear "
    "positive or negative financial direction.\n\n"
    "Do not interpret personal emotions. Do not assume every regulatory announcement is "
    "negative. Do not assume every financial recovery reference is positive. Classify the "
    "actual context.\n\n"
    "Return only the requested structured JSON. Never invent facts or evidence."
)

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "sentiment": {"type": "STRING", "enum": ["positive", "negative", "neutral"]},
        "evidence_phrase": {"type": "STRING"},
        "rationale": {"type": "STRING"},
    },
    "required": ["sentiment", "evidence_phrase", "rationale"],
}


class GeminiBenchmarkError(RuntimeError):
    """Typed non-secret error raised during Gemini benchmark evaluation."""

    def __init__(self, category: str, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.category = category
        self.status_code = status_code


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _sanitize_error(message: str, api_key: str) -> str:
    cleaned = message
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    return cleaned[:500]


def classify_http_error(
    status_code: int, body_text: str, api_key: str = ""
) -> GeminiBenchmarkError:
    lower = body_text.lower()
    if status_code == 429:
        if "per day" in lower or "daily" in lower or "rpd" in lower:
            return GeminiBenchmarkError(
                "daily_quota_exhausted",
                "Daily free-tier RPD quota exhausted (HTTP 429). No paid fallback.",
                status_code=429,
            )
        return GeminiBenchmarkError(
            "rate_limit_429",
            "Temporary free-tier rate limit reached (HTTP 429). Respecting backoff.",
            status_code=429,
        )
    if status_code == 402 or any(
        k in lower for k in ("payment required", "enable billing", "paid tier required")
    ):
        return GeminiBenchmarkError(
            "billing_required",
            (
                f"API indicated paid billing is required (HTTP {status_code}). "
                "Strictly aborted (₹0 target)."
            ),
            status_code=status_code,
        )
    if status_code == 404:
        return GeminiBenchmarkError(
            "blocked_unavailable",
            "Model unavailable or not found on Gemini Developer API (HTTP 404).",
            status_code=404,
        )
    if status_code in (401, 403):
        return GeminiBenchmarkError(
            "permission_denied",
            _sanitize_error(
                f"Permission denied or free tier unavailable (HTTP {status_code}).", api_key
            ),
            status_code=status_code,
        )
    if status_code == 400:
        return GeminiBenchmarkError(
            "invalid_request",
            _sanitize_error(
                f"Gemini rejected request (HTTP 400): {body_text[:200]}", api_key
            ),
            status_code=400,
        )
    if status_code >= 500:
        return GeminiBenchmarkError(
            "upstream_error",
            f"Gemini upstream service error (HTTP {status_code}).",
            status_code=status_code,
        )
    return GeminiBenchmarkError(
        "http_error",
        _sanitize_error(f"Unexpected Gemini HTTP {status_code}.", api_key),
        status_code=status_code,
    )


def parse_structured_sentiment(raw_text: str) -> dict[str, str]:
    """Strictly parse Gemini JSON response; never coerce invalid labels to neutral."""
    if not raw_text or not raw_text.strip():
        raise GeminiBenchmarkError("empty_response", "Gemini returned empty text content.")
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise GeminiBenchmarkError("malformed_json", f"Invalid JSON output: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise GeminiBenchmarkError("malformed_json", "Gemini output was not a JSON object.")

    raw_label = data.get("sentiment")
    if not isinstance(raw_label, str):
        raise GeminiBenchmarkError("invalid_sentiment", "Missing or non-string 'sentiment' key.")
    label = raw_label.strip().lower()
    if label not in LABELS_3:
        raise GeminiBenchmarkError(
            "invalid_sentiment",
            f"Unexpected sentiment label '{raw_label}'. Must be positive|negative|neutral.",
        )

    evidence = data.get("evidence_phrase")
    rationale = data.get("rationale")
    return {
        "sentiment": label,
        "evidence_phrase": str(evidence).strip() if isinstance(evidence, str) else "",
        "rationale": str(rationale).strip() if isinstance(rationale, str) else "",
    }


def call_gemini_generate(
    *,
    client: httpx.Client,
    api_key: str,
    model_id: str,
    text: str,
    max_retries: int = 2,
    base_backoff_seconds: float = 2.0,
    max_output_tokens: int | None = None,
    thinking_level: str | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """Call standard free-tier generateContent endpoint with strict JSON & header auth."""
    if not api_key.strip():
        raise GeminiBenchmarkError("blocked_no_api_key", "GEMINI_API_KEY is not set.")

    profile = get_model_profile(model_id)
    eff_max_tokens = (
        max_output_tokens if max_output_tokens is not None else int(profile["max_output_tokens"])
    )
    eff_thinking = thinking_level if thinking_level is not None else profile["thinking_level"]
    eff_timeout = (
        timeout_seconds if timeout_seconds is not None else float(profile["timeout_seconds"])
    )

    gen_config: dict[str, Any] = {
        "temperature": 0.0,
        "maxOutputTokens": eff_max_tokens,
        "responseMimeType": "application/json",
        "responseSchema": RESPONSE_SCHEMA,
    }
    if eff_thinking:
        gen_config["thinkingConfig"] = {"thinkingLevel": eff_thinking}

    url = f"{GEMINI_API_BASE}/models/{model_id}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": PHASE17_SYSTEM_INSTRUCTION}]},
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            "Classify the financial sentiment of this text. "
                            "Return only JSON with keys sentiment, evidence_phrase, rationale.\n\n"
                            f"{text.strip()[:1500]}"
                        )
                    }
                ]
            }
        ],
        "generationConfig": gen_config,
    }
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key.strip(),
    }

    attempts = 0
    while True:
        attempts += 1
        t0 = time.perf_counter()
        try:
            resp = client.post(url, headers=headers, json=payload, timeout=eff_timeout)
        except httpx.TimeoutException as exc:
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if attempts <= max_retries:
                time.sleep(base_backoff_seconds * (2 ** (attempts - 1)))
                continue
            raise GeminiBenchmarkError(
                "timeout",
                f"Gemini request timed out after {dt_ms:.0f} ms (limit={eff_timeout:.0f}s).",
            ) from exc
        except httpx.HTTPError as exc:
            raise GeminiBenchmarkError(
                "network_error",
                _sanitize_error(f"Network error calling Gemini: {type(exc).__name__}", api_key),
            ) from exc

        dt_ms = (time.perf_counter() - t0) * 1000.0
        if resp.status_code == 200:
            body = resp.json()
            candidates = body.get("candidates") or []
            if not candidates:
                prompt_fb = body.get("promptFeedback") or {}
                block_reason = prompt_fb.get("blockReason")
                detail = f" (blockReason={block_reason})" if block_reason else ""
                raise GeminiBenchmarkError(
                    "empty_response", f"Gemini returned zero candidates{detail}."
                )
            cand = candidates[0]
            finish_reason = cand.get("finishReason")
            usage = body.get("usageMetadata") or {}
            prompt_tok = usage.get("promptTokenCount")
            output_tok = usage.get("candidatesTokenCount")
            thoughts_tok = usage.get("thoughtsTokenCount")
            total_tok = usage.get("totalTokenCount")
            parts = (cand.get("content") or {}).get("parts") or []
            text_out = "".join(
                str(p.get("text", ""))
                for p in parts
                if isinstance(p, dict) and not p.get("thought")
            )
            if finish_reason == "MAX_TOKENS":
                raise GeminiBenchmarkError(
                    "truncated_output",
                    (
                        f"Gemini truncated output at MAX_TOKENS "
                        f"(maxOutputTokens={eff_max_tokens}, thoughts={thoughts_tok}, "
                        f"out={output_tok})."
                    ),
                )
            parsed = parse_structured_sentiment(text_out)
            return {
                "sentiment": parsed["sentiment"],
                "evidence_phrase": parsed["evidence_phrase"],
                "rationale": parsed["rationale"],
                "latency_ms": round(dt_ms, 2),
                "prompt_tokens": int(prompt_tok) if isinstance(prompt_tok, int) else None,
                "output_tokens": int(output_tok) if isinstance(output_tok, int) else None,
                "thoughts_tokens": int(thoughts_tok) if isinstance(thoughts_tok, int) else None,
                "total_tokens": int(total_tok) if isinstance(total_tok, int) else None,
                "model_version": body.get("modelVersion") or model_id,
                "finish_reason": finish_reason,
                "attempts": attempts,
            }

        err = classify_http_error(resp.status_code, resp.text, api_key)
        if err.category in ("rate_limit_429", "upstream_error") and attempts <= max_retries:
            retry_after_hdr = resp.headers.get("retry-after")
            wait_s = base_backoff_seconds * (2 ** (attempts - 1))
            if retry_after_hdr:
                with contextlib.suppress(ValueError):
                    wait_s = max(wait_s, float(retry_after_hdr))
            time.sleep(min(wait_s, 60.0))
            continue
        raise err


def load_checkpoint(path: Path = GEMINI_CHECKPOINT_PATH) -> dict[str, Any]:
    if not path.exists():
        return {"prompt_version": PROMPT_VERSION, "models": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_checkpoint(data: dict[str, Any], path: Path = GEMINI_CHECKPOINT_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def run_model_stage(
    *,
    model_id: str,
    rows: list[dict[str, Any]],
    api_key: str,
    checkpoint: dict[str, Any],
    checkpoint_path: Path,
    client: httpx.Client,
    pacing_seconds: float = 0.0,
    max_retries: int = 2,
    dataset_key: str = "tfns_450",
) -> dict[str, Any]:
    """Evaluate a model over rows while skipping already-checkpointed sample_ids."""
    models_bucket = checkpoint.setdefault("models", {})
    m_state = models_bucket.setdefault(
        model_id,
        {
            "model_id": model_id,
            "predictions": {},
            "finnews_17_predictions": {},
            "stats": {
                "requests_attempted": 0,
                "requests_successful": 0,
                "invalid_json": 0,
                "invalid_sentiment": 0,
                "empty_response": 0,
                "http_429": 0,
                "http_403": 0,
                "timeouts": 0,
                "other_failures": 0,
                "prompt_tokens_observed": 0,
                "output_tokens_observed": 0,
                "total_tokens_observed": 0,
                "tokens_missing_count": 0,
            },
            "status": "in_progress",
            "blocked_reason": None,
        },
    )
    bucket_name = "predictions" if dataset_key == "tfns_450" else "finnews_17_predictions"
    pred_map: dict[str, dict[str, Any]] = m_state[bucket_name]
    stats: dict[str, int] = m_state["stats"]

    for idx, row in enumerate(rows):
        sid = str(row["sample_id"])
        if sid in pred_map:
            continue  # Duplicate API call prevention via checkpoint.

        stats["requests_attempted"] += 1
        try:
            res = call_gemini_generate(
                client=client,
                api_key=api_key,
                model_id=model_id,
                text=str(row["text"]),
                max_retries=max_retries,
            )
            pred_map[sid] = {
                "sample_id": sid,
                "model_id": model_id,
                "model_version": res["model_version"],
                "prompt_version": PROMPT_VERSION,
                "sentiment": res["sentiment"],
                "evidence_phrase": res["evidence_phrase"],
                "rationale": res["rationale"],
                "latency_ms": res["latency_ms"],
                "prompt_tokens": res["prompt_tokens"],
                "output_tokens": res["output_tokens"],
                "total_tokens": res["total_tokens"],
                "finish_reason": res["finish_reason"],
                "timestamp": _utc_now(),
            }
            stats["requests_successful"] += 1
            if res["prompt_tokens"] is not None:
                stats["prompt_tokens_observed"] += res["prompt_tokens"]
            if res["output_tokens"] is not None:
                stats["output_tokens_observed"] += res["output_tokens"]
            if res["total_tokens"] is not None:
                stats["total_tokens_observed"] += res["total_tokens"]
            else:
                stats["tokens_missing_count"] += 1
        except GeminiBenchmarkError as exc:
            if exc.category == "malformed_json":
                stats["invalid_json"] += 1
            elif exc.category == "invalid_sentiment":
                stats["invalid_sentiment"] += 1
            elif exc.category == "empty_response":
                stats["empty_response"] += 1
            elif exc.category in ("rate_limit_429", "daily_quota_exhausted"):
                stats["http_429"] += 1
            elif exc.category == "permission_denied":
                stats["http_403"] += 1
            elif exc.category == "timeout":
                stats["timeouts"] += 1
            else:
                stats["other_failures"] += 1

            # Hard stop on permanent/quota/billing blocks so completed results stay preserved.
            if exc.category in (
                "billing_required",
                "blocked_unavailable",
                "permission_denied",
                "daily_quota_exhausted",
                "blocked_no_api_key",
            ):
                m_state["status"] = exc.category
                m_state["blocked_reason"] = str(exc)
                save_checkpoint(checkpoint, checkpoint_path)
                break
        save_checkpoint(checkpoint, checkpoint_path)
        if pacing_seconds > 0 and idx < len(rows) - 1:
            time.sleep(pacing_seconds)

    if m_state["status"] == "in_progress":
        m_state["status"] = "completed" if len(pred_map) >= len(rows) else "partial"
        save_checkpoint(checkpoint, checkpoint_path)
    return m_state


def compute_gemini_model_summary(
    *,
    model_id: str,
    m_state: dict[str, Any],
    full_rows: list[dict[str, Any]],
    test_ids: set[str],
) -> dict[str, Any]:
    pred_map: dict[str, dict[str, Any]] = m_state.get("predictions", {})
    aligned_true: list[str] = []
    aligned_pred: list[str] = []
    latencies: list[float] = []
    test_true: list[str] = []
    test_pred: list[str] = []

    for row in full_rows:
        sid = str(row["sample_id"])
        if sid not in pred_map:
            continue
        p = pred_map[sid]
        aligned_true.append(str(row["label"]))
        aligned_pred.append(str(p["sentiment"]))
        latencies.append(float(p["latency_ms"]))
        if sid in test_ids:
            test_true.append(str(row["label"]))
            test_pred.append(str(p["sentiment"]))

    stats = m_state.get("stats", {})
    base: dict[str, Any] = {
        "model_id": model_id,
        "display_name": MODEL_DISPLAY_NAMES.get(model_id, model_id),
        "status": m_state.get("status", "unknown"),
        "blocked_reason": m_state.get("blocked_reason"),
        "n_evaluated": len(aligned_pred),
        "n_total_dataset": len(full_rows),
        "prompt_version": PROMPT_VERSION,
        "stats": stats,
        "probability_metrics_note": (
            "N/A — Gemini does not return calibrated class probabilities."
        ),
        "actual_cost_inr": 0,
    }
    if not aligned_pred:
        return base

    lat_sorted = sorted(latencies)
    p95_idx = min(len(lat_sorted) - 1, int(0.95 * len(lat_sorted)))
    total_s = sum(latencies) / 1000.0
    base["latency"] = {
        "avg_ms": round(sum(latencies) / len(latencies), 2),
        "median_ms": round(statistics.median(latencies), 2),
        "p95_ms": round(lat_sorted[p95_idx], 2),
        "samples_per_minute": round((len(latencies) / max(1e-6, total_s)) * 60.0, 2),
    }
    # Never claim calibrated probabilities for Gemini.
    base["metrics"] = compute_classification_metrics(
        aligned_true, aligned_pred, labels=LABELS_3, y_proba=None
    )
    base["bootstrap_ci"] = bootstrap_macro_f1_ci(aligned_true, aligned_pred, labels=LABELS_3)
    if test_pred:
        base["metrics_test_split"] = compute_classification_metrics(
            test_true, test_pred, labels=LABELS_3, y_proba=None
        )
    if len(aligned_pred) == 30:
        # Honest projection for 450 examples from pilot30.
        base["projection_450"] = {
            "estimated_requests": 450,
            "estimated_prompt_tokens": (
                round((stats.get("prompt_tokens_observed", 0) / 30) * 450)
                if stats.get("prompt_tokens_observed", 0) > 0
                else None
            ),
            "estimated_output_tokens": (
                round((stats.get("output_tokens_observed", 0) / 30) * 450)
                if stats.get("output_tokens_observed", 0) > 0
                else None
            ),
        }
    return base


def write_blocked_report(reason: str, model_ids: Sequence[str]) -> None:
    """Persist honest blocked artifacts when GEMINI_API_KEY is missing."""
    now = _utc_now()
    metadata = {
        "phase": "phase-17",
        "generated_at": now,
        "verified_date": VERIFIED_DATE,
        "prompt_version": PROMPT_VERSION,
        "system_instruction": PHASE17_SYSTEM_INSTRUCTION,
        "response_schema": RESPONSE_SCHEMA,
        "endpoint": f"{GEMINI_API_BASE}/models/{{model}}:generateContent",
        "auth_method": "x-goog-api-key header (never query param)",
        "paid_fallback_enabled": False,
        "billing_enabled": False,
        "candidate_models": list(model_ids),
        "dataset": {
            "path": "backend/evaluation/sentiment/data/tfns_splits_450.json",
            "total_examples": 450,
            "label_counts": {"positive": 150, "negative": 150, "neutral": 150},
            "split_sizes": {"dev": 315, "val": 66, "test": 69},
            "leakage_detected": False,
        },
        "finnews_17_corpus": {
            "path": "backend/evaluation/sentiment/data/finnews_corpus_17.json",
            "total_documents": 17,
            "review_status": "requires_human_owner_review",
        },
        "environment_status": {
            "gemini_api_key_present": False,
            "reason": reason,
        },
    }
    results = {
        "phase": "phase-17",
        "generated_at": now,
        "status": "blocked_no_api_key",
        "reason": reason,
        "actual_cost_inr": 0,
        "api_calls_executed": 0,
        "models": {
            mid: {
                "model_id": mid,
                "display_name": MODEL_DISPLAY_NAMES.get(mid, mid),
                "status": "blocked_no_api_key",
                "n_evaluated": 0,
                "n_total_dataset": 450,
                "metrics": None,
                "bootstrap_ci": None,
                "latency": None,
                "actual_cost_inr": 0,
                "blocked_reason": reason,
            }
            for mid in model_ids
        },
        "pairwise_vs_phase16": [],
        "charts": [],
    }
    GEMINI_METADATA_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    GEMINI_RESULTS_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    if not GEMINI_PREDICTIONS_PATH.exists():
        GEMINI_PREDICTIONS_PATH.write_text(
            json.dumps({"prompt_version": PROMPT_VERSION, "models": {}}, indent=2),
            encoding="utf-8",
        )
    if not GEMINI_CHECKPOINT_PATH.exists():
        GEMINI_CHECKPOINT_PATH.write_text(
            json.dumps({"prompt_version": PROMPT_VERSION, "models": {}}, indent=2),
            encoding="utf-8",
        )


def _compute_pairwise_vs_phase16(
    gemini_models: dict[str, dict[str, Any]],
    full_rows: list[dict[str, Any]],
    checkpoint: dict[str, Any],
) -> list[dict[str, Any]]:
    """Compute paired stats against Phase 16 local models when predictions align on n=450."""
    # Phase 16 results.json does not store per-sample arrays; compute Gemini-vs-Gemini
    # and document that local-model replay uses run_benchmark.py cached weights when needed.
    _ = full_rows
    completed_ids = [
        mid
        for mid, entry in gemini_models.items()
        if entry.get("n_evaluated", 0) == len(full_rows)
    ]
    if len(completed_ids) < 2:
        return []
    full_true = [str(r["label"]) for r in full_rows]
    pairs: list[dict[str, Any]] = []
    raw_ps: list[float] = []
    for i in range(len(completed_ids)):
        for j in range(i + 1, len(completed_ids)):
            a, b = completed_ids[i], completed_ids[j]
            pa = [
                checkpoint["models"][a]["predictions"][str(r["sample_id"])]["sentiment"]
                for r in full_rows
            ]
            pb = [
                checkpoint["models"][b]["predictions"][str(r["sample_id"])]["sentiment"]
                for r in full_rows
            ]
            mc = mcnemar_test(full_true, pa, pb)
            pb_ci = paired_bootstrap_delta_macro_f1(full_true, pa, pb, labels=LABELS_3)
            raw_ps.append(mc["p_value"])
            pairs.append(
                {
                    "model_a": a,
                    "model_b": b,
                    "mcnemar": mc,
                    "paired_bootstrap_delta_macro_f1": pb_ci,
                }
            )
    for pair, p_adj in zip(pairs, holm_bonferroni(raw_ps), strict=True):
        pair["mcnemar"]["p_value_holm"] = p_adj
    return pairs


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python gemini_benchmark.py",
        description="Phase 17 quota-aware Gemini free-tier financial sentiment benchmark.",
    )
    parser.add_argument(
        "--stage",
        choices=("smoke10", "pilot30", "full450", "finnews17", "write-blocked"),
        default="smoke10",
    )
    parser.add_argument(
        "--models",
        default=",".join(CANDIDATE_MODELS),
        help="Comma-separated Gemini model IDs to evaluate.",
    )
    parser.add_argument("--pacing-seconds", type=float, default=4.5)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    model_ids = [m.strip() for m in args.models.split(",") if m.strip()]

    if args.stage == "write-blocked":
        write_blocked_report(
            "GEMINI_API_KEY is not configured in the local environment or .env files. "
            "No live Gemini API calls were executed and no scores were fabricated.",
            model_ids,
        )
        print("Wrote honest blocked Phase 17 Gemini artifacts.")
        return 0

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        reason = (
            "GEMINI_API_KEY environment variable is missing. Set GEMINI_API_KEY in your local "
            "shell session (never commit or paste into chat) and rerun --stage smoke10."
        )
        write_blocked_report(reason, model_ids)
        print(f"BLOCKED: {reason}", file=sys.stderr)
        return 2

    ds = json.loads(TFNS_PATH.read_text(encoding="utf-8"))
    splits = ds["splits"]
    full_rows = splits["dev"] + splits["val"] + splits["test"]
    test_ids = {str(r["sample_id"]) for r in splits["test"]}

    # Verify exact Phase 16 dataset invariants before making any API call.
    label_counts = Counter(r["label"] for r in full_rows)
    assert len(full_rows) == 450, f"Expected 450 rows, got {len(full_rows)}"
    assert dict(label_counts) == {"positive": 150, "negative": 150, "neutral": 150}

    checkpoint = load_checkpoint(GEMINI_CHECKPOINT_PATH)
    dataset_key = "finnews_17" if args.stage == "finnews17" else "tfns_450"
    if args.stage == "smoke10":
        target_rows = full_rows[:10]
    elif args.stage == "pilot30":
        target_rows = full_rows[:30]
    elif args.stage == "full450":
        target_rows = full_rows
    else:
        fn_docs = json.loads(FINNEWS17_PATH.read_text(encoding="utf-8"))
        target_rows = [
            {"sample_id": f"fn-{d['id']}", "text": f"{d['title']}. {d['excerpt']}".strip()}
            for d in fn_docs
        ]

    summaries: dict[str, dict[str, Any]] = {}
    with httpx.Client(timeout=args.timeout_seconds) as client:
        for mid in model_ids:
            print(f"[{args.stage}] Evaluating {mid} ({len(target_rows)} samples)...")
            m_state = run_model_stage(
                model_id=mid,
                rows=target_rows,
                api_key=api_key,
                checkpoint=checkpoint,
                checkpoint_path=GEMINI_CHECKPOINT_PATH,
                client=client,
                pacing_seconds=args.pacing_seconds,
                max_retries=args.max_retries,
                dataset_key=dataset_key,
            )
            summaries[mid] = compute_gemini_model_summary(
                model_id=mid,
                m_state=m_state,
                full_rows=full_rows,
                test_ids=test_ids,
            )

    pairwise = _compute_pairwise_vs_phase16(summaries, full_rows, checkpoint)
    results_payload = {
        "phase": "phase-17",
        "generated_at": _utc_now(),
        "stage": args.stage,
        "prompt_version": PROMPT_VERSION,
        "actual_cost_inr": 0,
        "models": summaries,
        "pairwise_gemini": pairwise,
    }
    GEMINI_RESULTS_PATH.write_text(json.dumps(results_payload, indent=2), encoding="utf-8")
    GEMINI_PREDICTIONS_PATH.write_text(
        json.dumps(checkpoint, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Saved Phase 17 artifacts for stage={args.stage}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
