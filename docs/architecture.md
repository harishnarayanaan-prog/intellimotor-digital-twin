# IntelliMotor Digital Twin — Architecture

> **Simulated Data Disclaimer:** IntelliMotor is a software-only digital twin. All telemetry frames, fault signatures, and ML training/evaluation datasets are generated mathematically (`"source": "simulated"`). No physical induction motor or sensor hardware is connected.

## System Overview

```mermaid
flowchart LR
    UI["React + Vite Dashboard"] -->|"REST (POST/GET /api/*)"| API["FastAPI Routes (routes.py)"]
    UI <-->|"WS /ws/telemetry (10 Hz)"| WS["WebSocket Stream (ws.py)"]
    API -->|"asyncio.Lock"| MGR["SimulationManager (state.py)"]
    WS -->|"Subscriber Queue"| MGR
    MGR -->|"10 Hz Tick Loop"| SIM["MotorSimulator (simulator.py)"]
    SIM --> SM["MotorStateMachine"]
    SIM --> MM["Motor Equations (motor_model.py)"]
    SIM --> TH["First-Order Thermal (thermal.py)"]
    SIM --> VB["Vibration RMS (vibration.py)"]
    SIM --> FL["Fault Modifiers (faults.py)"]
    MGR -->|"Optional Inference"| ML["Isolation Forest Bundle"]
    SIM -->|"Seeded Runs"| DS["Synthetic Dataset + Features"]
    DS -->|"Run-Isolated Split"| ML
```

## Module Responsibilities

- **Backend Domain (`backend/app/domain/`)**
  - `motor_model.py`: Pure, unit-tested steady-state/quasi-dynamic equations and physical input validation.
  - `thermal.py`: First-order lumped thermal ODE integration for stator winding and bearing temperatures.
  - `vibration.py`: Speed/load-scaled baseline RMS vibration plus fault-specific spectral band contributions.
  - `faults.py`: Enum and physical modifier mappings for `normal` and 6 simulated fault modes.
  - `state_machine.py`: Explicit lifecycle state machine (`STOPPED -> STARTING -> RUNNING -> STOPPING -> STOPPED`) with `InvalidStateTransitionError` (`HTTP 409`).
  - `simulator.py`: Deterministic NumPy `Generator`-seeded orchestrator producing validated `TelemetryFrame` snapshots.
- **Backend API (`backend/app/api/`)**
  - `state.py`: `SimulationManager` guarding shared simulator state via `asyncio.Lock` and managing WebSocket subscriber queues.
  - `routes.py`: Typed FastAPI endpoints with Pydantic v2 request/response validation (`422`, `409`, `404`).
  - `ws.py`: `WS /ws/telemetry` live stream endpoint.
  - `main.py`: FastAPI app factory with lifespan management and CORS restricted to the local Vite dev origin (`http://localhost:5173`, `http://127.0.0.1:5173`).
- **ML Pipeline (`backend/app/ml/`)**
  - `dataset.py`: Multi-seed synthetic simulation runner tagged `"synthetic": true`, `"source": "simulated"`.
  - `features.py`: Fixed-window feature extraction across electrical, mechanical, thermal-slope, and vibration-band channels.
  - `train.py`: Run/seed-isolated `IsolationForest` training, validation threshold tuning, held-out test evaluation, and `joblib` persistence.
- **Frontend (`frontend/src/`)**
  - `hooks/useTelemetrySocket.ts`: WebSocket client with exponential-backoff auto-reconnect and `> 2 s` stale-data detection.
  - `hooks/useMotorApi.ts`: Typed REST client for control, fault injection, diagnostics, and ML status.
  - `components/*`: Modular UI cards, gauges, Recharts trend plots, controls, and persistent `SIMULATED DATA` badge.
