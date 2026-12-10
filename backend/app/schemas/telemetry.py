"""Pydantic v2 schemas for telemetry frames, control requests, faults, and diagnostics."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

from app.domain.faults import FaultType
from app.domain.state_machine import MotorState


class PhaseCurrents(BaseModel):
    """Per-phase RMS stator currents in Amperes (A)."""

    phase_a_a: float = Field(..., description="Phase A RMS current (A)")
    phase_b_a: float = Field(..., description="Phase B RMS current (A)")
    phase_c_a: float = Field(..., description="Phase C RMS current (A)")


class VibrationBands(BaseModel):
    """Decomposed simulated vibration RMS components in mm/s."""

    baseline_mm_s: float
    one_x_mm_s: float
    high_freq_bearing_mm_s: float
    torque_ripple_mm_s: float
    broadband_mm_s: float


class AlertItem(BaseModel):
    """Active threshold or fault condition alert."""

    code: str
    severity: Literal["warning", "critical"]
    message: str
    metric: str
    value: float
    threshold: float


class TelemetryFrame(BaseModel):
    """Single simulated motor telemetry frame."""

    timestamp: str = Field(..., description="ISO-8601 UTC timestamp")
    sim_time_s: float = Field(..., description="Elapsed simulation time in seconds (s)")
    sequence: int = Field(..., ge=0, description="Monotonic frame sequence number")
    source: Literal["simulated"] = Field(
        default="simulated",
        description="Explicit origin marker: all readings are simulated.",
    )
    motor_state: MotorState
    active_fault: FaultType
    fault_severity: float = Field(..., ge=0.0, le=1.0)
    tripped: bool = False

    load_setpoint_percent: float = Field(..., ge=0.0, le=120.0)
    effective_load_percent: float = Field(..., ge=0.0)

    frequency_hz: float = Field(..., ge=0.0)
    sync_speed_rpm: float = Field(..., ge=0.0)
    speed_rpm: float = Field(..., ge=0.0)
    slip: float = Field(..., ge=0.0, le=1.0)

    line_voltage_v: float = Field(..., ge=0.0)
    line_current_a: float = Field(..., ge=0.0)
    phase_currents_a: PhaseCurrents
    current_unbalance_percent: float = Field(..., ge=0.0)

    power_factor: float = Field(..., ge=0.0, le=1.0)
    efficiency: float = Field(..., ge=0.0, le=1.0)
    apparent_power_va: float = Field(..., ge=0.0)
    active_power_w: float = Field(..., ge=0.0)
    reactive_power_var: float = Field(..., ge=0.0)
    mechanical_power_w: float = Field(..., ge=0.0)
    torque_nm: float = Field(..., ge=0.0)

    winding_temp_c: float
    bearing_temp_c: float
    ambient_temp_c: float

    vibration_rms_mm_s: float = Field(..., ge=0.0)
    vibration_bands_mm_s: VibrationBands

    alerts: list[AlertItem] = Field(default_factory=list)


class LoadSetpointRequest(BaseModel):
    """Request body for updating shaft load setpoint (0-120% of rated)."""

    model_config = ConfigDict(extra="forbid")

    load_percent: float = Field(..., ge=0.0, le=120.0)


class FaultActivateRequest(BaseModel):
    """Request body for activating a simulated fault."""

    model_config = ConfigDict(extra="forbid")

    fault_type: str = Field(..., min_length=1)
    severity: float = Field(..., ge=0.0, le=1.0)


class MotorStatusResponse(BaseModel):
    """Summary status response for GET /api/motor/status."""

    source: Literal["simulated"] = "simulated"
    motor_state: MotorState
    active_fault: FaultType
    fault_severity: float
    load_setpoint_percent: float
    tripped: bool
    sequence: int
    sim_time_s: float
    sample_rate_hz: float
    seed: int
    alerts: list[AlertItem]


class FaultInfo(BaseModel):
    """Metadata describing a supported fault mode."""

    fault_type: FaultType
    description: str
    severity_range: tuple[float, float] = (0.0, 1.0)


class FaultsResponse(BaseModel):
    """Response for GET /api/faults."""

    source: Literal["simulated"] = "simulated"
    active_fault: FaultType
    fault_severity: float
    available_faults: list[FaultInfo]


class DiagnosticsResponse(BaseModel):
    """Rule-based and ML-assisted diagnostics summary."""

    source: Literal["simulated"] = "simulated"
    motor_state: MotorState
    health_status: Literal["healthy", "warning", "critical"]
    active_fault: FaultType
    fault_severity: float
    tripped: bool
    alerts: list[AlertItem]
    ml_anomaly_score: float | None = None
    ml_is_anomaly: bool | None = None
    ml_status: str
    recommendations: list[str]
