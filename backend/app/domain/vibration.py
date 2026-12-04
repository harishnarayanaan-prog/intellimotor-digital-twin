"""Simplified RMS vibration model with load/speed scaling and fault-specific components."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.domain.motor_model import _require_finite


@dataclass(frozen=True)
class VibrationComponents:
    """Decomposed simulated vibration RMS bands (mm/s)."""

    baseline_mm_s: float
    one_x_mm_s: float
    high_freq_bearing_mm_s: float
    torque_ripple_mm_s: float
    broadband_mm_s: float
    total_rms_mm_s: float


def compute_vibration_rms(
    speed_rpm: float,
    rated_speed_rpm: float,
    load_fraction: float,
    base_rms_mm_s: float,
    speed_coeff_mm_s: float,
    load_coeff_mm_s: float,
    one_x_boost_mm_s: float = 0.0,
    hf_bearing_boost_mm_s: float = 0.0,
    torque_ripple_boost_mm_s: float = 0.0,
    broadband_boost_mm_s: float = 0.0,
) -> VibrationComponents:
    """Compute simulated vibration RMS (mm/s) and band breakdown.

    When rotor speed is 0 rpm, mechanical vibration is 0.0 mm/s (unless an
    external broadband test is explicitly running while stopped; here shaft
    rotation drives baseline, 1x, bearing, and torque ripple components, while
    abnormal broadband vibration scales with energized/running state).
    """
    rpm = _require_finite(speed_rpm, "speed_rpm")
    rated_rpm = _require_finite(rated_speed_rpm, "rated_speed_rpm")
    lf = _require_finite(load_fraction, "load_fraction")
    if rpm < 0.0 or rated_rpm <= 0.0 or lf < 0.0:
        raise ValueError("Speed and load parameters must be non-negative (rated_rpm > 0)")

    for name, val in [
        ("base_rms_mm_s", base_rms_mm_s),
        ("speed_coeff_mm_s", speed_coeff_mm_s),
        ("load_coeff_mm_s", load_coeff_mm_s),
        ("one_x_boost_mm_s", one_x_boost_mm_s),
        ("hf_bearing_boost_mm_s", hf_bearing_boost_mm_s),
        ("torque_ripple_boost_mm_s", torque_ripple_boost_mm_s),
        ("broadband_boost_mm_s", broadband_boost_mm_s),
    ]:
        if _require_finite(val, name) < 0.0:
            raise ValueError(f"{name} cannot be negative, got {val}")

    if rpm == 0.0:
        return VibrationComponents(
            baseline_mm_s=0.0,
            one_x_mm_s=0.0,
            high_freq_bearing_mm_s=0.0,
            torque_ripple_mm_s=0.0,
            broadband_mm_s=0.0,
            total_rms_mm_s=0.0,
        )

    speed_norm = min(1.5, rpm / rated_rpm)
    baseline = (
        base_rms_mm_s * min(1.0, 0.25 + 0.75 * speed_norm)
        + speed_coeff_mm_s * speed_norm
        + load_coeff_mm_s * min(1.5, lf) * speed_norm
    )
    one_x = 0.15 * speed_norm + one_x_boost_mm_s * speed_norm
    hf_bearing = 0.10 * speed_norm + hf_bearing_boost_mm_s * min(1.0, 0.3 + 0.7 * speed_norm)
    torque_ripple = torque_ripple_boost_mm_s * min(1.0, 0.3 + 0.7 * speed_norm)
    # Broadband abnormal vibration is independent of mechanical load
    broadband = broadband_boost_mm_s * min(1.0, 0.4 + 0.6 * speed_norm)

    total_rms = math.sqrt(
        baseline**2 + one_x**2 + hf_bearing**2 + torque_ripple**2 + broadband**2
    )
    return VibrationComponents(
        baseline_mm_s=baseline,
        one_x_mm_s=one_x,
        high_freq_bearing_mm_s=hf_bearing,
        torque_ripple_mm_s=torque_ripple,
        broadband_mm_s=broadband,
        total_rms_mm_s=total_rms,
    )
