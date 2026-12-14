"""Parametrized tests for prevalence-adjusted reporting and recall confidence intervals."""

from __future__ import annotations

import pytest

from app.ml.reporting import (
    bootstrap_fault_run_recall,
    compute_prevalence_adjusted_metrics,
    wilson_ci,
)


@pytest.mark.parametrize(
    "tp,fp,fn,tn,prev,exp_prec,exp_rec,exp_f1,exp_fp1k",
    [
        # Hand-computed: TPR=1.0, FPR=0.1; at prev=0.5 -> P = 1*0.5 / (0.5 + 0.1*0.5) = 0.9091
        pytest.param(10, 10, 0, 90, 0.50, 0.9091, 1.0, 0.9524, 100.0, id="tpr1_fpr0.1_p50"),
        # Hand-computed: TPR=0.8 (80/100), FPR=0.05 (5/100); at prev=0.05:
        # P = (0.8*0.05) / (0.8*0.05 + 0.05*0.95) = 0.04 / 0.0875 = 0.4571
        # F1 = 2*0.45714*0.8 / (0.45714+0.8) = 0.5818
        pytest.param(80, 5, 20, 95, 0.05, 0.4571, 0.8, 0.5818, 50.0, id="tpr0.8_fpr0.05_p5"),
        # Hand-computed: at prev=0.01 with TPR=0.8, FPR=0.05:
        # P = (0.8*0.01) / (0.8*0.01 + 0.05*0.99) = 0.008 / 0.0575 = 0.1391
        # F1 = 2*0.13913*0.8 / (0.13913+0.8) = 0.2370
        pytest.param(80, 5, 20, 95, 0.01, 0.1391, 0.8, 0.2370, 50.0, id="tpr0.8_fpr0.05_p1"),
    ],
)
def test_prevalence_adjusted_metrics_hand_computed(
    tp: int,
    fp: int,
    fn: int,
    tn: int,
    prev: float,
    exp_prec: float,
    exp_rec: float,
    exp_f1: float,
    exp_fp1k: float,
) -> None:
    res = compute_prevalence_adjusted_metrics(
        tp=tp, fp=fp, fn=fn, tn=tn, target_prevalence=prev
    )
    assert res["precision"] == exp_prec
    assert res["recall"] == exp_rec
    assert res["f1"] == exp_f1
    assert res["fp_per_1000_normal"] == exp_fp1k


def test_recall_intervals_contain_point_estimate() -> None:
    lo, hi = wilson_ci(299, 300)
    point = round(299 / 300, 4)
    assert lo <= point <= hi

    runs = [(5, 0)] * 59 + [(4, 1)]
    boot = bootstrap_fault_run_recall(runs, seed=42, n_boot=1000)
    assert boot["recall"] == point
    assert boot["ci_95"][0] <= boot["recall"] <= boot["ci_95"][1]
