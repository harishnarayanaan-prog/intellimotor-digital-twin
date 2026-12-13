"""Tests for synthetic dataset generation, window features, run-split isolation, and Isolation Forest."""

from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient

from app.api.state import SimulationManager
from app.domain.faults import FaultType
from app.main import create_app
from app.ml.dataset import generate_synthetic_dataset
from app.ml.features import FEATURE_NAMES, build_feature_table
from app.ml.train import (
    _verify_disjoint_runs,
    build_default_run_splits,
    load_and_predict,
    train_and_evaluate,
)


def test_dataset_metadata_and_run_split_isolation() -> None:
    runs, meta = generate_synthetic_dataset(
        normal_seeds=[10, 11],
        fault_seeds_per_type={FaultType.OVERLOAD: [20], FaultType.PHASE_IMBALANCE: [30]},
        sample_rate_hz=10.0,
    )
    assert meta["synthetic"] is True
    assert meta["source"] == "simulated"
    assert len(runs) == 4
    assert all(r.synthetic is True and r.source == "simulated" for r in runs)

    train_runs, val_runs, test_runs, _ = build_default_run_splits()
    train_df = build_feature_table(train_runs, window_size=20, stride=10)
    val_df = build_feature_table(val_runs, window_size=20, stride=10)
    test_df = build_feature_table(test_runs, window_size=20, stride=10)

    _verify_disjoint_runs(train_df, val_df, test_df)
    assert not train_df.empty
    assert not val_df.empty
    assert not test_df.empty
    assert list(train_df[FEATURE_NAMES].columns) == FEATURE_NAMES
    assert np.all(np.isfinite(test_df[FEATURE_NAMES].to_numpy(dtype=float)))


def test_train_save_reload_predictions_match(tmp_path: Path) -> None:
    report = train_and_evaluate(output_dir=tmp_path, window_size=20, stride=10)
    model_path = tmp_path / "isolation_forest.joblib"
    report_path = tmp_path / "evaluation_report.json"

    assert model_path.exists()
    assert report_path.exists()
    assert report["dataset_synthetic"] is True
    assert report["source"] == "simulated"

    metrics = report["test_metrics"]
    assert 0.0 <= metrics["precision"] <= 1.0
    assert 0.0 <= metrics["recall"] <= 1.0
    assert 0.0 <= metrics["f1"] <= 1.0
    assert len(metrics["per_fault_recall"]) == 6
    assert "prevalence_5pct" in report["prevalence_adjusted_metrics"]["scenarios"]
    assert "prevalence_1pct" in report["prevalence_adjusted_metrics"]["scenarios"]
    assert "50%" in report["normal_fp_by_load_percent"]

    # Reload and verify identical scores & predictions on deterministic test windows
    _, _, test_runs, _ = build_default_run_splits()
    test_df = build_feature_table(test_runs, window_size=20, stride=10)
    x_test = test_df[FEATURE_NAMES].to_numpy(dtype=np.float64)

    scores_a, preds_a = load_and_predict(model_path, x_test)
    scores_b, preds_b = load_and_predict(model_path, x_test)
    assert np.allclose(scores_a, scores_b, atol=1e-12)
    assert np.array_equal(preds_a, preds_b)


def test_api_ml_status_with_saved_model(tmp_path: Path) -> None:
    train_and_evaluate(output_dir=tmp_path, window_size=20, stride=10)
    app = create_app(seed=42, sample_rate_hz=20.0, start_background_loop=False)
    app.state.sim_manager = SimulationManager(
        seed=42, sample_rate_hz=20.0, model_dir=tmp_path
    )
    with TestClient(app) as client:
        r = client.get("/api/ml/status")
        assert r.status_code == 200
        body = r.json()
        assert body["source"] == "simulated"
        assert body["model_loaded"] is True
        assert body["trained"] is True
        assert body["dataset_synthetic"] is True
        assert "confusion_matrix" in body["metrics"]
