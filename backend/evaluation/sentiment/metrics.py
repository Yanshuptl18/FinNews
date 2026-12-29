"""Evaluation metrics, calibration, paired bootstrap CIs, McNemar test, and leakage checks."""

from __future__ import annotations

import hashlib
import math
import random
import re
from collections import Counter
from typing import Any

LABELS_3: tuple[str, ...] = ("positive", "negative", "neutral")
LABELS_2: tuple[str, ...] = ("positive", "negative")

_NORM_RE = re.compile(r"[^a-z0-9]+")


def normalize_for_dedup(text: str) -> str:
    return _NORM_RE.sub(" ", text.lower()).strip()


def text_fingerprint(text: str) -> str:
    return hashlib.sha256(normalize_for_dedup(text).encode("utf-8")).hexdigest()[:16]


def check_duplicates_and_leakage(
    splits: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Detect exact/normalized duplicates within and across train/val/test splits."""
    within_dups: dict[str, int] = {}
    split_fps: dict[str, set[str]] = {}
    for split_name, rows in splits.items():
        seen: set[str] = set()
        dups = 0
        for row in rows:
            fp = text_fingerprint(str(row.get("text", "")))
            if fp in seen:
                dups += 1
            seen.add(fp)
        within_dups[split_name] = dups
        split_fps[split_name] = seen

    cross_overlaps: dict[str, int] = {}
    names = list(split_fps.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            cross_overlaps[f"{a}__{b}"] = len(split_fps[a] & split_fps[b])

    return {
        "within_split_duplicates": within_dups,
        "cross_split_overlaps": cross_overlaps,
        "leakage_detected": any(v > 0 for v in cross_overlaps.values()),
    }


def confusion_matrix_dict(
    y_true: list[str],
    y_pred: list[str],
    labels: tuple[str, ...] = LABELS_3,
) -> dict[str, dict[str, int]]:
    matrix: dict[str, dict[str, int]] = {
        true_lbl: {pred_lbl: 0 for pred_lbl in labels} for true_lbl in labels
    }
    for t, p in zip(y_true, y_pred, strict=True):
        if t in matrix and p in matrix[t]:
            matrix[t][p] += 1
    return matrix


def _safe_div(num: float, den: float) -> float:
    return num / den if den > 0 else 0.0


def compute_classification_metrics(
    y_true: list[str],
    y_pred: list[str],
    *,
    labels: tuple[str, ...] = LABELS_3,
    y_proba: list[dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Compute full exact classification + optional probability/calibration metrics."""
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have equal length.")
    if not y_true:
        raise ValueError("Cannot compute metrics on an empty dataset.")
    unknown_true = set(y_true) - set(labels)
    unknown_pred = set(y_pred) - set(labels)
    if unknown_true:
        raise ValueError(f"Unknown ground-truth label(s): {sorted(unknown_true)}")
    if unknown_pred:
        raise ValueError(f"Unknown predicted label(s): {sorted(unknown_pred)}")

    n = len(y_true)
    cm = confusion_matrix_dict(y_true, y_pred, labels)
    correct = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == p)
    accuracy = correct / n

    per_class: dict[str, dict[str, Any]] = {}
    precs: list[float] = []
    recs: list[float] = []
    f1s: list[float] = []
    supports: list[int] = []
    for lbl in labels:
        tp = cm[lbl][lbl]
        fp = sum(cm[other][lbl] for other in labels if other != lbl)
        fn = sum(cm[lbl][other] for other in labels if other != lbl)
        support = sum(cm[lbl].values())
        prec = _safe_div(tp, tp + fp)
        rec = _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * prec * rec, prec + rec)
        per_class[lbl] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "support": support,
        }
        precs.append(prec)
        recs.append(rec)
        f1s.append(f1)
        supports.append(support)

    macro_precision = sum(precs) / len(labels)
    macro_recall = sum(recs) / len(labels)
    macro_f1 = sum(f1s) / len(labels)
    weighted_f1 = _safe_div(
        sum(f * s for f, s in zip(f1s, supports, strict=True)),
        sum(supports),
    )

    # Multi-class Matthews Correlation Coefficient (Gorodkin generalization).
    c_val = float(correct)
    s_val = float(n)
    t_k = [sum(cm[lbl].values()) for lbl in labels]
    p_k = [sum(cm[other][lbl] for other in labels) for lbl in labels]
    num = (c_val * s_val) - sum(t * p for t, p in zip(t_k, p_k, strict=True))
    den_left = math.sqrt(max(0.0, s_val**2 - sum(p**2 for p in p_k)))
    den_right = math.sqrt(max(0.0, s_val**2 - sum(t**2 for t in t_k)))
    mcc = _safe_div(num, den_left * den_right)

    result: dict[str, Any] = {
        "n_samples": n,
        "labels": list(labels),
        "accuracy": round(accuracy, 4),
        "macro_precision": round(macro_precision, 4),
        "macro_recall": round(macro_recall, 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_f1": round(weighted_f1, 4),
        "balanced_accuracy": round(macro_recall, 4),
        "mcc": round(mcc, 4),
        "per_class": per_class,
        "confusion_matrix": cm,
        "predicted_distribution": dict(Counter(y_pred)),
        "true_distribution": dict(Counter(y_true)),
    }

    if y_proba is not None and len(y_proba) == n:
        prob_metrics = _compute_probability_metrics(y_true, y_proba, labels)
        result.update(prob_metrics)
    else:
        result["roc_auc_ovr"] = None
        result["log_loss"] = None
        result["brier_score"] = None
        result["ece"] = None

    return result


def _compute_probability_metrics(
    y_true: list[str],
    y_proba: list[dict[str, float]],
    labels: tuple[str, ...],
) -> dict[str, float | None]:
    eps = 1e-12
    n = len(y_true)
    # Log loss & multi-class Brier score
    ll_sum = 0.0
    brier_sum = 0.0
    confs: list[float] = []
    accs: list[float] = []
    for t, probs in zip(y_true, y_proba, strict=True):
        p_vec = [max(eps, min(1.0, float(probs.get(lbl, 0.0)))) for lbl in labels]
        norm = sum(p_vec)
        p_vec = [p / norm for p in p_vec]
        t_idx = labels.index(t)
        ll_sum += -math.log(max(eps, p_vec[t_idx]))
        brier_sum += sum(
            (p_vec[i] - (1.0 if i == t_idx else 0.0)) ** 2 for i in range(len(labels))
        )
        pred_idx = max(range(len(labels)), key=lambda i: p_vec[i])
        confs.append(p_vec[pred_idx])
        accs.append(1.0 if pred_idx == t_idx else 0.0)

    # Expected Calibration Error (10 equal-width bins)
    bins = 10
    ece = 0.0
    for b in range(bins):
        lo = b / bins
        hi = (b + 1) / bins
        in_bin = [
            (c, a)
            for c, a in zip(confs, accs, strict=True)
            if (lo <= c < hi) or (b == bins - 1 and c == 1.0)
        ]
        if in_bin:
            avg_conf = sum(c for c, _ in in_bin) / len(in_bin)
            avg_acc = sum(a for _, a in in_bin) / len(in_bin)
            ece += (len(in_bin) / n) * abs(avg_acc - avg_conf)

    # One-vs-rest ROC-AUC via Mann-Whitney U rank formula (no extra deps required).
    aucs: list[float] = []
    for lbl in labels:
        pos_scores = [
            float(probs.get(lbl, 0.0))
            for t, probs in zip(y_true, y_proba, strict=True)
            if t == lbl
        ]
        neg_scores = [
            float(probs.get(lbl, 0.0))
            for t, probs in zip(y_true, y_proba, strict=True)
            if t != lbl
        ]
        if not pos_scores or not neg_scores:
            continue
        wins = 0.0
        for ps in pos_scores:
            for ns in neg_scores:
                if ps > ns:
                    wins += 1.0
                elif ps == ns:
                    wins += 0.5
        aucs.append(wins / (len(pos_scores) * len(neg_scores)))

    return {
        "roc_auc_ovr": round(sum(aucs) / len(aucs), 4) if aucs else None,
        "log_loss": round(ll_sum / n, 4),
        "brier_score": round(brier_sum / n, 4),
        "ece": round(ece, 4),
    }


def _fast_macro_f1(y_true: list[str], y_pred: list[str], labels: tuple[str, ...]) -> float:
    f1s: list[float] = []
    for lbl in labels:
        tp = fp = fn = 0
        for t, p in zip(y_true, y_pred, strict=True):
            if t == lbl and p == lbl:
                tp += 1
            elif t != lbl and p == lbl:
                fp += 1
            elif t == lbl and p != lbl:
                fn += 1
        prec = _safe_div(tp, tp + fp)
        rec = _safe_div(tp, tp + fn)
        f1s.append(_safe_div(2 * prec * rec, prec + rec))
    return sum(f1s) / len(labels)


def bootstrap_macro_f1_ci(
    y_true: list[str],
    y_pred: list[str],
    *,
    labels: tuple[str, ...] = LABELS_3,
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """Stratified bootstrap 95% confidence interval for Macro F1."""
    rng = random.Random(seed)
    by_class: dict[str, list[int]] = {lbl: [] for lbl in labels}
    for idx, t in enumerate(y_true):
        by_class[t].append(idx)

    samples: list[float] = []
    for _ in range(n_bootstrap):
        indices: list[int] = []
        for lbl in labels:
            pool = by_class[lbl]
            if pool:
                indices.extend(rng.choices(pool, k=len(pool)))
        bt = [y_true[i] for i in indices]
        bp = [y_pred[i] for i in indices]
        samples.append(_fast_macro_f1(bt, bp, labels))
    samples.sort()
    lo_idx = int(0.025 * (n_bootstrap - 1))
    hi_idx = int(0.975 * (n_bootstrap - 1))
    return {
        "n_bootstrap": n_bootstrap,
        "point_estimate": round(_fast_macro_f1(y_true, y_pred, labels), 4),
        "ci_95_low": round(samples[lo_idx], 4),
        "ci_95_high": round(samples[hi_idx], 4),
    }


def paired_bootstrap_delta_macro_f1(
    y_true: list[str],
    pred_a: list[str],
    pred_b: list[str],
    *,
    labels: tuple[str, ...] = LABELS_3,
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """Paired stratified bootstrap 95% CI for MacroF1(A) - MacroF1(B)."""
    rng = random.Random(seed)
    by_class: dict[str, list[int]] = {lbl: [] for lbl in labels}
    for idx, t in enumerate(y_true):
        by_class[t].append(idx)

    deltas: list[float] = []
    for _ in range(n_bootstrap):
        indices: list[int] = []
        for lbl in labels:
            pool = by_class[lbl]
            if pool:
                indices.extend(rng.choices(pool, k=len(pool)))
        bt = [y_true[i] for i in indices]
        ba = [pred_a[i] for i in indices]
        bb = [pred_b[i] for i in indices]
        deltas.append(_fast_macro_f1(bt, ba, labels) - _fast_macro_f1(bt, bb, labels))
    deltas.sort()
    lo_idx = int(0.025 * (n_bootstrap - 1))
    hi_idx = int(0.975 * (n_bootstrap - 1))
    point = _fast_macro_f1(y_true, pred_a, labels) - _fast_macro_f1(y_true, pred_b, labels)
    return {
        "delta_point": round(point, 4),
        "ci_95_low": round(deltas[lo_idx], 4),
        "ci_95_high": round(deltas[hi_idx], 4),
        "significant_at_95": (deltas[lo_idx] > 0.0) or (deltas[hi_idx] < 0.0),
    }


def mcnemar_test(
    y_true: list[str],
    pred_a: list[str],
    pred_b: list[str],
) -> dict[str, Any]:
    """Exact two-sided binomial McNemar's test comparing paired classifier accuracy."""
    b = 0  # A correct, B wrong
    c = 0  # A wrong, B correct
    for t, pa, pb in zip(y_true, pred_a, pred_b, strict=True):
        a_ok = pa == t
        b_ok = pb == t
        if a_ok and not b_ok:
            b += 1
        elif b_ok and not a_ok:
            c += 1
    discordant = b + c
    if discordant == 0:
        return {"a_only_correct": b, "b_only_correct": c, "p_value": 1.0}
    k = min(b, c)
    # Exact two-sided binomial tail probability with p = 0.5
    tail = sum(math.comb(discordant, i) for i in range(k + 1)) / (2.0**discordant)
    p_value = min(1.0, 2.0 * tail)
    return {
        "a_only_correct": b,
        "b_only_correct": c,
        "discordant": discordant,
        "p_value": round(p_value, 6),
    }


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Apply Holm-Bonferroni step-down family-wise error correction."""
    m = len(p_values)
    indexed = sorted(enumerate(p_values), key=lambda pair: pair[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, pval) in enumerate(indexed):
        corr = min(1.0, pval * (m - rank))
        running_max = max(running_max, corr)
        adjusted[orig_idx] = round(running_max, 6)
    return adjusted
