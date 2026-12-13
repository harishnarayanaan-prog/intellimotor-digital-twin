"""Isolation Forest training, validation threshold tuning, and held-out evaluation.

Leakage prevention:
    - Train / Validation / Test splits are partitioned strictly by simulation run/seed.
    - StandardScaler and IsolationForest are fitted ONLY on normal training runs.
    - The anomaly score threshold is chosen ONLY on the validation runs.
    - Held-out test runs are evaluated once after threshold selection.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
from sklearn.preprocessing import StandardScaler

from app.domain.faults import FaultType
from app.ml.dataset import SimulatedRun, generate_synthetic_dataset
from app.ml.features import FEATURE_NAMES, build_feature_table

DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[2] / "models"


def build_default_run_splits() -> tuple[list[SimulatedRun], list[SimulatedRun], list[SimulatedRun], dict[str, Any]]:
    """Generate independent train, validation, and test runs using disjoint seed ranges."""
    fault_types = [ft for ft in FaultType if ft != FaultType.NORMAL]

    # Disjoint seed blocks: train (1000..), val (2000..), test (3000..)
    # Pre-registered 207-run split: 60 train normal, 62 val (20 normal + 42 fault), 85 test (25 normal + 60 fault)
    train_normal_seeds = list(range(1000, 1060))  # 60 normal runs
    val_normal_seeds = list(range(2000, 2020))    # 20 normal runs
    test_normal_seeds = list(range(3000, 3025))   # 25 normal runs

    val_fault_seeds = {
        ft: [2100 + idx * 20 + j for j in range(7)]
        for idx, ft in enumerate(fault_types)
    }
    test_fault_seeds = {
        ft: [3100 + idx * 20 + j for j in range(10)]
        for idx, ft in enumerate(fault_types)
    }

    train_runs, meta_train = generate_synthetic_dataset(train_normal_seeds, {})
    val_runs, meta_val = generate_synthetic_dataset(val_normal_seeds, val_fault_seeds)
    test_runs, meta_test = generate_synthetic_dataset(test_normal_seeds, test_fault_seeds)

    metadata = {
        "synthetic": True,
        "source": "simulated",
        "train_runs": meta_train["total_runs"],
        "val_runs": meta_val["total_runs"],
        "test_runs": meta_test["total_runs"],
    }
    return train_runs, val_runs, test_runs, metadata


def _verify_disjoint_runs(
    train_df: pd.DataFrame, val_df: pd.DataFrame, test_df: pd.DataFrame
) -> None:
    """Assert zero overlap of run_id or seed across train, validation, and test splits."""
    tr_runs = set(train_df["run_id"].unique())
    va_runs = set(val_df["run_id"].unique())
    te_runs = set(test_df["run_id"].unique())
    assert tr_runs.isdisjoint(va_runs), "Run leakage between train and val"
    assert tr_runs.isdisjoint(te_runs), "Run leakage between train and test"
    assert va_runs.isdisjoint(te_runs), "Run leakage between val and test"

    tr_seeds = set(train_df["seed"].unique())
    va_seeds = set(val_df["seed"].unique())
    te_seeds = set(test_df["seed"].unique())
    assert tr_seeds.isdisjoint(va_seeds), "Seed leakage between train and val"
    assert tr_seeds.isdisjoint(te_seeds), "Seed leakage between train and test"
    assert va_seeds.isdisjoint(te_seeds), "Seed leakage between val and test"


def train_and_evaluate(
    output_dir: Path | None = None,
    window_size: int = 20,
    stride: int = 10,
) -> dict[str, Any]:
    """Train IsolationForest on normal train runs, tune threshold on val, evaluate on test."""
    out_dir = output_dir or DEFAULT_MODEL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    t_gen_start = time.perf_counter()
    train_runs, val_runs, test_runs, dataset_meta = build_default_run_splits()
    gen_duration_s = time.perf_counter() - t_gen_start

    t_train_start = time.perf_counter()
    train_df = build_feature_table(train_runs, window_size=window_size, stride=stride)
    val_df = build_feature_table(val_runs, window_size=window_size, stride=stride)
    test_df = build_feature_table(test_runs, window_size=window_size, stride=stride)

    _verify_disjoint_runs(train_df, val_df, test_df)

    # Fit scaler and IsolationForest on NORMAL training windows ONLY
    train_normal_df = train_df[train_df["label"] == FaultType.NORMAL.value]
    x_train = train_normal_df[FEATURE_NAMES].to_numpy(dtype=np.float64)

    scaler = StandardScaler()
    x_train_scaled = scaler.fit_transform(x_train)

    model = IsolationForest(
        n_estimators=150,
        contamination=0.02,
        random_state=42,
    )
    model.fit(x_train_scaled)

    # Select threshold on VALIDATION split ONLY (higher score = more anomalous)
    x_val = scaler.transform(val_df[FEATURE_NAMES].to_numpy(dtype=np.float64))
    y_val = val_df["is_anomaly"].to_numpy(dtype=int)
    val_scores = -model.decision_function(x_val)

    candidates = np.linspace(
        float(np.min(val_scores)), float(np.max(val_scores)), num=200
    )
    best_thresh = 0.0
    best_val_f1 = -1.0
    for thr in candidates:
        preds = (val_scores >= thr).astype(int)
        score_f1 = float(f1_score(y_val, preds, zero_division=0))
        if score_f1 > best_val_f1:
            best_val_f1 = score_f1
            best_thresh = float(thr)

    # Evaluate once on HELD-OUT TEST split
    x_test = scaler.transform(test_df[FEATURE_NAMES].to_numpy(dtype=np.float64))
    y_test = test_df["is_anomaly"].to_numpy(dtype=int)
    test_scores = -model.decision_function(x_test)
    y_pred = (test_scores >= best_thresh).astype(int)

    cm = confusion_matrix(y_test, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
    precision = float(precision_score(y_test, y_pred, zero_division=0))
    recall = float(recall_score(y_test, y_pred, zero_division=0))
    f1 = float(f1_score(y_test, y_pred, zero_division=0))
    normal_fpr = float(fp / (tn + fp)) if (tn + fp) > 0 else 0.0
    train_eval_duration_s = time.perf_counter() - t_train_start

    per_fault_recall: dict[str, float] = {}
    for ft in FaultType:
        if ft == FaultType.NORMAL:
            continue
        mask = test_df["label"] == ft.value
        if int(mask.sum()) > 0:
            per_fault_recall[ft.value] = round(
                float(np.mean(y_pred[mask.to_numpy()] == 1)), 4
            )

    load_by_run = {r.run_id: r.load_percent for r in test_runs}
    prevalence_adjusted = _compute_prevalence_adjusted_metrics(
        test_df=test_df,
        y_test=y_test,
        y_pred=y_pred,
        seed=42,
        n_boot=1000,
    )
    fp_by_load = _compute_normal_fp_by_load(
        test_df=test_df,
        y_test=y_test,
        y_pred=y_pred,
        load_by_run=load_by_run,
    )

    bundle = {
        "scaler": scaler,
        "model": model,
        "threshold": best_thresh,
        "window_size": window_size,
        "stride": stride,
        "feature_names": FEATURE_NAMES,
        "source": "simulated",
        "synthetic": True,
    }
    model_path = out_dir / "isolation_forest.joblib"
    joblib.dump(bundle, model_path)

    report: dict[str, Any] = {
        "source": "simulated",
        "dataset_synthetic": True,
        "algorithm": "IsolationForest",
        "window_size": window_size,
        "stride": stride,
        "threshold": round(best_thresh, 6),
        "val_f1": round(best_val_f1, 4),
        "split_summary": {
            "train_runs": dataset_meta["train_runs"],
            "train_windows": int(len(train_normal_df)),
            "val_runs": dataset_meta["val_runs"],
            "val_windows": int(len(val_df)),
            "test_runs": dataset_meta["test_runs"],
            "test_windows": int(len(test_df)),
            "split_method": "disjoint_simulation_seeds",
        },
        "test_metrics": {
            "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "normal_fpr": round(normal_fpr, 4),
            "fp_per_1000_normal_windows": round(normal_fpr * 1000.0, 2),
            "per_fault_recall": per_fault_recall,
        },
        "prevalence_adjusted_metrics": prevalence_adjusted,
        "normal_fp_by_load_percent": fp_by_load,
        "runtime_seconds": {
            "dataset_generation_s": round(gen_duration_s, 3),
            "training_and_eval_s": round(train_eval_duration_s, 3),
        },
    }
    report_path = out_dir / "evaluation_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _compute_normal_fp_by_load(
    test_df: pd.DataFrame,
    y_test: np.ndarray,
    y_pred: np.ndarray,
    load_by_run: dict[str, float],
) -> dict[str, dict[str, Any]]:
    """Bucket normal test windows and false positives by simulation load_percent."""
    normal_mask = y_test == 0
    normal_df = test_df[normal_mask].copy()
    normal_df["load_percent"] = normal_df["run_id"].map(load_by_run)
    normal_df["is_fp"] = (y_pred[normal_mask] == 1).astype(int)

    buckets: dict[str, dict[str, Any]] = {}
    for load_val, grp in normal_df.groupby("load_percent", sort=True):
        n_win = int(len(grp))
        n_fp = int(grp["is_fp"].sum())
        buckets[f"{load_val:g}%"] = {
            "normal_windows": n_win,
            "false_positives": n_fp,
            "fpr": round(n_fp / n_win, 4) if n_win > 0 else 0.0,
        }
    return buckets


def _compute_prevalence_adjusted_metrics(
    test_df: pd.DataFrame,
    y_test: np.ndarray,
    y_pred: np.ndarray,
    seed: int = 42,
    n_boot: int = 1000,
) -> dict[str, Any]:
    """Run-level bootstrap resampling at 5% and 1% fault prevalence (no retraining)."""
    normal_runs = sorted(test_df.loc[y_test == 0, "run_id"].unique().tolist())
    fault_runs = sorted(test_df.loc[y_test == 1, "run_id"].unique().tolist())

    run_indices: dict[str, np.ndarray] = {}
    for rid in normal_runs + fault_runs:
        run_indices[rid] = np.flatnonzero((test_df["run_id"] == rid).to_numpy())

    def _ci(arr: list[float]) -> dict[str, float]:
        a = np.asarray(arr, dtype=np.float64)
        return {
            "mean": round(float(np.mean(a)), 4),
            "ci_95": [round(float(np.percentile(a, 2.5)), 4), round(float(np.percentile(a, 97.5)), 4)],
        }

    rng = np.random.default_rng(seed)
    results: dict[str, Any] = {
        "method": "run_level_bootstrap_1000_replicates_100_runs_per_replicate_seed_42",
        "scenarios": {},
    }
    for label, n_fault_runs in (("prevalence_5pct", 5), ("prevalence_1pct", 1)):
        n_norm_runs = 100 - n_fault_runs
        precs, recs, f1s, fp_per_1k = [], [], [], []
        for _ in range(n_boot):
            sampled_norm = rng.choice(normal_runs, size=n_norm_runs, replace=True)
            sampled_fault = rng.choice(fault_runs, size=n_fault_runs, replace=True)
            idx = np.concatenate([run_indices[r] for r in np.concatenate([sampled_norm, sampled_fault])])
            yt = y_test[idx]
            yp = y_pred[idx]
            cm = confusion_matrix(yt, yp, labels=[0, 1])
            tn, fp, _fn, _tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
            precs.append(float(precision_score(yt, yp, zero_division=0)))
            recs.append(float(recall_score(yt, yp, zero_division=0)))
            f1s.append(float(f1_score(yt, yp, zero_division=0)))
            fp_per_1k.append(float(fp / (tn + fp) * 1000.0) if (tn + fp) > 0 else 0.0)
        results["scenarios"][label] = {
            "fault_runs_per_100": n_fault_runs,
            "normal_runs_per_100": n_norm_runs,
            "precision": _ci(precs),
            "recall": _ci(recs),
            "f1": _ci(f1s),
            "fp_per_1000_normal_windows": _ci(fp_per_1k),
        }
    return results


def load_and_predict(
    model_path: Path, feature_matrix: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Load saved bundle from disk and return (anomaly_scores, binary_predictions)."""
    bundle = joblib.load(model_path)
    x_scaled = bundle["scaler"].transform(feature_matrix)
    scores = -bundle["model"].decision_function(x_scaled)
    preds = (scores >= float(bundle["threshold"])).astype(int)
    return scores, preds


if __name__ == "__main__":
    result = train_and_evaluate()
    print(json.dumps(result, indent=2))
