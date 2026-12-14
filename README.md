# IntelliMotor — 3-Phase Induction Motor Digital Twin

> **SIMULATED DATA DISCLAIMER:** IntelliMotor is a **software-only** digital twin. Every telemetry message carries `"source": "simulated"`, the dashboard displays a persistent **SIMULATED DATA — NO HARDWARE** badge, and ML datasets are marked `"synthetic": true`. No physical motor or sensor hardware is attached, and no results represent real hardware measurements.

## Features

- **Pure Electromechanical Motor Model:** Rated 4.0 kW / 400 V / 50 Hz / 4-pole illustrative defaults (`1440 rpm`, `~8.5 A`, `PF 0.82`, `η 0.83`), computing synchronous speed, slip, apparent/active/reactive power, mechanical power, shaft torque, and phase current unbalance with strict input validation.
- **Deterministic Seeded Simulator (`10 Hz` default):** Uses `numpy.random.Generator` for reproducible trajectories across `STOPPED → STARTING → RUNNING → STOPPING` states, startup current inrush, shaft load response (`0–120%`), first-order winding/bearing thermal ODEs, and speed/load-scaled vibration RMS.
- **All 6 Fault Modes + `normal`:** `overload` (up to 140% load + protective trip if $>125\%$ rated for $>10\text{ s}$), `bearing_degradation`, `rotor_imbalance`, `phase_imbalance` (up to ~20% per-phase divergence), `overheating` (impaired cooling $R_{\text{th}}$), and `abnormal_vibration` (broadband load-independent vibration).
- **FastAPI REST + WebSocket API:** `asyncio.Lock`-protected simulator ownership, Pydantic v2 validation (`422` invalid input, `409` invalid state transition, `404` unknown fault), CORS restricted to the local Vite origin, and `WS /ws/telemetry` streaming.
- **ML Anomaly Detection Baseline (Synthetic):** Multi-seed dataset generator, 23 fixed-window features, leakage-free split by simulation run/seed, `IsolationForest` fitted on normal training runs only, validation-tuned threshold, held-out test metrics, and `GET /api/ml/status`.
- **Interactive React + TypeScript Dashboard:** Live RPM gauge, 3-phase current & power/torque cards, thermal & vibration alarms (`120 °C` winding, `90 °C` bearing), Recharts rolling trends, fault injector, control panel, ML status panel, and automatic `>2 s` stale-data / reconnect handling.

## Project Structure

- `backend/` — FastAPI app, domain physics modules, ML pipeline, and pytest suite (`requirements.txt` pinned for Python `3.14.3`).
- `frontend/` — React + TypeScript + Vite + Tailwind CSS + Recharts + Vitest/RTL dashboard (`package-lock.json` pinned for Node `v24.14.1`).
- `docs/` — [`architecture.md`](docs/architecture.md), [`motor_model.md`](docs/motor_model.md), [`fault_simulation.md`](docs/fault_simulation.md), [`ml_methodology.md`](docs/ml_methodology.md), [`verification_matrix.md`](docs/verification_matrix.md).

## Setup & Startup Commands (Windows PowerShell)

### 1. Backend Setup & ML Baseline Training

```powershell
cd D:\Projects\IntelliMotor
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# Optional: train & evaluate the synthetic Isolation Forest baseline locally
cd backend
..\.venv\Scripts\python.exe -m app.ml.train

# Start FastAPI server (REST + WebSocket on port 8000)
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend Setup & Dev Server

```powershell
cd D:\Projects\IntelliMotor\frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

### 3. Running Automated Tests & Production Build

```powershell
# Backend tests (74 tests) with coverage
cd D:\Projects\IntelliMotor\backend
..\.venv\Scripts\pytest.exe --cov=app --cov-report=term-missing -v

# Frontend tests (14 tests) and production build
cd D:\Projects\IntelliMotor\frontend
npm test
npm run build
```

## API & WebSocket Reference

| Method & Path | Purpose | Status Codes |
|---|---|---|
| `GET /api/health` | Service health & sample rate | `200` |
| `GET /api/motor/status` | Motor state, fault, load setpoint, alerts | `200` |
| `GET /api/motor/telemetry` | Latest `TelemetryFrame` (`"source": "simulated"`) | `200` |
| `POST /api/motor/start` | Command `STOPPED → STARTING` | `200`, `409` |
| `POST /api/motor/stop` | Command `STARTING/RUNNING → STOPPING` | `200`, `409` |
| `POST /api/motor/reset` | Reset to `STOPPED`, clear faults/trips, reseed | `200` |
| `POST /api/motor/load` | Set load setpoint `{"load_percent": 0..120}` | `200`, `422` |
| `GET /api/faults` | Active fault & supported fault metadata | `200` |
| `POST /api/faults/activate` | Activate `{"fault_type": str, "severity": 0..1}` | `200`, `404`, `422` |
| `POST /api/faults/clear` | Restore `normal` operation | `200` |
| `GET /api/diagnostics` | Health summary, alerts, recommendations, ML score | `200` |
| `GET /api/ml/status` | Isolation Forest metadata & held-out metrics | `200` |
| `WS /ws/telemetry` | Live `10 Hz` `TelemetryFrame` JSON stream | WebSocket |

## Detector Performance at Realistic Fault Rates

> **Disclaimer:** This is a baseline on synthetic data (`"source": "simulated"`, `"synthetic": true`), not a deployable detector. Raw recall on held-out fault windows is `0.9967` (`299/300`, Wilson 95% CI `[0.9814, 0.9994]`, run-level bootstrap 95% CI `[0.9900, 1.0000]`), which does not change with fault prevalence.

| Scenario | Precision | F1 | False Alarms / 1000 Normal Windows |
|---|---:|---:|---:|
| Raw fault-heavy held-out (`70.6%` fault) | `0.9739` | `0.9852` | `64.0` |
| `5%` fault prevalence (bootstrap mean / analytic) | `0.4518` / `0.4504` | `0.6206` / `0.6205` | `64.70` (`[44.21, 86.37]`) / `64.0` |
| `1%` fault prevalence (bootstrap mean / analytic) | `0.1385` / `0.1359` | `0.2426` / `0.2392` | `64.14` (`[44.44, 86.87]`) / `64.0` |

## Frontend Build & Test Metrics

- **Vitest + React Testing Library (`npm run test:coverage`)**: 14 passed (`src/test/App.test.tsx`: 9, `src/test/useTelemetrySocket.test.ts`: 5, with fake `WebSocket` and mocked `fetch`), **98.83%** statements/lines, **93.77%** branches (`useTelemetrySocket.ts`: **90.62%** branches, `@vitest/coverage-v8@3.2.4`).
- **Type Check (`npm run lint`)**: `tsc --noEmit` — 0 errors.
- **Production Bundle (`npm run build`)**: Code-split into chunks via `React.lazy` + `Suspense` (`TelemetryCharts`) and Vite `manualChunks` (`recharts`, `icons`), splitting the bundle into `recharts` (`410.71 kB`, gzip `112.22 kB`), `index` (`236.58 kB`, gzip `72.70 kB`), `icons` (`14.09 kB`, gzip `5.49 kB`), and `TelemetryCharts` (`3.06 kB`, gzip `1.02 kB`) with **no chunk-size warning** (the bundle was split into chunks, not reduced in total size).

## Known Limitations

- Simplified steady-state / quasi-dynamic induction motor model — not a full electromagnetic ($dq$-axis) transient simulation.
- Thermal capacitances are scaled for interactive observability over seconds/minutes rather than multi-hour thermal soaking.
- All nameplate values, alarm limits, telemetry frames, and ML evaluation results are illustrative and synthetic (`"source": "simulated"`).
