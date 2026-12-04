"""Pure electromechanical equations and input validation for a 3-phase induction motor.

Model scope:
    Simplified steady-state / quasi-dynamic equivalent circuit & mechanical relations.
    This is NOT a full electromagnetic dq-axis transient model.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

SQRT_3 = math.sqrt(3.0)


def _require_finite(value: float, name: str) -> float:
    """Validate that a numeric input is finite (not NaN or +/-inf)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a real number, got {type(value).__name__}")
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be finite, got {value}")
    return val


def synchronous_speed_rpm(frequency_hz: float, poles: int) -> float:
    """Calculate synchronous stator magnetic field speed Ns = 120 * f / P (rpm)."""
    f = _require_finite(frequency_hz, "frequency_hz")
    if f <= 0.0:
        raise ValueError(f"frequency_hz must be > 0, got {f}")
    if isinstance(poles, bool) or not isinstance(poles, int):
        raise ValueError(f"poles must be an integer, got {type(poles).__name__}")
    if poles < 2 or poles % 2 != 0:
        raise ValueError(f"poles must be an even integer >= 2, got {poles}")
    return 120.0 * f / float(poles)


def slip_ratio(sync_speed_rpm: float, rotor_speed_rpm: float) -> float:
    """Calculate per-unit rotor slip s = (Ns - Nr) / Ns in [0, 1]."""
    ns = _require_finite(sync_speed_rpm, "sync_speed_rpm")
    nr = _require_finite(rotor_speed_rpm, "rotor_speed_rpm")
    if ns <= 0.0:
        raise ValueError(f"sync_speed_rpm must be > 0, got {ns}")
    if nr < 0.0:
        raise ValueError(f"rotor_speed_rpm cannot be negative, got {nr}")
    slip = (ns - nr) / ns
    if slip < -1e-9 or slip > 1.0 + 1e-9:
        raise ValueError(
            f"slip must be within [0, 1], got {slip:.6f} (Ns={ns}, Nr={nr})"
        )
    return min(1.0, max(0.0, slip))


def apparent_power_va(line_voltage_v: float, line_current_a: float) -> float:
    """Calculate 3-phase apparent power S = sqrt(3) * VL * IL (VA)."""
    vl = _require_finite(line_voltage_v, "line_voltage_v")
    il = _require_finite(line_current_a, "line_current_a")
    if vl < 0.0:
        raise ValueError(f"line_voltage_v cannot be negative, got {vl}")
    if il < 0.0:
        raise ValueError(f"line_current_a cannot be negative, got {il}")
    return SQRT_3 * vl * il


def active_input_power_w(
    line_voltage_v: float, line_current_a: float, power_factor: float
) -> float:
    """Calculate 3-phase active input power P_in = sqrt(3) * VL * IL * PF (W)."""
    pf = _require_finite(power_factor, "power_factor")
    if pf < 0.0 or pf > 1.0:
        raise ValueError(f"power_factor must be in [0, 1], got {pf}")
    s_va = apparent_power_va(line_voltage_v, line_current_a)
    return s_va * pf


def reactive_power_var(apparent_va: float, active_w: float) -> float:
    """Calculate 3-phase reactive power Q = sqrt(S^2 - P^2) (var)."""
    s_va = _require_finite(apparent_va, "apparent_va")
    p_w = _require_finite(active_w, "active_w")
    if s_va < 0.0:
        raise ValueError(f"apparent_va cannot be negative, got {s_va}")
    if p_w < 0.0:
        raise ValueError(f"active_w cannot be negative, got {p_w}")
    if p_w > s_va + 1e-6:
        raise ValueError(
            f"active_w ({p_w}) cannot exceed apparent_va ({s_va})"
        )
    diff_sq = max(0.0, s_va * s_va - p_w * p_w)
    return math.sqrt(diff_sq)


def angular_velocity_rad_s(speed_rpm: float) -> float:
    """Convert shaft speed from rpm to angular velocity omega = 2 * pi * N / 60 (rad/s)."""
    n = _require_finite(speed_rpm, "speed_rpm")
    if n < 0.0:
        raise ValueError(f"speed_rpm cannot be negative, got {n}")
    return 2.0 * math.pi * n / 60.0


def mechanical_power_w(active_power_w: float, efficiency: float) -> float:
    """Calculate mechanical shaft output power P_mech = P_in * efficiency (W)."""
    p_in = _require_finite(active_power_w, "active_power_w")
    eta = _require_finite(efficiency, "efficiency")
    if p_in < 0.0:
        raise ValueError(f"active_power_w cannot be negative, got {p_in}")
    if eta < 0.0 or eta > 1.0:
        raise ValueError(f"efficiency must be in [0, 1], got {eta}")
    return p_in * eta


def shaft_torque_nm(mech_power_w: float, omega_rad_s: float) -> float:
    """Calculate shaft torque T = P_mech / omega (N·m). Returns 0.0 when omega == 0 and P_mech == 0."""
    p_mech = _require_finite(mech_power_w, "mech_power_w")
    omega = _require_finite(omega_rad_s, "omega_rad_s")
    if p_mech < 0.0:
        raise ValueError(f"mech_power_w cannot be negative, got {p_mech}")
    if omega < 0.0:
        raise ValueError(f"omega_rad_s cannot be negative, got {omega}")
    if omega == 0.0:
        if p_mech > 1e-9:
            raise ValueError(
                "Cannot have non-zero mechanical power when angular velocity is zero"
            )
        return 0.0
    return p_mech / omega


def current_unbalance_percent(phase_currents_a: Sequence[float]) -> float:
    """Calculate NEMA/IEC current unbalance % = max(|I_i - I_avg|) / I_avg * 100."""
    if len(phase_currents_a) != 3:
        raise ValueError(
            f"Expected exactly 3 phase currents, got {len(phase_currents_a)}"
        )
    currents = [
        _require_finite(val, f"phase_current[{idx}]")
        for idx, val in enumerate(phase_currents_a)
    ]
    for idx, val in enumerate(currents):
        if val < 0.0:
            raise ValueError(f"phase_current[{idx}] cannot be negative, got {val}")
    avg = sum(currents) / 3.0
    if avg == 0.0:
        return 0.0
    max_dev = max(abs(i - avg) for i in currents)
    return (max_dev / avg) * 100.0


@dataclass(frozen=True)
class SteadyStateCharacteristics:
    """Quasi-steady operating targets derived from load fraction and motor parameters."""

    sync_speed_rpm: float
    target_speed_rpm: float
    slip: float
    line_current_a: float
    power_factor: float
    efficiency: float


def compute_steady_state_characteristics(
    load_fraction: float,
    rated_frequency_hz: float,
    poles: int,
    rated_speed_rpm: float,
    rated_current_a: float,
    no_load_current_a: float,
    rated_power_factor: float,
    rated_efficiency: float,
    efficiency_penalty: float = 0.0,
    slip_multiplier: float = 1.0,
) -> SteadyStateCharacteristics:
    """Compute illustrative steady-state target speed, slip, current, PF, and efficiency.

    Args:
        load_fraction: Effective mechanical load ratio (0.0 to ~1.4 during overload).
        rated_frequency_hz: Electrical frequency in Hz (> 0).
        poles: Even number of poles (>= 2).
        rated_speed_rpm: Rated rotor speed in rpm.
        rated_current_a: Rated line current in A.
        no_load_current_a: Magnetizing no-load line current in A.
        rated_power_factor: Rated power factor in (0, 1].
        rated_efficiency: Rated efficiency in (0, 1].
        efficiency_penalty: Fault-induced efficiency reduction in [0, 0.4].
        slip_multiplier: Fault-induced slip factor (>= 1.0).
    """
    lf = _require_finite(load_fraction, "load_fraction")
    if lf < 0.0 or lf > 2.0:
        raise ValueError(f"load_fraction must be in [0, 2.0], got {lf}")
    if slip_multiplier <= 0.0:
        raise ValueError(f"slip_multiplier must be > 0, got {slip_multiplier}")
    if efficiency_penalty < 0.0 or efficiency_penalty > 0.5:
        raise ValueError(
            f"efficiency_penalty must be in [0, 0.5], got {efficiency_penalty}"
        )

    ns = synchronous_speed_rpm(rated_frequency_hz, poles)
    rated_slip = slip_ratio(ns, rated_speed_rpm)
    no_load_slip = min(0.002, rated_slip * 0.1)

    # Slip rises roughly linearly with load, with mild saturation/increase at overload
    raw_slip = (
        no_load_slip + (rated_slip - no_load_slip) * lf * (0.9 + 0.1 * lf)
    ) * slip_multiplier
    slip = min(0.35, max(0.0, raw_slip))
    target_speed = ns * (1.0 - slip)

    # Power factor rises from magnetizing (~0.22) at no-load to rated_pf at lf=1.0
    no_load_pf = 0.22
    if lf <= 1.0:
        pf = no_load_pf + (rated_power_factor - no_load_pf) * (
            1.0 - math.exp(-3.8 * lf)
        ) / (1.0 - math.exp(-3.8))
    else:
        # Mild peak around 1.05x then slight drop under heavy overload
        pf = rated_power_factor + 0.015 * math.sin(min(1.0, (lf - 1.0) / 0.2) * math.pi) - 0.05 * max(0.0, lf - 1.15)
    pf = min(0.98, max(0.05, pf))

    # Efficiency rises smoothly from 0 at no-load to rated_efficiency at lf=1.0,
    # dropping under overload due to I^2*R losses.
    if lf == 0.0:
        eff = 0.0
    elif lf <= 1.0:
        eff = rated_efficiency * (1.0 - math.exp(-5.0 * lf)) / (1.0 - math.exp(-5.0))
    else:
        eff = rated_efficiency - 0.14 * ((lf - 1.0) ** 1.3)
    eff = max(0.0, min(0.99, eff - efficiency_penalty)) if lf > 0.0 else 0.0

    # Line current blends magnetizing quadrature component (I_0) and active load component
    # so at lf=0 -> no_load_current_a, and at lf=1.0 -> rated_current_a.
    active_rated_comp = math.sqrt(
        max(0.0, rated_current_a * rated_current_a - no_load_current_a * no_load_current_a)
    )
    eff_ratio = (rated_efficiency / max(0.25, eff)) if lf > 0.25 else 1.0
    load_active_comp = active_rated_comp * lf * (1.0 + 0.12 * max(0.0, lf - 1.0)) * (
        0.5 + 0.5 * eff_ratio
    )
    line_current = math.sqrt(no_load_current_a * no_load_current_a + load_active_comp * load_active_comp)

    return SteadyStateCharacteristics(
        sync_speed_rpm=ns,
        target_speed_rpm=target_speed,
        slip=slip,
        line_current_a=line_current,
        power_factor=pf,
        efficiency=eff,
    )
