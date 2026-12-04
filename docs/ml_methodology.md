# ML Anomaly Detection Methodology (`backend/app/ml/`)

> **Synthetic Dataset Notice:** All training, validation, and test samples are generated exclusively by the seeded software simulator (`"synthetic": true`, `"source": "simulated"`). Metrics reflect performance on this synthetic digital twin, not real industrial hardware.

## Pipeline Overview

1. **Synthetic Dataset Generator (`dataset.py`):**
   - Runs `MotorSimulator` across disjoint seed ranges for `normal` and all 6 fault types across varied shaft loads (`50%`, `65%`, `80%`, `95%`, `105%`) and fault severities (`0.45`, `0.65`, `0.85`, `1.0`).
   - Tags every run and metadata record with `"synthetic": true` and `"source": "simulated"`.
2. **Windowed Feature Engineering (`features.py`):**
   - Slices each simulation run independently using fixed 20-sample windows (`2.0 s` at `10 Hz`, stride `10`), never crossing run boundaries.
   - Extracts **23 features**: mean/std/min/max/RMS of line current, mean/max current unbalance %, mean/std rotor speed, mean slip, mean PF, mean efficiency, mean/std/max total vibration RMS, mean vibration band components ($1\times$, HF bearing, torque ripple, broadband), and mean + least-squares linear slope ($dT/dt$) for winding and bearing temperatures.
3. **Leakage-Free Split Strategy (`train.py`):**
   - Partitioned **strictly by simulation run / seed**:
     - Train seeds: `1000–1019` (20 normal runs, 100 windows)
     - Validation seeds: `2000–2007` (8 normal) + `2100+` (18 fault runs across 6 types) = 26 runs, 130 windows
     - Held-out Test seeds: `3000–3009` (10 normal) + `3100+` (24 fault runs across 6 types) = 34 runs, 170 windows
   - `StandardScaler` and `IsolationForest(n_estimators=150, contamination=0.02, random_state=42)` are fitted **only** on the `normal` training windows.
   - Decision threshold on `-model.decision_function(X_scaled)` is tuned **only** on the validation split (`best threshold = -0.036933`, `val_f1 = 0.9508`).

## Observed Held-Out Test Evaluation

Command run: `D:\Projects\IntelliMotor\.venv\Scripts\python.exe -m app.ml.train`

| Metric | Observed Result (Held-Out Test Runs) |
|---|---:|
| Confusion Matrix | `TN = 36`, `FP = 14`, `FN = 4`, `TP = 116` |
| Precision | `0.8923` |
| Recall | `0.9667` |
| F1 Score | `0.9280` |
| `overload` recall | `1.0000` |
| `bearing_degradation` recall | `1.0000` |
| `rotor_imbalance` recall | `1.0000` |
| `phase_imbalance` recall | `1.0000` |
| `overheating` recall | `0.8500` |
| `abnormal_vibration` recall | `0.9500` |

## Limitations

- Unsupervised `IsolationForest` achieves `0.85` recall on `overheating` because low-severity (`0.45`) early thermal windows overlap with high-load normal winding temperatures (`FP = 14` on high-load normal runs).
- Model artifacts (`backend/models/isolation_forest.joblib` and `evaluation_report.json`) are stored locally (gitignored) and regenerated deterministically via `python -m app.ml.train`.
