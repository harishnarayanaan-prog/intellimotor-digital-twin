"""Pure reporting helpers for recall intervals and prevalence-adjusted confusion matrices."""

from __future__ import annotations

import math

import numpy as np


def wilson_ci(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Return 95% Wilson score confidence interval (lo, hi) for binomial proportion."""
    if total <= 0:
        raise ValueError("total must be positive")
    if not (0 <= successes <= total):
        raise ValueError("successes must satisfy 0 <= successes <= total")
    p = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def compute_prevalence_adjusted_metrics(
    *,
    tp: int,
    fp: int,
    fn: int,
    tn: int,
    target_prevalence: float,
) -> dict[str, float]:
    """Adjust precision and F1 for a target fault prevalence using fixed TPR and FPR.

    Recall (TPR = tp / (tp + fn)) and false-positive rate (FPR = fp / (fp + tn)) are
    intrinsic to the detector and invariant to fault prevalence.
    """
    if not (0.0 < target_prevalence < 1.0):
        raise ValueError("target_prevalence must be strictly between 0 and 1")
    pos = tp + fn
    neg = fp + tn
    if pos <= 0 or neg <= 0:
        raise ValueError("Both positive and negative counts must be positive")

    tpr = tp / pos
    fpr = fp / neg
    num = tpr * target_prevalence
    den = num + fpr * (1.0 - target_prevalence)
    precision = num / den if den > 0.0 else 0.0
    f1 = (2.0 * precision * tpr / (precision + tpr)) if (precision + tpr) > 0.0 else 0.0
    return {
        "prevalence": target_prevalence,
        "recall": round(tpr, 4),
        "precision": round(precision, 4),
        "f1": round(f1, 4),
        "fp_per_1000_normal": round(fpr * 1000.0, 2),
    }


def bootstrap_fault_run_recall(
    fault_run_tp_fn: list[tuple[int, int]],
    *,
    seed: int = 42,
    n_boot: int = 1000,
) -> dict[str, object]:
    """Run-level bootstrap 95% CI for recall across fault simulation runs."""
    if not fault_run_tp_fn:
        raise ValueError("fault_run_tp_fn must not be empty")
    total_tp = sum(tp for tp, _ in fault_run_tp_fn)
    total_fn = sum(fn for _, fn in fault_run_tp_fn)
    point = total_tp / (total_tp + total_fn)

    rng = np.random.default_rng(seed)
    n = len(fault_run_tp_fn)
    arr = np.asarray(fault_run_tp_fn, dtype=np.float64)
    recalls: list[float] = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        sample = arr[idx]
        tp_s = float(sample[:, 0].sum())
        fn_s = float(sample[:, 1].sum())
        recalls.append(tp_s / (tp_s + fn_s) if (tp_s + fn_s) > 0 else 0.0)

    lo = float(np.percentile(recalls, 2.5))
    hi = float(np.percentile(recalls, 97.5))
    return {
        "recall": round(point, 4),
        "ci_95": [round(lo, 4), round(hi, 4)],
    }
