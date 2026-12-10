"""Windowed time-series feature engineering for simulated motor telemetry."""

from __future__ import annotations

from typing import Sequence
import numpy as np
import pandas as pd

from app.ml.dataset import SimulatedRun
from app.schemas.telemetry import TelemetryFrame

FEATURE_NAMES: list[str] = [
    "line_current_mean",
    "line_current_std",
    "line_current_min",
    "line_current_max",
    "line_current_rms",
    "current_unbalance_mean",
    "current_unbalance_max",
    "speed_rpm_mean",
    "speed_rpm_std",
    "slip_mean",
    "power_factor_mean",
    "efficiency_mean",
    "vibration_rms_mean",
    "vibration_rms_std",
    "vibration_rms_max",
    "vib_1x_mean",
    "vib_hf_bearing_mean",
    "vib_torque_ripple_mean",
    "vib_broadband_mean",
    "winding_temp_mean",
    "winding_temp_slope_c_per_s",
    "bearing_temp_mean",
    "bearing_temp_slope_c_per_s",
]


def _linear_slope(times_s: np.ndarray, values: np.ndarray) -> float:
    """Compute least-squares linear slope d(value)/dt over a window."""
    t_centered = times_s - np.mean(times_s)
    denom = float(np.sum(t_centered * t_centered))
    if denom <= 1e-12:
        return 0.0
    v_centered = values - np.mean(values)
    return float(np.sum(t_centered * v_centered) / denom)


def extract_window_features(frames: Sequence[TelemetryFrame]) -> np.ndarray:
    """Extract fixed-window statistical, electrical, thermal-slope, and vibration features."""
    if len(frames) < 2:
        raise ValueError(f"Window must contain at least 2 frames, got {len(frames)}")

    times = np.array([f.sim_time_s for f in frames], dtype=np.float64)
    currents = np.array([f.line_current_a for f in frames], dtype=np.float64)
    unbal = np.array([f.current_unbalance_percent for f in frames], dtype=np.float64)
    speeds = np.array([f.speed_rpm for f in frames], dtype=np.float64)
    slips = np.array([f.slip for f in frames], dtype=np.float64)
    pfs = np.array([f.power_factor for f in frames], dtype=np.float64)
    effs = np.array([f.efficiency for f in frames], dtype=np.float64)
    vibs = np.array([f.vibration_rms_mm_s for f in frames], dtype=np.float64)
    vib_1x = np.array([f.vibration_bands_mm_s.one_x_mm_s for f in frames], dtype=np.float64)
    vib_hf = np.array([f.vibration_bands_mm_s.high_freq_bearing_mm_s for f in frames], dtype=np.float64)
    vib_tr = np.array([f.vibration_bands_mm_s.torque_ripple_mm_s for f in frames], dtype=np.float64)
    vib_bb = np.array([f.vibration_bands_mm_s.broadband_mm_s for f in frames], dtype=np.float64)
    w_temps = np.array([f.winding_temp_c for f in frames], dtype=np.float64)
    b_temps = np.array([f.bearing_temp_c for f in frames], dtype=np.float64)

    feats = np.array(
        [
            float(np.mean(currents)),
            float(np.std(currents)),
            float(np.min(currents)),
            float(np.max(currents)),
            float(np.sqrt(np.mean(currents * currents))),
            float(np.mean(unbal)),
            float(np.max(unbal)),
            float(np.mean(speeds)),
            float(np.std(speeds)),
            float(np.mean(slips)),
            float(np.mean(pfs)),
            float(np.mean(effs)),
            float(np.mean(vibs)),
            float(np.std(vibs)),
            float(np.max(vibs)),
            float(np.mean(vib_1x)),
            float(np.mean(vib_hf)),
            float(np.mean(vib_tr)),
            float(np.mean(vib_bb)),
            float(np.mean(w_temps)),
            _linear_slope(times, w_temps),
            float(np.mean(b_temps)),
            _linear_slope(times, b_temps),
        ],
        dtype=np.float64,
    )
    return feats


def build_feature_table(
    runs: Sequence[SimulatedRun],
    window_size: int = 20,
    stride: int = 10,
) -> pd.DataFrame:
    """Slice each SimulatedRun independently into fixed windows (no cross-run windows)."""
    if window_size < 2 or stride < 1:
        raise ValueError("window_size must be >= 2 and stride >= 1")

    rows: list[dict[str, object]] = []
    for run in runs:
        n = len(run.frames)
        for start in range(0, n - window_size + 1, stride):
            window = run.frames[start : start + window_size]
            vec = extract_window_features(window)
            row: dict[str, object] = {
                "run_id": run.run_id,
                "seed": run.seed,
                "label": run.label,
                "is_anomaly": 0 if run.label == "normal" else 1,
                "source": run.source,
                "synthetic": run.synthetic,
            }
            for name, val in zip(FEATURE_NAMES, vec, strict=True):
                row[name] = float(val)
            rows.append(row)

    return pd.DataFrame(rows)
