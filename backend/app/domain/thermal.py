"""First-order lumped thermal model for stator winding and bearing temperatures."""

from __future__ import annotations

import math
from typing import Sequence

from app.domain.motor_model import _require_finite


def thermal_derivative_c_per_s(
    temp_c: float,
    ambient_temp_c: float,
    heat_in_w: float,
    r_th_c_per_w: float,
    c_th_j_per_c: float,
) -> float:
    """Compute dT/dt = (heat_in - (T - T_amb) / R_th) / C_th in °C/s."""
    t = _require_finite(temp_c, "temp_c")
    t_amb = _require_finite(ambient_temp_c, "ambient_temp_c")
    q_in = _require_finite(heat_in_w, "heat_in_w")
    r_th = _require_finite(r_th_c_per_w, "r_th_c_per_w")
    c_th = _require_finite(c_th_j_per_c, "c_th_j_per_c")

    if q_in < 0.0:
        raise ValueError(f"heat_in_w cannot be negative, got {q_in}")
    if r_th <= 0.0:
        raise ValueError(f"r_th_c_per_w must be > 0, got {r_th}")
    if c_th <= 0.0:
        raise ValueError(f"c_th_j_per_c must be > 0, got {c_th}")

    return (q_in - (t - t_amb) / r_th) / c_th


def step_thermal_temp_c(
    temp_c: float,
    ambient_temp_c: float,
    heat_in_w: float,
    r_th_c_per_w: float,
    c_th_j_per_c: float,
    dt_s: float,
) -> float:
    """Advance first-order thermal ODE by dt_s using exact zero-order-hold exponential integration."""
    dt = _require_finite(dt_s, "dt_s")
    if dt <= 0.0:
        raise ValueError(f"dt_s must be > 0, got {dt}")
    # Validate inputs via derivative check
    _ = thermal_derivative_c_per_s(
        temp_c, ambient_temp_c, heat_in_w, r_th_c_per_w, c_th_j_per_c
    )
    t_steady = ambient_temp_c + heat_in_w * r_th_c_per_w
    tau = r_th_c_per_w * c_th_j_per_c
    return t_steady + (temp_c - t_steady) * math.exp(-dt / tau)


def compute_winding_heat_in_w(
    phase_currents_a: Sequence[float],
    r_eq_ohm: float,
    core_loss_w: float = 0.0,
    extra_heat_w: float = 0.0,
) -> float:
    """Compute lumped stator winding heat generation tied to I² losses + core/fault losses."""
    if len(phase_currents_a) != 3:
        raise ValueError(
            f"Expected 3 phase currents, got {len(phase_currents_a)}"
        )
    r_eq = _require_finite(r_eq_ohm, "r_eq_ohm")
    core = _require_finite(core_loss_w, "core_loss_w")
    extra = _require_finite(extra_heat_w, "extra_heat_w")
    if r_eq < 0.0 or core < 0.0 or extra < 0.0:
        raise ValueError("Resistance and loss heat inputs must be non-negative")

    i_sq_mean = sum(
        _require_finite(i, f"phase_current[{idx}]") ** 2
        for idx, i in enumerate(phase_currents_a)
    ) / 3.0
    copper_loss = i_sq_mean * r_eq
    return copper_loss + core + extra


def compute_bearing_heat_in_w(
    speed_rpm: float,
    rated_speed_rpm: float,
    load_fraction: float,
    extra_friction_heat_w: float = 0.0,
) -> float:
    """Compute illustrative bearing friction heat generation in Watts (W)."""
    rpm = _require_finite(speed_rpm, "speed_rpm")
    rated_rpm = _require_finite(rated_speed_rpm, "rated_speed_rpm")
    lf = _require_finite(load_fraction, "load_fraction")
    extra = _require_finite(extra_friction_heat_w, "extra_friction_heat_w")
    if rpm < 0.0 or rated_rpm <= 0.0 or lf < 0.0 or extra < 0.0:
        raise ValueError("Invalid negative or zero speed/load parameter for bearing heat")
    if rpm == 0.0:
        return 0.0
    speed_norm = min(1.5, rpm / rated_rpm)
    return 35.0 * speed_norm + 35.0 * (speed_norm**1.3) + 25.0 * min(1.5, lf) * speed_norm + extra
