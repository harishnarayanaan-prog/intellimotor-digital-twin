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

Command run: `..\.venv\Scripts\python.exe -m app.ml.train` (dataset generation: `3.621 s`, training & eval: `0.905 s`)

Note: The raw held-out test set is **synthetic and fault-heavy** (`125` normal windows, `300` fault windows — `70.6%` fault windows), which inflates precision and F1 compared to low-prevalence operation.

| Metric | Baseline (80 runs) | Scaled Dataset (207 runs, raw 70.6% fault) |
|---|---:|---:|
| Confusion Matrix | `TN = 36, FP = 14, FN = 4, TP = 116` | `TN = 117, FP = 8, FN = 1, TP = 299` |
| Precision | `0.8923` | `0.9739` |
| Recall (`299 / 300` fault windows) | `0.9667` | `0.9967` (Wilson 95% CI `[0.9814, 0.9994]`; run-level bootstrap 95% CI `[0.9900, 1.0000]`) |
| F1 Score | `0.9280` | `0.9852` |
| Normal-Window FPR | — | `0.0640` (`8 / 125`, `64.0` FPs / 1000 normal windows) |
| `overload` recall | `1.0000` | `1.0000` |
| `bearing_degradation` recall | `1.0000` | `1.0000` |
| `rotor_imbalance` recall | `1.0000` | `1.0000` |
| `phase_imbalance` recall | `1.0000` | `1.0000` |
| `overheating` recall | `0.8500` | `1.0000` |
| `abnormal_vibration` recall | `0.9500` | `0.9800` |

### Prevalence-Adjusted Evaluation (Same Model, No Retraining)

Recall (`0.9967`, `299 / 300`; Wilson 95% CI `[0.9814, 0.9994]`; run-level bootstrap 95% CI `[0.9900, 1.0000]`) is an intrinsic property of the detector on fault windows and **does not change with fault prevalence**. Precision and F1 depend strongly on prevalence via Bayes' rule:

$$\text{Precision}(p) = \frac{\text{TPR} \cdot p}{\text{TPR} \cdot p + \text{FPR} \cdot (1 - p)}$$

Both analytic prevalence adjustment (`app/ml/reporting.py`) and run-level bootstrap resampling (`1000` replicates, fixed seed `42`, `100` runs/replicate) over the frozen held-out test runs using the exact same `IsolationForest` and validation threshold (`-0.016384`) yield:

| Prevalence Scenario | Precision (bootstrap mean, 95% CI; analytic) | F1 (bootstrap mean, 95% CI; analytic) | FP / 1000 Normal Windows (mean, 95% CI) |
|---|---:|---:|---:|
| **5% fault runs** (`5` fault + `95` normal) | `0.4518` (`[0.3731, 0.5435]`; analytic `0.4504`) | `0.6206` (`[0.5435, 0.7042]`; analytic `0.6205`) | `64.70` (`[44.21, 86.37]`; raw `64.0`) |
| **1% fault runs** (`1` fault + `99` normal) | `0.1385` (`[0.1020, 0.1852]`; analytic `0.1359`) | `0.2426` (`[0.1852, 0.3125]`; analytic `0.2392`) | `64.14` (`[44.44, 86.87]`; raw `64.0`) |

### False Positives by Shaft Load Percentage (Normal Test Windows)

| Load Setpoint | Normal Windows | False Positives | FPR |
|---|---:|---:|---:|
| `50%` | `25` | `5` | `0.2000` |
| `65%` | `25` | `0` | `0.0000` |
| `80%` | `25` | `1` | `0.0400` |
| `95%` | `25` | `1` | `0.0400` |
| `105%` | `25` | `1` | `0.0400` |

> **Small-sample observation:** `5` of the `8` normal-window false positives occurred in the `50%` load bucket (`25` windows) while the other four buckets (`65%`, `80%`, `95%`, `105%`) had `0–1` false positives each (`25` windows per bucket). With only `25` windows per bucket (`8` FPs total), this is recorded as an empirical observation rather than a causal claim.

## Limitations

- Unsupervised `IsolationForest` produces `8` false positives across `125` normal test windows (`FPR = 0.0640`; `5/8` observed at `50%` load, `0–1` in other buckets — small-sample observation) and `1` false negative on `abnormal_vibration` (`0.9800` recall).
- At realistic low fault prevalences (5% and 1%), a `6.4%` normal-window false-positive rate sharply reduces precision (`0.4518` at 5%, `0.1385` at 1%). This is a baseline on synthetic data, not a deployable detector.
- Model artifacts (`backend/models/isolation_forest.joblib` and `evaluation_report.json`) are stored locally (gitignored) and regenerated deterministically via `python -m app.ml.train`.
