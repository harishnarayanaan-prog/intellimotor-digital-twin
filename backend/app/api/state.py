"""Asyncio-locked simulation manager, background tick loop, and optional ML model holder."""

from __future__ import annotations

import asyncio
import json
from collections import deque
from contextlib import suppress
from pathlib import Path
from typing import Any

from app.domain.faults import FaultType
from app.domain.simulator import MotorSimulator
from app.domain.state_machine import MotorState
from app.schemas.telemetry import MotorStatusResponse, TelemetryFrame

DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[2] / "models"


class SimulationManager:
    """Thread/task-safe owner of the shared MotorSimulator instance."""

    def __init__(
        self,
        seed: int | None = None,
        sample_rate_hz: float | None = None,
        model_dir: Path | None = None,
    ) -> None:
        self._lock = asyncio.Lock()
        self._simulator = MotorSimulator(seed=seed, sample_rate_hz=sample_rate_hz)
        self._history: deque[TelemetryFrame] = deque(maxlen=300)
        self._history.append(self._simulator.last_frame)
        self._subscribers: set[asyncio.Queue[TelemetryFrame]] = set()
        self._task: asyncio.Task[None] | None = None
        self._running_loop = False
        self._model_dir = model_dir or DEFAULT_MODEL_DIR
        self._ml_bundle: dict[str, Any] | None = None
        self._ml_report: dict[str, Any] | None = None
        self.reload_ml_artifacts()

    def reload_ml_artifacts(self) -> None:
        """Load trained Isolation Forest bundle and evaluation report if present on disk."""
        report_path = self._model_dir / "evaluation_report.json"
        model_path = self._model_dir / "isolation_forest.joblib"
        self._ml_report = None
        self._ml_bundle = None

        if report_path.exists():
            try:
                self._ml_report = json.loads(report_path.read_text(encoding="utf-8"))
            except Exception:
                self._ml_report = None

        if model_path.exists():
            try:
                import joblib

                self._ml_bundle = joblib.load(model_path)
            except Exception:
                self._ml_bundle = None

    async def start_loop(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._running_loop = True
        self._task = asyncio.create_task(self._tick_loop())

    async def stop_loop(self) -> None:
        self._running_loop = False
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _tick_loop(self) -> None:
        interval = self._simulator.default_dt_s
        while self._running_loop:
            frame = await self.step_once()
            self._broadcast(frame)
            await asyncio.sleep(interval)

    def _broadcast(self, frame: TelemetryFrame) -> None:
        for queue in list(self._subscribers):
            if queue.full():
                with suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            with suppress(asyncio.QueueFull):
                queue.put_nowait(frame)

    def subscribe(self) -> asyncio.Queue[TelemetryFrame]:
        queue: asyncio.Queue[TelemetryFrame] = asyncio.Queue(maxsize=32)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[TelemetryFrame]) -> None:
        self._subscribers.discard(queue)

    async def step_once(self) -> TelemetryFrame:
        async with self._lock:
            frame = self._simulator.step()
            self._history.append(frame)
            return frame

    async def get_status(self) -> MotorStatusResponse:
        async with self._lock:
            sim = self._simulator
            return MotorStatusResponse(
                source="simulated",
                motor_state=sim.state,
                active_fault=sim.active_fault,
                fault_severity=sim.fault_severity,
                load_setpoint_percent=sim.load_setpoint_percent,
                tripped=sim.tripped,
                sequence=sim.sequence,
                sim_time_s=round(sim.sim_time_s, 4),
                sample_rate_hz=sim.sample_rate_hz,
                seed=sim.seed,
                alerts=sim.last_frame.alerts,
            )

    async def get_latest_telemetry(self) -> TelemetryFrame:
        async with self._lock:
            return self._simulator.last_frame

    async def get_history(self, limit: int = 30) -> list[TelemetryFrame]:
        async with self._lock:
            if limit <= 0:
                return []
            return list(self._history)[-limit:]

    async def start_motor(self) -> MotorStatusResponse:
        async with self._lock:
            self._simulator.start()
            return self._status_unlocked()

    async def stop_motor(self) -> MotorStatusResponse:
        async with self._lock:
            self._simulator.stop()
            return self._status_unlocked()

    async def reset_motor(self) -> MotorStatusResponse:
        async with self._lock:
            self._simulator.reset()
            self._history.clear()
            self._history.append(self._simulator.last_frame)
            frame = self._simulator.last_frame
            status = self._status_unlocked()
        self._broadcast(frame)
        return status

    async def set_load(self, load_percent: float) -> MotorStatusResponse:
        async with self._lock:
            self._simulator.set_load(load_percent)
            return self._status_unlocked()

    async def activate_fault(
        self, fault_type: FaultType, severity: float
    ) -> tuple[FaultType, float]:
        async with self._lock:
            return self._simulator.activate_fault(fault_type, severity)

    async def clear_fault(self) -> tuple[FaultType, float]:
        async with self._lock:
            self._simulator.clear_fault()
            return self._simulator.active_fault, self._simulator.fault_severity

    async def get_fault_state(self) -> tuple[FaultType, float]:
        async with self._lock:
            return self._simulator.active_fault, self._simulator.fault_severity

    def get_ml_info(self) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        return self._ml_bundle, self._ml_report

    def _status_unlocked(self) -> MotorStatusResponse:
        sim = self._simulator
        return MotorStatusResponse(
            source="simulated",
            motor_state=sim.state,
            active_fault=sim.active_fault,
            fault_severity=sim.fault_severity,
            load_setpoint_percent=sim.load_setpoint_percent,
            tripped=sim.tripped,
            sequence=sim.sequence,
            sim_time_s=round(sim.sim_time_s, 4),
            sample_rate_hz=sim.sample_rate_hz,
            seed=sim.seed,
            alerts=sim.last_frame.alerts,
        )

    def infer_latest_ml(self, history: list[TelemetryFrame]) -> dict[str, Any]:
        """Run Isolation Forest inference on the latest running window if model is loaded."""
        if self._ml_bundle is None:
            return {
                "ml_status": "not_trained",
                "ml_anomaly_score": None,
                "ml_is_anomaly": None,
            }
        window_size = int(self._ml_bundle.get("window_size", 20))
        running_frames = [
            f for f in history if f.motor_state == MotorState.RUNNING
        ]
        if len(running_frames) < window_size:
            return {
                "ml_status": "insufficient_running_window",
                "ml_anomaly_score": None,
                "ml_is_anomaly": None,
            }
        from app.ml.features import extract_window_features

        window = running_frames[-window_size:]
        feats = extract_window_features(window).reshape(1, -1)
        scaler = self._ml_bundle["scaler"]
        model = self._ml_bundle["model"]
        threshold = float(self._ml_bundle["threshold"])
        scaled = scaler.transform(feats)
        # Higher anomaly_score = more anomalous (-decision_function)
        score = float(-model.decision_function(scaled)[0])
        is_anomaly = bool(score >= threshold)
        return {
            "ml_status": "active",
            "ml_anomaly_score": round(score, 4),
            "ml_is_anomaly": is_anomaly,
        }
