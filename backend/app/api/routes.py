"""REST API routes for motor control, telemetry, fault injection, diagnostics, and ML status."""

from __future__ import annotations

from typing import Any
from fastapi import APIRouter, HTTPException, Request, status

from app.domain.faults import FAULT_DESCRIPTIONS, FaultType
from app.domain.state_machine import InvalidStateTransitionError
from app.schemas.telemetry import (
    DiagnosticsResponse,
    FaultActivateRequest,
    FaultInfo,
    FaultsResponse,
    LoadSetpointRequest,
    MotorStatusResponse,
    TelemetryFrame,
)

router = APIRouter(prefix="/api")


def _get_manager(request: Request):
    return request.app.state.sim_manager


@router.get("/health")
async def get_health(request: Request) -> dict[str, Any]:
    mgr = _get_manager(request)
    st = await mgr.get_status()
    return {
        "status": "ok",
        "service": "intellimotor-digital-twin",
        "source": "simulated",
        "sample_rate_hz": st.sample_rate_hz,
    }


@router.get("/motor/status", response_model=MotorStatusResponse)
async def get_motor_status(request: Request) -> MotorStatusResponse:
    mgr = _get_manager(request)
    return await mgr.get_status()


@router.get("/motor/telemetry", response_model=TelemetryFrame)
async def get_motor_telemetry(request: Request) -> TelemetryFrame:
    mgr = _get_manager(request)
    return await mgr.get_latest_telemetry()


@router.post("/motor/start", response_model=MotorStatusResponse)
async def start_motor(request: Request) -> MotorStatusResponse:
    mgr = _get_manager(request)
    try:
        return await mgr.start_motor()
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/motor/stop", response_model=MotorStatusResponse)
async def stop_motor(request: Request) -> MotorStatusResponse:
    mgr = _get_manager(request)
    try:
        return await mgr.stop_motor()
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/motor/reset", response_model=MotorStatusResponse)
async def reset_motor(request: Request) -> MotorStatusResponse:
    mgr = _get_manager(request)
    return await mgr.reset_motor()


@router.post("/motor/load", response_model=MotorStatusResponse)
async def set_motor_load(
    body: LoadSetpointRequest, request: Request
) -> MotorStatusResponse:
    mgr = _get_manager(request)
    return await mgr.set_load(body.load_percent)


@router.get("/faults", response_model=FaultsResponse)
async def get_faults(request: Request) -> FaultsResponse:
    mgr = _get_manager(request)
    active_fault, severity = await mgr.get_fault_state()
    available = [
        FaultInfo(fault_type=ft, description=FAULT_DESCRIPTIONS[ft])
        for ft in FaultType
    ]
    return FaultsResponse(
        source="simulated",
        active_fault=active_fault,
        fault_severity=severity,
        available_faults=available,
    )


@router.post("/faults/activate", response_model=FaultsResponse)
async def activate_fault(
    body: FaultActivateRequest, request: Request
) -> FaultsResponse:
    try:
        fault_enum = FaultType(body.fault_type)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown fault type: {body.fault_type}",
        ) from exc

    mgr = _get_manager(request)
    active_fault, severity = await mgr.activate_fault(fault_enum, body.severity)
    available = [
        FaultInfo(fault_type=ft, description=FAULT_DESCRIPTIONS[ft])
        for ft in FaultType
    ]
    return FaultsResponse(
        source="simulated",
        active_fault=active_fault,
        fault_severity=severity,
        available_faults=available,
    )


@router.post("/faults/clear", response_model=FaultsResponse)
async def clear_fault(request: Request) -> FaultsResponse:
    mgr = _get_manager(request)
    active_fault, severity = await mgr.clear_fault()
    available = [
        FaultInfo(fault_type=ft, description=FAULT_DESCRIPTIONS[ft])
        for ft in FaultType
    ]
    return FaultsResponse(
        source="simulated",
        active_fault=active_fault,
        fault_severity=severity,
        available_faults=available,
    )


@router.get("/diagnostics", response_model=DiagnosticsResponse)
async def get_diagnostics(request: Request) -> DiagnosticsResponse:
    mgr = _get_manager(request)
    frame = await mgr.get_latest_telemetry()
    history = await mgr.get_history(limit=60)
    ml_info = mgr.infer_latest_ml(history)

    alerts = frame.alerts
    has_critical = any(a.severity == "critical" for a in alerts) or frame.tripped
    has_warning = any(a.severity == "warning" for a in alerts) or bool(
        ml_info.get("ml_is_anomaly")
    )

    if has_critical:
        health_status = "critical"
    elif has_warning:
        health_status = "warning"
    else:
        health_status = "healthy"

    recommendations: list[str] = []
    if frame.tripped:
        recommendations.append(
            "Motor tripped on sustained overload. Reduce load setpoint and issue Reset before restarting."
        )
    for alert in alerts:
        if alert.code == "WINDING_TEMP_HIGH":
            recommendations.append(
                "Inspect cooling airflow/ventilation and reduce electrical load."
            )
        elif alert.code == "BEARING_TEMP_HIGH":
            recommendations.append(
                "Schedule bearing lubrication/wear inspection."
            )
        elif alert.code == "PHASE_UNBALANCE_HIGH":
            recommendations.append(
                "Check 3-phase supply connections and contactors for phase asymmetry."
            )
        elif alert.code == "VIBRATION_HIGH":
            recommendations.append(
                "Check shaft alignment, rotor balance, and mounting bolts."
            )
    if not recommendations:
        recommendations.append(
            "Operating within simulated nominal envelopes (simulated digital twin)."
        )

    return DiagnosticsResponse(
        source="simulated",
        motor_state=frame.motor_state,
        health_status=health_status,
        active_fault=frame.active_fault,
        fault_severity=frame.fault_severity,
        tripped=frame.tripped,
        alerts=alerts,
        ml_anomaly_score=ml_info["ml_anomaly_score"],
        ml_is_anomaly=ml_info["ml_is_anomaly"],
        ml_status=ml_info["ml_status"],
        recommendations=recommendations,
    )


@router.get("/ml/status")
async def get_ml_status(request: Request) -> dict[str, Any]:
    mgr = _get_manager(request)
    bundle, report = mgr.get_ml_info()
    if bundle is None or report is None:
        return {
            "source": "simulated",
            "model_loaded": bundle is not None,
            "trained": False,
            "algorithm": "IsolationForest",
            "message": "Baseline Isolation Forest model has not been trained yet. Run python -m app.ml.train.",
            "metrics": None,
        }
    return {
        "source": "simulated",
        "model_loaded": True,
        "trained": True,
        "algorithm": "IsolationForest",
        "dataset_synthetic": report.get("dataset_synthetic", True),
        "window_size": report.get("window_size"),
        "threshold": report.get("threshold"),
        "split_summary": report.get("split_summary"),
        "metrics": report.get("test_metrics"),
    }
