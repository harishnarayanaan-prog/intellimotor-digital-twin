"""Fault definitions, severity validation, and physical parameter modifiers."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from app.domain.motor_model import _require_finite


class FaultType(str, Enum):
    """Supported simulated motor fault modes."""

    NORMAL = "normal"
    OVERLOAD = "overload"
    BEARING_DEGRADATION = "bearing_degradation"
    ROTOR_IMBALANCE = "rotor_imbalance"
    PHASE_IMBALANCE = "phase_imbalance"
    OVERHEATING = "overheating"
    ABNORMAL_VIBRATION = "abnormal_vibration"


FAULT_DESCRIPTIONS: dict[FaultType, str] = {
    FaultType.NORMAL: "Healthy nominal motor operation with no active fault modifiers.",
    FaultType.OVERLOAD: (
        "Excessive mechanical shaft load pushing effective load up to 140%, "
        "raising current, slip, and stator winding temperature; trips if current > 125% rated for > 10 s."
    ),
    FaultType.BEARING_DEGRADATION: (
        "Simulated rolling-element wear increasing bearing friction heat, "
        "high-frequency vibration RMS, and slightly lowering efficiency."
    ),
    FaultType.ROTOR_IMBALANCE: (
        "Mass eccentricity on the rotor shaft causing elevated 1x rotational vibration "
        "and small periodic speed ripple."
    ),
    FaultType.PHASE_IMBALANCE: (
        "Asymmetric 3-phase supply impedance/voltage causing per-phase current divergence "
        "(up to ~20% at s=1), negative-sequence heating, torque ripple, and elevated vibration."
    ),
    FaultType.OVERHEATING: (
        "Impaired cooling airflow / blocked ventilation increasing winding thermal resistance R_th, "
        "driving winding temperature toward and past the 120 °C alarm threshold."
    ),
    FaultType.ABNORMAL_VIBRATION: (
        "Broadband structural or mounting vibration elevation independent of shaft load."
    ),
}


@dataclass(frozen=True)
class FaultModifiers:
    """Dimensionless and physical modifiers applied by the active fault."""

    fault_type: FaultType
    severity: float
    effective_load_percent_override: float | None = None
    efficiency_penalty: float = 0.0
    slip_multiplier: float = 1.0
    winding_r_th_multiplier: float = 1.0
    extra_winding_heat_w: float = 0.0
    extra_bearing_heat_w: float = 0.0
    one_x_vib_boost_mm_s: float = 0.0
    hf_bearing_vib_boost_mm_s: float = 0.0
    torque_ripple_vib_boost_mm_s: float = 0.0
    broadband_vib_boost_mm_s: float = 0.0
    phase_multipliers: tuple[float, float, float] = (1.0, 1.0, 1.0)
    speed_ripple_amp_rpm: float = 0.0
    torque_ripple_fraction: float = 0.0


def validate_fault_severity(fault_type: FaultType, severity: float) -> float:
    """Validate severity in [0, 1]. For NORMAL, severity is coerced/validated to 0.0."""
    s = _require_finite(severity, "severity")
    if s < 0.0 or s > 1.0:
        raise ValueError(f"severity must be within [0.0, 1.0], got {s}")
    if fault_type == FaultType.NORMAL:
        return 0.0
    return s


def compute_fault_modifiers(
    fault_type: FaultType,
    severity: float,
    load_setpoint_percent: float,
) -> FaultModifiers:
    """Map an active fault and severity s in [0, 1] to physical simulation modifiers."""
    s = validate_fault_severity(fault_type, severity)
    load_pct = _require_finite(load_setpoint_percent, "load_setpoint_percent")

    if fault_type == FaultType.NORMAL or s == 0.0:
        return FaultModifiers(fault_type=FaultType.NORMAL, severity=0.0)

    if fault_type == FaultType.OVERLOAD:
        # Drives effective load above 105% up to 140% at s=1.0
        target_overload = 105.0 + 35.0 * s
        effective_load = max(load_pct, target_overload)
        return FaultModifiers(
            fault_type=fault_type,
            severity=s,
            effective_load_percent_override=effective_load,
            efficiency_penalty=0.02 + 0.05 * s,
            slip_multiplier=1.0 + 0.15 * s,
            extra_winding_heat_w=120.0 * s,
            torque_ripple_vib_boost_mm_s=0.35 * s,
        )

    if fault_type == FaultType.BEARING_DEGRADATION:
        return FaultModifiers(
            fault_type=fault_type,
            severity=s,
            efficiency_penalty=0.01 + 0.03 * s,
            extra_bearing_heat_w=145.0 * s,
            hf_bearing_vib_boost_mm_s=4.5 * s,
        )

    if fault_type == FaultType.ROTOR_IMBALANCE:
        return FaultModifiers(
            fault_type=fault_type,
            severity=s,
            efficiency_penalty=0.005 * s,
            one_x_vib_boost_mm_s=4.2 * s,
            speed_ripple_amp_rpm=4.0 * s,
        )

    if fault_type == FaultType.PHASE_IMBALANCE:
        # Per-phase current divergence up to 20% at s=1.0:
        # avg((1 + 0.20s), (1 - 0.05s), (1 - 0.15s)) == 1.0, max deviation == 20%
        phase_mults = (1.0 + 0.20 * s, 1.0 - 0.05 * s, 1.0 - 0.15 * s)
        return FaultModifiers(
            fault_type=fault_type,
            severity=s,
            efficiency_penalty=0.02 + 0.05 * s,
            slip_multiplier=1.0 + 0.10 * s,
            extra_winding_heat_w=160.0 * s,
            torque_ripple_vib_boost_mm_s=2.4 * s,
            phase_multipliers=phase_mults,
            torque_ripple_fraction=0.08 * s,
        )

    if fault_type == FaultType.OVERHEATING:
        # Reduced cooling capacity raises winding thermal resistance up to 3.2x
        return FaultModifiers(
            fault_type=fault_type,
            severity=s,
            winding_r_th_multiplier=1.0 + 2.2 * s,
            efficiency_penalty=0.01 * s,
        )

    if fault_type == FaultType.ABNORMAL_VIBRATION:
        return FaultModifiers(
            fault_type=fault_type,
            severity=s,
            broadband_vib_boost_mm_s=4.8 * s,
        )

    raise ValueError(f"Unsupported fault type: {fault_type}")
