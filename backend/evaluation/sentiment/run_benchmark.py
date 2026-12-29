"""Reproducible Phase 16 Financial Sentiment Model Benchmark runner.

Primary benchmark dataset:
  `zeroshot/twitter-financial-news-sentiment` (MIT License, human-annotated 3-class:
  0=Bearish->negative, 1=Bullish->positive, 2=Neutral->neutral; validation split).
Separate qualitative corpus:
  `data/finnews_corpus_17.json` (17 real FinNews production records; headline vs excerpt).
Gemini cloud baseline:
  Runs automatically only when GEMINI_API_KEY is explicitly configured; otherwise marked
  honestly as `blocked_no_api_key` with zero fabricated scores.
"""

from __future__ import annotations

import json
import os
import platform
import random
import statistics
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import psutil

EVAL_DIR = Path(__file__).resolve().parent
DATA_DIR = EVAL_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CHARTS_DIR = EVAL_DIR / "charts"
CACHE_DIR = EVAL_DIR / "hf_cache"

sys.path.insert(0, str(EVAL_DIR))

from metrics import (  # noqa: E402
    LABELS_2,
    LABELS_3,
    bootstrap_macro_f1_ci,
    check_duplicates_and_leakage,
    compute_classification_metrics,
    holm_bonferroni,
    mcnemar_test,
    paired_bootstrap_delta_macro_f1,
    text_fingerprint,
)
from models import (  # noqa: E402
    HF_MODEL_SPECS,
    ExistingLexiconWrapper,
    GeminiSentimentWrapper,
    TransformersSentimentWrapper,
)

TFNS_LABEL_MAP = {0: "negative", 1: "positive", 2: "neutral"}
TFNS_VAL_ROWS_URL = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=zeroshot/twitter-financial-news-sentiment"
    "&config=default&split=validation"
)


def _fetch_tfns_validation(max_rows: int = 2388) -> list[dict[str, Any]]:
    """Fetch official MIT validation split rows cleanly via HF datasets-server API."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = RAW_DIR / "tfns_validation_full.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    rows: list[dict[str, Any]] = []
    offset = 0
    page = 100
    with httpx.Client(timeout=30.0) as client:
        while offset < max_rows:
            length = min(page, max_rows - offset)
            url = f"{TFNS_VAL_ROWS_URL}&offset={offset}&length={length}"
            resp = client.get(url)
            resp.raise_for_status()
            payload = resp.json()
            batch = payload.get("rows", [])
            if not batch:
                break
            for item in batch:
                r = item["row"]
                rows.append(
                    {
                        "source_row_idx": item["row_idx"],
                        "text": str(r["text"]).strip(),
                        "raw_label": int(r["label"]),
                        "label": TFNS_LABEL_MAP[int(r["label"])],
                        "dataset": "zeroshot/twitter-financial-news-sentiment",
                        "license": "MIT",
                    }
                )
            offset += len(batch)
    cache_file.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return rows


def build_benchmark_dataset(
    raw_rows: list[dict[str, Any]],
    *,
    total_samples: int = 450,
    seed: int = 42,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Deduplicate and create balanced stratified 70/15/15 splits with zero leakage."""
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    duplicates_removed = 0
    for r in raw_rows:
        text = r["text"].strip()
        if not text:
            continue
        fp = text_fingerprint(text)
        if fp in seen:
            duplicates_removed += 1
            continue
        seen.add(fp)
        deduped.append(r)

    rng = random.Random(seed)
    by_class: dict[str, list[dict[str, Any]]] = {lbl: [] for lbl in LABELS_3}
    for r in deduped:
        by_class[r["label"]].append(r)
    for lbl in LABELS_3:
        rng.shuffle(by_class[lbl])

    per_class = total_samples // len(LABELS_3)
    sampled_by_class: dict[str, list[dict[str, Any]]] = {
        lbl: by_class[lbl][:per_class] for lbl in LABELS_3
    }

    dev: list[dict[str, Any]] = []
    val: list[dict[str, Any]] = []
    test: list[dict[str, Any]] = []
    for lbl in LABELS_3:
        pool = sampled_by_class[lbl]
        n = len(pool)
        n_dev = int(round(n * 0.70))
        n_val = int(round(n * 0.15))
        dev.extend(pool[:n_dev])
        val.extend(pool[n_dev : n_dev + n_val])
        test.extend(pool[n_dev + n_val :])

    for idx, row in enumerate(dev + val + test, start=1):
        row["sample_id"] = f"tfns-{idx:04d}"

    splits = {"dev": dev, "val": val, "test": test}
    leakage = check_duplicates_and_leakage(splits)
    summary = {
        "source_dataset": "zeroshot/twitter-financial-news-sentiment (validation split)",
        "license": "MIT",
        "raw_rows_loaded": len(raw_rows),
        "duplicates_removed": duplicates_removed,
        "deduped_pool": len(deduped),
        "raw_label_distribution": dict(Counter(r["label"] for r in deduped)),
        "selected_total": len(dev) + len(val) + len(test),
        "selected_label_distribution": dict(Counter(r["label"] for r in (dev + val + test))),
        "split_sizes": {k: len(v) for k, v in splits.items()},
        "leakage_check": leakage,
        "seed": seed,
        "note": (
            "Zero fine-tuning is performed on any model. Primary pretrained comparison uses the "
            "full 450-sample deduplicated stratified evaluation set for tight 95% CIs, and also "
            "reports the strict 15% held-out test split (n=" + str(len(test)) + ")."
        ),
    }
    return splits, summary


def _measure_rss_mb() -> float:
    return psutil.Process(os.getpid()).memory_info().rss / (1024.0 * 1024.0)


def _dir_size_mb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return round(total / (1024.0 * 1024.0), 2)


def benchmark_resources(wrapper: Any, sample_texts: list[str]) -> dict[str, Any]:
    """Benchmark steady-state CPU latency (batch 1, 8, 16), throughput, and RSS."""
    # Warm-up (excluded from steady-state measurements).
    wrapper.predict_batch(sample_texts[:2], batch_size=1)

    b1_latencies: list[float] = []
    for txt in sample_texts[:16]:
        t0 = time.perf_counter()
        wrapper.predict_batch([txt], batch_size=1)
        b1_latencies.append((time.perf_counter() - t0) * 1000.0)

    b8_texts = sample_texts[:32]
    t0 = time.perf_counter()
    wrapper.predict_batch(b8_texts, batch_size=8)
    b8_total_s = time.perf_counter() - t0

    b16_texts = sample_texts[:32]
    t0 = time.perf_counter()
    wrapper.predict_batch(b16_texts, batch_size=16)
    b16_total_s = time.perf_counter() - t0

    b1_sorted = sorted(b1_latencies)
    p95_idx = min(len(b1_sorted) - 1, int(0.95 * len(b1_sorted)))
    return {
        "batch1_median_ms": round(statistics.median(b1_latencies), 3),
        "batch1_p95_ms": round(b1_sorted[p95_idx], 3),
        "batch8_per_item_ms": round((b8_total_s * 1000.0) / len(b8_texts), 3),
        "batch16_per_item_ms": round((b16_total_s * 1000.0) / len(b16_texts), 3),
        "throughput_samples_per_sec_b16": round(len(b16_texts) / max(1e-6, b16_total_s), 2),
        "rss_after_bench_mb": round(_measure_rss_mb(), 2),
    }


def make_charts(results: dict[str, Any]) -> list[str]:
    """Generate clean, publication-grade Phase 16 benchmark charts."""
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    models_3c = [
        m for m in results["models"].values() if m.get("status") == "completed" and m["three_class"]
    ]
    if not models_3c:
        return saved

    names = [m["display_name"] for m in models_3c]
    colors = ["#64748b", "#2563eb", "#0ea5e9", "#f59e0b", "#10b981"][: len(names)]

    # 1. Macro F1 with 95% bootstrap CI
    f1s = [m["metrics_full_450"]["macro_f1"] for m in models_3c]
    err_lo = [m["metrics_full_450"]["macro_f1"] - m["bootstrap_ci"]["ci_95_low"] for m in models_3c]
    err_hi = [
        m["bootstrap_ci"]["ci_95_high"] - m["metrics_full_450"]["macro_f1"] for m in models_3c
    ]
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    bars = ax.bar(names, f1s, yerr=[err_lo, err_hi], capsize=6, color=colors, edgecolor="#0f172a")
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("Macro F1-score (95% Bootstrap CI)")
    ax.set_title("3-Class Financial Sentiment: Macro F1 Comparison (n=450, MIT Dataset)")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    for bar, val in zip(bars, f1s, strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2, val + 0.04, f"{val:.3f}", ha="center", fontsize=9
        )
    plt.xticks(rotation=15, ha="right")
    plt.tight_layout()
    p = CHARTS_DIR / "macro_f1_comparison.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    saved.append(str(p.relative_to(EVAL_DIR)))

    # 2. Accuracy comparison
    accs = [m["metrics_full_450"]["accuracy"] for m in models_3c]
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    bars = ax.bar(names, accs, color=colors, edgecolor="#0f172a")
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("Accuracy")
    ax.set_title("3-Class Financial Sentiment: Accuracy Comparison (n=450)")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    for bar, val in zip(bars, accs, strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2, val + 0.02, f"{val:.3f}", ha="center", fontsize=9
        )
    plt.xticks(rotation=15, ha="right")
    plt.tight_layout()
    p = CHARTS_DIR / "accuracy_comparison.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    saved.append(str(p.relative_to(EVAL_DIR)))

    # 3. Per-class F1 grouped bar
    x = np.arange(len(names))
    w = 0.25
    fig, ax = plt.subplots(figsize=(9.2, 4.6))
    for i, (cls, col) in enumerate(
        [("positive", "#16a34a"), ("negative", "#dc2626"), ("neutral", "#64748b")]
    ):
        vals = [m["metrics_full_450"]["per_class"][cls]["f1"] for m in models_3c]
        ax.bar(x + (i - 1) * w, vals, width=w, label=cls.title(), color=col)
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=15, ha="right")
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("F1-score")
    ax.set_title("Per-Class F1-score by Model (n=450)")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    p = CHARTS_DIR / "per_class_f1.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    saved.append(str(p.relative_to(EVAL_DIR)))

    # 4. Confusion matrices grid
    cols = len(models_3c)
    fig, axes = plt.subplots(1, cols, figsize=(3.6 * cols, 3.6))
    if cols == 1:
        axes = [axes]
    for ax, m in zip(axes, models_3c, strict=True):
        cm_dict = m["metrics_full_450"]["confusion_matrix"]
        mat = np.array([[cm_dict[t][pr] for pr in LABELS_3] for t in LABELS_3])
        ax.imshow(mat, cmap="Blues", vmin=0)
        ax.set_xticks(range(3))
        ax.set_yticks(range(3))
        ax.set_xticklabels(["Pos", "Neg", "Neu"], fontsize=8)
        ax.set_yticklabels(["Pos", "Neg", "Neu"], fontsize=8)
        ax.set_title(m["display_name"], fontsize=9)
        ax.set_xlabel("Predicted", fontsize=8)
        ax.set_ylabel("True", fontsize=8)
        for r in range(3):
            for c in range(3):
                ax.text(c, r, str(mat[r, c]), ha="center", va="center", fontsize=8, color="#0f172a")
    plt.suptitle("Confusion Matrices (n=450)", y=1.02)
    plt.tight_layout()
    p = CHARTS_DIR / "confusion_matrices.png"
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    saved.append(str(p.relative_to(EVAL_DIR)))

    # 5. CPU Inference Latency (batch=1 median vs batch=16 per item)
    b1 = [m["resources"]["batch1_median_ms"] for m in models_3c]
    b16 = [m["resources"]["batch16_per_item_ms"] for m in models_3c]
    fig, ax = plt.subplots(figsize=(8.6, 4.4))
    ax.bar(x - 0.18, b1, width=0.35, label="Batch=1 median (ms/sample)", color="#2563eb")
    ax.bar(x + 0.18, b16, width=0.35, label="Batch=16 mean (ms/sample)", color="#0ea5e9")
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=15, ha="right")
    ax.set_ylabel("CPU Latency (ms/sample, log scale)")
    ax.set_yscale("log")
    ax.set_title("CPU Inference Latency per Sample (AMD Ryzen 5 5625U)")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    p = CHARTS_DIR / "latency_comparison.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    saved.append(str(p.relative_to(EVAL_DIR)))

    # 6. Process Peak RSS RAM
    rams = [m["resources"]["rss_after_bench_mb"] for m in models_3c]
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    bars = ax.bar(names, rams, color=colors, edgecolor="#0f172a")
    ax.axhline(512, color="#dc2626", linestyle="--", label="Render Free RAM Limit (512 MB)")
    ax.set_ylabel("Process RSS (MB)")
    ax.set_title("Process Memory Footprint vs Render Free 512 MB Limit")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    for bar, val in zip(bars, rams, strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2, val + 15, f"{val:.0f} MB", ha="center", fontsize=8
        )
    plt.xticks(rotation=15, ha="right")
    plt.tight_layout()
    p = CHARTS_DIR / "memory_comparison.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    saved.append(str(p.relative_to(EVAL_DIR)))

    # 7. Trade-off scatter: Macro F1 vs Batch=1 median latency
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    for name, f1, lat, col in zip(names, f1s, b1, colors, strict=True):
        ax.scatter(lat, f1, s=160, color=col, edgecolor="#0f172a", zorder=4)
        ax.annotate(name, (lat, f1), textcoords="offset points", xytext=(8, 4), fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel("Batch=1 Median CPU Latency (ms, log scale)")
    ax.set_ylabel("Macro F1-score (n=450)")
    ax.set_ylim(0, 1.0)
    ax.set_title("Sentiment Accuracy vs. CPU Latency Trade-off")
    ax.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout()
    p = CHARTS_DIR / "f1_vs_latency_tradeoff.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    saved.append(str(p.relative_to(EVAL_DIR)))

    return saved


def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    raw_rows = _fetch_tfns_validation()
    splits, ds_summary = build_benchmark_dataset(raw_rows, total_samples=450, seed=42)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "tfns_splits_450.json").write_text(
        json.dumps({"summary": ds_summary, "splits": splits}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    full_rows = splits["dev"] + splits["val"] + splits["test"]
    full_texts = [r["text"] for r in full_rows]
    full_true = [r["label"] for r in full_rows]
    test_rows = splits["test"]
    test_true = [r["label"] for r in test_rows]
    test_indices = list(range(len(splits["dev"]) + len(splits["val"]), len(full_rows)))

    finnews_docs = json.loads((DATA_DIR / "finnews_corpus_17.json").read_text(encoding="utf-8"))
    fn_headlines = [d["title"] for d in finnews_docs]
    fn_combined = [f"{d['title']}. {d['excerpt']}".strip() for d in finnews_docs]

    results: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "hardware": {
            "platform": platform.platform(),
            "cpu_count_logical": os.cpu_count(),
            "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
            "gpu": None,
        },
        "dataset": ds_summary,
        "models": {},
        "pairwise_comparisons": [],
        "finnews_17_comparison": {},
    }

    all_preds_full: dict[str, list[str]] = {}
    error_examples: dict[str, list[dict[str, Any]]] = {}

    # 1. Model F: Existing FinNews Lexicon baseline
    print("Evaluating existing_lexicon...")
    lex = ExistingLexiconWrapper()
    lex_preds = lex.predict_batch(full_texts)
    lex_labels = [p.label for p in lex_preds]
    lex_probs = [p.probs for p in lex_preds if p.probs is not None]
    lex_res = benchmark_resources(lex, full_texts[:32])
    all_preds_full[lex.key] = lex_labels
    results["models"][lex.key] = {
        "status": "completed",
        "display_name": lex.display_name,
        "three_class": True,
        "license": lex.license,
        "num_parameters": 0,
        "load_time_seconds": 0.0,
        "download_size_mb": 0.0,
        "metrics_full_450": compute_classification_metrics(
            full_true, lex_labels, labels=LABELS_3, y_proba=lex_probs
        ),
        "metrics_test_split": compute_classification_metrics(
            test_true, [lex_labels[i] for i in test_indices], labels=LABELS_3
        ),
        "bootstrap_ci": bootstrap_macro_f1_ci(full_true, lex_labels, labels=LABELS_3),
        "resources": lex_res,
    }
    fn_lex_h = [p.label for p in lex.predict_batch(fn_headlines)]
    fn_lex_c = [p.label for p in lex.predict_batch(fn_combined)]
    results["finnews_17_comparison"][lex.key] = [
        {"doc_id": d["id"], "headline_pred": h, "combined_pred": c}
        for d, h, c in zip(finnews_docs, fn_lex_h, fn_lex_c, strict=True)
    ]

    # 2. Models A-D: Hugging Face Transformers on CPU
    for spec_key in ("prosus_finbert", "finbert_tone", "cardiff_roberta", "siebert_roberta"):
        spec = HF_MODEL_SPECS[spec_key]
        print(f"Evaluating {spec_key} ({spec['hf_id']})...")
        before_cache = _dir_size_mb(CACHE_DIR)
        rss_before = _measure_rss_mb()
        try:
            wrapper = TransformersSentimentWrapper(spec_key, cache_dir=str(CACHE_DIR))
            after_cache = _dir_size_mb(CACHE_DIR)
            preds = wrapper.predict_batch(full_texts, batch_size=8)
            pred_labels = [p.label for p in preds]
            pred_probs = [p.probs for p in preds if p.probs is not None]
            res_info = benchmark_resources(wrapper, full_texts[:32])
            res_info["rss_delta_mb"] = round(res_info["rss_after_bench_mb"] - rss_before, 2)

            # Determinism check on 10 examples
            repeat_preds = [p.label for p in wrapper.predict_batch(full_texts[:10], batch_size=1)]
            consistent = repeat_preds == pred_labels[:10]

            if wrapper.three_class:
                all_preds_full[spec_key] = pred_labels
                entry: dict[str, Any] = {
                    "status": "completed",
                    "hf_id": wrapper.hf_id,
                    "display_name": wrapper.display_name,
                    "three_class": True,
                    "license": spec["license"],
                    "fpb_overlap_risk": spec["fpb_overlap_risk"],
                    "id2label": wrapper.id2label,
                    "num_parameters": wrapper.num_parameters,
                    "load_time_seconds": wrapper.load_time_seconds,
                    "download_size_mb": round(max(0.0, after_cache - before_cache), 2),
                    "determinism_10_repeat": consistent,
                    "metrics_full_450": compute_classification_metrics(
                        full_true, pred_labels, labels=LABELS_3, y_proba=pred_probs
                    ),
                    "metrics_test_split": compute_classification_metrics(
                        test_true, [pred_labels[i] for i in test_indices], labels=LABELS_3
                    ),
                    "bootstrap_ci": bootstrap_macro_f1_ci(full_true, pred_labels, labels=LABELS_3),
                    "resources": res_info,
                }
                # Collect error examples (up to 40 per model)
                errs = []
                for row, p in zip(full_rows, preds, strict=True):
                    if p.label != row["label"]:
                        errs.append(
                            {
                                "sample_id": row["sample_id"],
                                "text": row["text"],
                                "true": row["label"],
                                "pred": p.label,
                                "probs": p.probs,
                            }
                        )
                error_examples[spec_key] = errs[:40]
            else:
                # Binary-only model (Siebert): evaluate STRICTLY on pos/neg subset, NO fake neutral
                bin_idx = [i for i, lbl in enumerate(full_true) if lbl in LABELS_2]
                bt = [full_true[i] for i in bin_idx]
                bp = [pred_labels[i] for i in bin_idx]
                bprob = [pred_probs[i] for i in bin_idx]
                entry = {
                    "status": "completed_binary_only",
                    "hf_id": wrapper.hf_id,
                    "display_name": wrapper.display_name,
                    "three_class": False,
                    "license": spec["license"],
                    "id2label": wrapper.id2label,
                    "num_parameters": wrapper.num_parameters,
                    "load_time_seconds": wrapper.load_time_seconds,
                    "download_size_mb": round(max(0.0, after_cache - before_cache), 2),
                    "determinism_10_repeat": consistent,
                    "incompatibility_note": (
                        "Binary-only model (no neutral class). Neutral probabilities are NOT "
                        "fabricated; metrics below reflect the positive/negative subset only."
                    ),
                    "metrics_binary_subset": compute_classification_metrics(
                        bt, bp, labels=LABELS_2, y_proba=bprob
                    ),
                    "bootstrap_ci_binary": bootstrap_macro_f1_ci(bt, bp, labels=LABELS_2),
                    "resources": res_info,
                }

            results["models"][spec_key] = entry

            # Real 17-doc FinNews comparison: headline-only vs headline+excerpt
            fn_h = [p.label for p in wrapper.predict_batch(fn_headlines, batch_size=8)]
            fn_c = [p.label for p in wrapper.predict_batch(fn_combined, batch_size=8)]
            results["finnews_17_comparison"][spec_key] = [
                {"doc_id": d["id"], "headline_pred": h, "combined_pred": c}
                for d, h, c in zip(finnews_docs, fn_h, fn_c, strict=True)
            ]
            del wrapper
        except Exception as exc:
            print(f"ERROR evaluating {spec_key}: {exc}")
            results["models"][spec_key] = {
                "status": "failed",
                "display_name": spec["display_name"],
                "three_class": spec["three_class"],
                "error": f"{type(exc).__name__}: {exc}",
            }

    # 3. Model E: Gemini cloud baseline (honestly blocked if GEMINI_API_KEY is absent)
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        results["models"]["gemini_cloud"] = {
            "status": "blocked_no_api_key",
            "display_name": "Gemini (gemini-3.5-flash-lite)",
            "three_class": True,
            "license": "Google Gemini API free tier",
            "reason": (
                "GEMINI_API_KEY is not present in the local evaluation environment. "
                "The controlled structured-JSON Gemini evaluator is implemented and unit-tested "
                "in models.py; no Gemini scores were fabricated."
            ),
        }
    else:
        gw = GeminiSentimentWrapper(api_key=gemini_key)
        try:
            g_preds = []
            for txt in full_texts[:30]:
                g_preds.append(gw.predict_one(txt))
            g_labels = [p.label for p in g_preds]
            results["models"]["gemini_cloud"] = {
                "status": "completed_subset_30",
                "display_name": gw.display_name,
                "three_class": True,
                "license": gw.license,
                "metrics_subset_30": compute_classification_metrics(
                    full_true[:30], g_labels, labels=LABELS_3
                ),
                "prompt_tokens": gw.prompt_tokens,
                "output_tokens": gw.output_tokens,
            }
        except Exception as exc:
            results["models"]["gemini_cloud"] = {
                "status": "blocked_api_error",
                "display_name": gw.display_name,
                "three_class": True,
                "error": str(exc),
            }
        finally:
            gw.close()

    # 4. Pairwise McNemar + Holm-Bonferroni + paired bootstrap Macro F1 deltas
    model_keys = list(all_preds_full.keys())
    raw_pvals: list[float] = []
    pairs: list[dict[str, Any]] = []
    for i in range(len(model_keys)):
        for j in range(i + 1, len(model_keys)):
            ka, kb = model_keys[i], model_keys[j]
            mc = mcnemar_test(full_true, all_preds_full[ka], all_preds_full[kb])
            pb = paired_bootstrap_delta_macro_f1(
                full_true, all_preds_full[ka], all_preds_full[kb], labels=LABELS_3
            )
            raw_pvals.append(mc["p_value"])
            pairs.append(
                {
                    "model_a": ka,
                    "model_b": kb,
                    "mcnemar": mc,
                    "paired_bootstrap_delta_macro_f1": pb,
                }
            )
    if raw_pvals:
        adj = holm_bonferroni(raw_pvals)
        for pair, p_adj in zip(pairs, adj, strict=True):
            pair["mcnemar"]["p_value_holm"] = p_adj
    results["pairwise_comparisons"] = pairs

    # 5. Lexicon error examples
    lex_errs = []
    for row, p in zip(full_rows, lex_preds, strict=True):
        if p.label != row["label"]:
            lex_errs.append(
                {
                    "sample_id": row["sample_id"],
                    "text": row["text"],
                    "true": row["label"],
                    "pred": p.label,
                    "probs": p.probs,
                }
            )
    error_examples["existing_lexicon"] = lex_errs[:40]

    # 6. Charts & JSON outputs
    charts = make_charts(results)
    results["charts"] = charts
    (EVAL_DIR / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (EVAL_DIR / "error_analysis.json").write_text(
        json.dumps(error_examples, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"DONE! Charts={charts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
