"""Unit tests for thermal, vibration, state machine, and deterministic simulator."""

import math
import pytest

from app.domain.state_machine import InvalidStateTransitionError, MotorState, MotorStateMachine
from app.domain.thermal import (
    compute_bearing_heat_in_w,
    compute_winding_heat_in_w,
    step_thermal_temp_c,
    thermal_derivative_c_per_s,
)
from app.domain.vibration import compute_vibration_rms
from app.domain.faults import FaultType
from app.domain.simulator import MotorSimulator
from app.ml.dataset import generate_synthetic_dataset


def test_thermal_ode_and_convergence() -> None:
    d_t = thermal_derivative_c_per_s(
        temp_c=30.0,
        ambient_temp_c=30.0,
        heat_in_w=400.0,
        r_th_c_per_w=0.1,
        c_th_j_per_c=100.0,
    )
    assert d_t == pytest.approx(4.0)

    # Steady state T_ss = T_amb + heat_in * R_th = 30 + 400 * 0.1 = 70 C
    temp = 30.0
    for _ in range(500):
        temp = step_thermal_temp_c(temp, 30.0, 400.0, 0.1, 100.0, dt_s=0.5)
    assert temp == pytest.approx(70.0, abs=1e-3)

    with pytest.raises(ValueError):
        step_thermal_temp_c(30.0, 30.0, -10.0, 0.1, 100.0, dt_s=0.1)
    with pytest.raises(ValueError):
        step_thermal_temp_c(30.0, 30.0, 100.0, 0.0, 100.0, dt_s=0.1)
    with pytest.raises(ValueError):
        step_thermal_temp_c(30.0, 30.0, 100.0, 0.1, 100.0, dt_s=0.0)


def test_winding_heat_increases_with_unbalance() -> None:
    balanced = compute_winding_heat_in_w([8.5, 8.5, 8.5], r_eq_ohm=6.0)
    unbalanced = compute_winding_heat_in_w([10.2, 8.075, 7.225], r_eq_ohm=6.0)
    assert unbalanced > balanced
    assert compute_bearing_heat_in_w(0.0, 1440.0, 0.5) == 0.0


def test_vibration_scales_with_speed_and_load() -> None:
    stopped = compute_vibration_rms(0.0, 1440.0, 1.0, 0.65, 0.55, 0.45)
    assert stopped.total_rms_mm_s == 0.0

    low_load = compute_vibration_rms(1440.0, 1440.0, 0.2, 0.65, 0.55, 0.45)
    high_load = compute_vibration_rms(1440.0, 1440.0, 1.0, 0.65, 0.55, 0.45)
    low_speed = compute_vibration_rms(720.0, 1440.0, 1.0, 0.65, 0.55, 0.45)
    assert high_load.total_rms_mm_s > low_load.total_rms_mm_s
    assert high_load.total_rms_mm_s > low_speed.total_rms_mm_s


def test_state_machine_transitions() -> None:
    sm = MotorStateMachine()
    assert sm.state == MotorState.STOPPED

    with pytest.raises(InvalidStateTransitionError):
        sm.request_stop()

    assert sm.request_start() == MotorState.STARTING
    with pytest.raises(InvalidStateTransitionError):
        sm.request_start()

    assert sm.complete_startup() == MotorState.RUNNING
    with pytest.raises(InvalidStateTransitionError):
        sm.request_start()

    assert sm.request_stop() == MotorState.STOPPING
    with pytest.raises(InvalidStateTransitionError):
        sm.request_stop()

    assert sm.complete_stop() == MotorState.STOPPED
    assert sm.reset() == MotorState.STOPPED


def test_simulator_lifecycle_inrush_load_and_stop() -> None:
    sim = MotorSimulator(seed=42, sample_rate_hz=10.0)
    assert sim.state == MotorState.STOPPED
    assert sim.last_frame.source == "simulated"

    # Start and observe startup inrush then settle into RUNNING
    sim.start()
    startup_currents: list[float] = []
    states_seen: set[MotorState] = set()
    for _ in range(45):  # 4.5 seconds (> 3.0s startup_duration_s)
        frame = sim.step()
        assert frame.source == "simulated"
        states_seen.add(frame.motor_state)
        if frame.motor_state == MotorState.STARTING:
            startup_currents.append(frame.line_current_a)

    assert MotorState.STARTING in states_seen
    assert MotorState.RUNNING in states_seen
    assert sim.state == MotorState.RUNNING
    assert max(startup_currents) > sim.motor_cfg.rated_current_a * 2.5

    # Steady state at 50% vs 100% load
    sim.set_load(50.0)
    for _ in range(25):
        f_low = sim.step()
    sim.set_load(100.0)
    for _ in range(25):
        f_high = sim.step()

    assert f_high.line_current_a > f_low.line_current_a
    assert f_high.slip > f_low.slip
    assert f_high.torque_nm > f_low.torque_nm
    assert f_high.winding_temp_c > f_low.winding_temp_c
    # Verify equations hold on live telemetry
    assert f_high.apparent_power_va == pytest.approx(
        math.sqrt(3.0) * f_high.line_voltage_v * f_high.line_current_a, rel=1e-3
    )

    # Stop and coast down to STOPPED
    sim.stop()
    for _ in range(50):
        f_stop = sim.step()
        if f_stop.motor_state == MotorState.STOPPED:
            break
    assert sim.state == MotorState.STOPPED
    assert f_stop.speed_rpm == 0.0
    assert f_stop.line_current_a == 0.0

    # Reset restores sequence=0 and ambient temps
    sim.reset()
    assert sim.sequence == 0
    assert sim.state == MotorState.STOPPED
    assert sim.last_frame.winding_temp_c == pytest.approx(sim.motor_cfg.ambient_temp_c)


def test_simulator_determinism_same_seed_and_variation_different_seed() -> None:
    def run_sequence(seed: int) -> list[dict]:
        s = MotorSimulator(seed=seed, sample_rate_hz=10.0)
        s.start()
        frames = [s.step().model_dump() for _ in range(60)]
        s.set_load(105.0)
        frames.extend(s.step().model_dump() for _ in range(20))
        return frames

    run_a = run_sequence(seed=777)
    run_b = run_sequence(seed=777)
    run_c = run_sequence(seed=888)

    assert run_a == run_b
    assert run_a != run_c


def test_simulator_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        MotorSimulator(sample_rate_hz=0.0)
    sim = MotorSimulator(seed=1)
    with pytest.raises(ValueError):
        sim.set_load(-5.0)
    with pytest.raises(ValueError):
        sim.set_load(125.0)
    with pytest.raises(ValueError):
        sim.step(dt_s=0.0)


def test_dataset_generation_determinism_across_independent_runs() -> None:
    kwargs = {
        "normal_seeds": [101, 102],
        "fault_seeds_per_type": {
            FaultType.OVERLOAD: [201],
            FaultType.BEARING_DEGRADATION: [301],
        },
        "sample_rate_hz": 10.0,
    }
    runs_a, meta_a = generate_synthetic_dataset(**kwargs)
    runs_b, meta_b = generate_synthetic_dataset(**kwargs)

    assert meta_a == meta_b
    assert len(runs_a) == len(runs_b) == 4
    for ra, rb in zip(runs_a, runs_b, strict=True):
        assert ra.run_id == rb.run_id
        assert [f.model_dump() for f in ra.frames] == [f.model_dump() for f in rb.frames]
