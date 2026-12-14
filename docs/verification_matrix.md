# Verification Matrix

> **Allowed Status Labels:** `Implemented` | `Unit-test verified` | `Integration-test verified` | `Mock-verified` | `Live-smoke verified` | `Lint verified` | `Build verified` | `Simulation verified` | `Hardware verified` | `Not verified`
>
> **Hardware Disclaimer:** IntelliMotor is a software-only digital twin. No physical motor or sensor hardware was used (`Hardware verified` is not applicable).

| Feature / Requirement | Implementation Module(s) | Verification Test(s) / Command | Status Label |
|---|---|---|---|
| Illustrative motor & thermal config | `backend/app/config.py` | `backend/tests/test_motor_model.py`, `backend/tests/test_simulator.py` | Unit-test verified |
| Pure motor equations ($N_s$, slip, $S$, $P_{\text{in}}$, $Q$, $\omega$, $P_{\text{mech}}$, $T$, unbalance) | `backend/app/domain/motor_model.py` | `backend/tests/test_motor_model.py` (`test_synchronous_speed_and_slip`, `test_power_and_torque_equations`, `test_current_unbalance_percent`) | Unit-test verified |
| Non-physical input rejection | `backend/app/domain/motor_model.py` | `backend/tests/test_motor_model.py::test_reject_non_physical_inputs` (20 cases) | Unit-test verified |
| First-order thermal ODE (winding & bearing) | `backend/app/domain/thermal.py` | `backend/tests/test_simulator.py::test_thermal_ode_and_convergence` | Unit-test verified |
| Load/speed/fault vibration RMS model | `backend/app/domain/vibration.py` | `backend/tests/test_simulator.py::test_vibration_scales_with_speed_and_load` | Unit-test verified |
| Motor lifecycle state machine (`STOPPED`/`STARTING`/`RUNNING`/`STOPPING`) | `backend/app/domain/state_machine.py` | `backend/tests/test_simulator.py::test_state_machine_transitions` | Unit-test verified |
| Deterministic seeded simulator & dataset generation | `backend/app/domain/simulator.py`, `ml/dataset.py` | `backend/tests/test_simulator.py` (`test_simulator_lifecycle_inrush_load_and_stop`, `test_simulator_determinism_same_seed_and_variation_different_seed`, `test_dataset_generation_determinism_across_independent_runs`) | Simulation verified |
| All 6 simulated faults + `normal`, severity validation, trip & recovery | `backend/app/domain/faults.py`, `simulator.py` | `backend/tests/test_faults.py` (11 test cases including statistical $>5\sigma$ distinguishability) | Simulation verified |
| FastAPI REST API + `422`/`409`/`404` + CORS + `asyncio.Lock` concurrency + frontend contract | `backend/app/api/routes.py`, `state.py`, `main.py` | `backend/tests/test_api.py` (including `test_frontend_use_motor_api_contract_bodies` & `test_concurrent_api_requests_and_stepping`) | Integration-test verified |
| Live `uvicorn` HTTP smoke (`start`, `load`, `fault activate/clear`, `stop`, `reset`) | `backend/app/main.py`, `routes.py` | Real `uvicorn` on `127.0.0.1:8011` (`[200, 200, 200, 200, 200, 200]`) | Live-smoke verified |
| WebSocket telemetry stream (`WS /ws/telemetry`, `"source": "simulated"`) | `backend/app/api/ws.py`, `state.py` | `backend/tests/test_api.py` (`test_websocket_telemetry_stream`, `test_websocket_message_schema_fields`) | Integration-test verified |
| Synthetic ML dataset (207 runs), 23 window features, run-split Isolation Forest & prevalence reporting | `backend/app/ml/dataset.py`, `features.py`, `train.py`, `reporting.py` | `backend/tests/test_ml.py`, `backend/tests/test_prevalence_reporting.py`, `python -m app.ml.train` (raw `F1 = 0.9852`, recall `0.9967` Wilson `[0.9814, 0.9994]`; 5% `F1 = 0.6206`; 1% `F1 = 0.2426`) | Simulation verified |
| ML save/reload prediction determinism & `GET /api/ml/status` | `backend/app/ml/train.py`, `routes.py` | `backend/tests/test_ml.py` (`test_train_save_reload_predictions_match`, `test_api_ml_status_with_saved_model`) | Integration-test verified |
| React + TypeScript dashboard (`SIMULATED DATA` badge, controls, lazy charts, stale/backoff/error states) | `frontend/src/*` | `frontend/src/test/App.test.tsx` (9 tests) + `useTelemetrySocket.test.ts` (5 tests) via fake `WebSocket` & mocked `fetch` (`npm run test:coverage`: 98.83% stmts/lines, 93.77% branch; `useTelemetrySocket.ts` 90.62% branch) | Mock-verified |
| Frontend TypeScript type check | `frontend/src/*` | `npm run lint` (`tsc --noEmit`, 0 errors) | Lint verified |
| Frontend Vite production bundle & code splitting | `frontend/vite.config.ts`, `App.tsx` | `npm run build` (main `236.58 kB`, `recharts` `410.71 kB`, `icons` `14.09 kB`, `TelemetryCharts` `3.06 kB`; 0 chunk warnings) | Build verified |
| Docker containerization | — | Not implemented (COULD tier) | Not verified |
