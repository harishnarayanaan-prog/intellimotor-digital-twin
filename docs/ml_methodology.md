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
   - Partitioned **strictly by simulation run / seed** (207 synthetic runs total):
     - Train seeds: `1000–1059` (60 normal runs, 300 windows)
     - Validation seeds: `2000–2019` (20 normal) + `2100+` (42 fault runs, 7 per type across 6 types) = 62 runs, 310 windows
     - Held-out Test seeds: `3000–3024` (25 normal) + `3100+` (60 fault runs, 10 per type across 6 types) = 85 runs, 425 windows
   - `StandardScaler` and `IsolationForest(n_estimators=150, contamination=0.02, random_state=42)` are fitted **only** on the `normal` training windows.
   - Decision threshold on `-model.decision_function(X_scaled)` is tuned **only** on the validation split (`best threshold = -0.016384`, `val_f1 = 0.9882`).

## Observed Held-Out Test Evaluation

Command run: `D:\Projects\IntelliMotor\.venv\Scripts\python.exe -m app.ml.train` (dataset generation: `3.677 s`, training & eval: `0.866 s`)

| Metric | Baseline (80 runs) | Scaled Dataset (207 runs) |
|---|---:|---:|
| Confusion Matrix | `TN = 36, FP = 14, FN = 4, TP = 116` | `TN = 117, FP = 8, FN = 1, TP = 299` |
| Precision | `0.8923` | `0.9739` |
| Recall | `0.9667` | `0.9967` |
| F1 Score | `0.9280` | `0.9852` |
| Normal-Window FPR | — | `0.0640` (`8 / 125`) |
| `overload` recall | `1.0000` | `1.0000` |
| `bearing_degradation` recall | `1.0000` | `1.0000` |
| `rotor_imbalance` recall | `1.0000` | `1.0000` |
| `phase_imbalance` recall | `1.0000` | `1.0000` |
| `overheating` recall | `0.8500` | `1.0000` |
| `abnormal_vibration` recall | `0.9500` | `0.9800` |

## Limitations

- Unsupervised `IsolationForest` still produces `8` false positives across `125` normal test windows (`FPR = 0.0640`) on high-load normal runs and `1` false negative on `abnormal_vibration` (`0.9800` recall).
- Model artifacts (`backend/models/isolation_forest.joblib` and `evaluation_report.json`) are stored locally (gitignored) and regenerated deterministically via `python -m app.ml.train`.
