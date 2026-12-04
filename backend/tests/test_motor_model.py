"""Unit tests for pure induction motor equations and validation."""

import math
import pytest

from app.config import DEFAULT_MOTOR_CONFIG
from app.domain.motor_model import (
    active_input_power_w,
    angular_velocity_rad_s,
    apparent_power_va,
    compute_steady_state_characteristics,
    current_unbalance_percent,
    mechanical_power_w,
    reactive_power_var,
    shaft_torque_nm,
    slip_ratio,
    synchronous_speed_rpm,
)


def test_synchronous_speed_and_slip() -> None:
    ns = synchronous_speed_rpm(50.0, 4)
    assert ns == pytest.approx(1500.0)
    assert synchronous_speed_rpm(60.0, 4) == pytest.approx(1800.0)
    assert synchronous_speed_rpm(50.0, 2) == pytest.approx(3000.0)

    slip = slip_ratio(ns, 1440.0)
    assert slip == pytest.approx(0.04)
    assert slip_ratio(ns, 1500.0) == pytest.approx(0.0)
    assert slip_ratio(ns, 0.0) == pytest.approx(1.0)


def test_power_and_torque_equations() -> None:
    vl = 400.0
    il = 8.5
    pf = 0.82
    eta = 0.83
    rpm = 1440.0

    s_va = apparent_power_va(vl, il)
    assert s_va == pytest.approx(math.sqrt(3.0) * 400.0 * 8.5, rel=1e-9)

    p_in = active_input_power_w(vl, il, pf)
    assert p_in == pytest.approx(s_va * pf, rel=1e-9)

    q_var = reactive_power_var(s_va, p_in)
    assert q_var == pytest.approx(math.sqrt(s_va**2 - p_in**2), rel=1e-9)
    assert math.hypot(p_in, q_var) == pytest.approx(s_va, rel=1e-9)

    omega = angular_velocity_rad_s(rpm)
    assert omega == pytest.approx(2.0 * math.pi * 1440.0 / 60.0, rel=1e-9)

    p_mech = mechanical_power_w(p_in, eta)
    assert p_mech == pytest.approx(p_in * eta, rel=1e-9)

    torque = shaft_torque_nm(p_mech, omega)
    assert torque == pytest.approx(p_mech / omega, rel=1e-9)
    # Illustrative rated output is ~4.0 kW and torque ~26.6 Nm
    assert 3950.0 <= p_mech <= 4060.0
    assert 26.0 <= torque <= 27.0


def test_zero_speed_zero_power_torque_is_zero() -> None:
    assert angular_velocity_rad_s(0.0) == 0.0
    assert shaft_torque_nm(0.0, 0.0) == 0.0


def test_current_unbalance_percent() -> None:
    assert current_unbalance_percent([8.5, 8.5, 8.5]) == pytest.approx(0.0)
    assert current_unbalance_percent([0.0, 0.0, 0.0]) == pytest.approx(0.0)
    # avg = 10.0, max dev = 2.0 => 20%
    assert current_unbalance_percent([12.0, 9.0, 9.0]) == pytest.approx(20.0)


@pytest.mark.parametrize(
    "fn,args",
    [
        (synchronous_speed_rpm, (-50.0, 4)),
        (synchronous_speed_rpm, (0.0, 4)),
        (synchronous_speed_rpm, (50.0, 3)),
        (synchronous_speed_rpm, (50.0, 0)),
        (synchronous_speed_rpm, (float("nan"), 4)),
        (slip_ratio, (1500.0, -10.0)),
        (slip_ratio, (1500.0, 1550.0)),
        (slip_ratio, (0.0, 0.0)),
        (apparent_power_va, (-400.0, 8.5)),
        (apparent_power_va, (400.0, -1.0)),
        (active_input_power_w, (400.0, 8.5, -0.1)),
        (active_input_power_w, (400.0, 8.5, 1.05)),
        (reactive_power_var, (1000.0, 1200.0)),
        (angular_velocity_rad_s, (-100.0,)),
        (mechanical_power_w, (1000.0, -0.1)),
        (mechanical_power_w, (1000.0, 1.1)),
        (shaft_torque_nm, (100.0, 0.0)),
        (shaft_torque_nm, (-10.0, 100.0)),
        (current_unbalance_percent, ([8.0, 8.0],)),
        (current_unbalance_percent, ([8.0, -1.0, 8.0],)),
    ],
)
def test_reject_non_physical_inputs(fn, args) -> None:
    with pytest.raises(ValueError):
        fn(*args)


def test_steady_state_characteristics_nominal_and_overload() -> None:
    cfg = DEFAULT_MOTOR_CONFIG
    nominal = compute_steady_state_characteristics(
        load_fraction=1.0,
        rated_frequency_hz=cfg.rated_frequency_hz,
        poles=cfg.poles,
        rated_speed_rpm=cfg.rated_speed_rpm,
        rated_current_a=cfg.rated_current_a,
        no_load_current_a=cfg.no_load_current_a,
        rated_power_factor=cfg.rated_power_factor,
        rated_efficiency=cfg.rated_efficiency,
    )
    assert nominal.sync_speed_rpm == pytest.approx(1500.0)
    assert nominal.target_speed_rpm == pytest.approx(1440.0, abs=0.5)
    assert nominal.line_current_a == pytest.approx(cfg.rated_current_a, abs=0.05)
    assert nominal.power_factor == pytest.approx(cfg.rated_power_factor, abs=0.01)
    assert nominal.efficiency == pytest.approx(cfg.rated_efficiency, abs=0.01)

    overload = compute_steady_state_characteristics(
        load_fraction=1.35,
        rated_frequency_hz=cfg.rated_frequency_hz,
        poles=cfg.poles,
        rated_speed_rpm=cfg.rated_speed_rpm,
        rated_current_a=cfg.rated_current_a,
        no_load_current_a=cfg.no_load_current_a,
        rated_power_factor=cfg.rated_power_factor,
        rated_efficiency=cfg.rated_efficiency,
    )
    assert overload.line_current_a > cfg.rated_current_a * 1.25
    assert overload.slip > nominal.slip
    assert overload.target_speed_rpm < nominal.target_speed_rpm
    assert overload.efficiency < nominal.efficiency
