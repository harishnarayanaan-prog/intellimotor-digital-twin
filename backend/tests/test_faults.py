"""Unit and statistical distinguishability tests for all 6 simulated faults."""

import numpy as np
import pytest

from app.domain.faults import FaultType, validate_fault_severity
from app.domain.simulator import MotorSimulator
from app.domain.state_machine import MotorState


def _run_to_steady_state(sim: MotorSimulator, load_pct: float = 80.0, steps: int = 80) -> None:
    sim.set_load(load_pct)
    sim.start()
    for _ in range(steps):
        sim.step()


def test_fault_severity_validation() -> None:
    assert validate_fault_severity(FaultType.NORMAL, 0.8) == 0.0
    assert validate_fault_severity(FaultType.OVERLOAD, 0.5) == 0.5
    with pytest.raises(ValueError):
        validate_fault_severity(FaultType.OVERLOAD, -0.1)
    with pytest.raises(ValueError):
        validate_fault_severity(FaultType.OVERLOAD, 1.01)


def test_overload_effect_trip_and_recovery() -> None:
    sim = MotorSimulator(seed=10, sample_rate_hz=10.0)
    _run_to_steady_state(sim, load_pct=75.0, steps=60)
    baseline = sim.step()

    sim.activate_fault(FaultType.OVERLOAD, severity=0.95)
    # Run 6 seconds (< 10s trip duration) to verify overload effects before trip
    for _ in range(60):
        ov_frame = sim.step()

    assert ov_frame.effective_load_percent > 130.0
    assert ov_frame.line_current_a > sim.motor_cfg.rated_current_a * 1.25
    assert ov_frame.slip > baseline.slip
    assert ov_frame.winding_temp_c > baseline.winding_temp_c
    assert ov_frame.efficiency < baseline.efficiency
    assert any(a.code == "OVERLOAD_CURRENT" for a in ov_frame.alerts)

    # Continue past 10s trip duration -> protective trip triggers
    for _ in range(60):
        trip_frame = sim.step()
        if trip_frame.tripped:
            break
    assert trip_frame.tripped is True
    assert trip_frame.motor_state in (MotorState.STOPPING, MotorState.STOPPED)
    assert any(a.code == "OVERLOAD_TRIP" for a in trip_frame.alerts)

    # Reset recovers completely
    sim.reset()
    assert sim.tripped is False
    assert sim.active_fault == FaultType.NORMAL
    assert sim.state == MotorState.STOPPED


def test_phase_imbalance_per_phase_divergence_and_clear() -> None:
    sim = MotorSimulator(seed=20, sample_rate_hz=10.0)
    _run_to_steady_state(sim, load_pct=85.0, steps=60)
    baseline = sim.step()
    assert baseline.current_unbalance_percent < 2.0

    sim.activate_fault(FaultType.PHASE_IMBALANCE, severity=1.0)
    for _ in range(40):
        f = sim.step()

    assert f.current_unbalance_percent >= 15.0
    phases = [f.phase_currents_a.phase_a_a, f.phase_currents_a.phase_b_a, f.phase_currents_a.phase_c_a]
    assert max(phases) - min(phases) > 2.0
    assert f.vibration_rms_mm_s > baseline.vibration_rms_mm_s
    assert any(a.code == "PHASE_UNBALANCE_HIGH" for a in f.alerts)

    # Clear fault recovers unbalance back to normal
    sim.clear_fault()
    for _ in range(10):
        recovered = sim.step()
    assert recovered.active_fault == FaultType.NORMAL
    assert recovered.current_unbalance_percent < 3.0


def test_overheating_reduces_cooling_past_alarm() -> None:
    sim = MotorSimulator(seed=30, sample_rate_hz=10.0)
    _run_to_steady_state(sim, load_pct=90.0, steps=150)
    normal_temp = sim.last_frame.winding_temp_c
    assert normal_temp < sim.motor_cfg.winding_alarm_temp_c

    sim.activate_fault(FaultType.OVERHEATING, severity=1.0)
    for _ in range(450):  # 45s thermal climb
        f = sim.step()
    assert f.winding_temp_c > sim.motor_cfg.winding_alarm_temp_c
    assert any(a.code == "WINDING_TEMP_HIGH" for a in f.alerts)


def test_bearing_degradation_and_rotor_imbalance_and_abnormal_vibration() -> None:
    # Bearing degradation raises bearing temp past 90 C alarm & HF vibration
    sim_b = MotorSimulator(seed=40, sample_rate_hz=10.0)
    _run_to_steady_state(sim_b, load_pct=80.0, steps=100)
    sim_b.activate_fault(FaultType.BEARING_DEGRADATION, severity=1.0)
    for _ in range(550):
        fb = sim_b.step()
    assert fb.bearing_temp_c > sim_b.motor_cfg.bearing_alarm_temp_c
    assert fb.vibration_bands_mm_s.high_freq_bearing_mm_s > 3.0
    assert any(a.code == "BEARING_TEMP_HIGH" for a in fb.alerts)

    # Rotor imbalance raises 1x vibration band
    sim_r = MotorSimulator(seed=41, sample_rate_hz=10.0)
    _run_to_steady_state(sim_r, load_pct=80.0, steps=60)
    sim_r.activate_fault(FaultType.ROTOR_IMBALANCE, severity=1.0)
    fr = sim_r.step()
    assert fr.vibration_bands_mm_s.one_x_mm_s > 3.5

    # Abnormal vibration is high even at very low load (10%)
    sim_v = MotorSimulator(seed=42, sample_rate_hz=10.0)
    _run_to_steady_state(sim_v, load_pct=10.0, steps=60)
    normal_low_load_vib = sim_v.last_frame.vibration_rms_mm_s
    sim_v.activate_fault(FaultType.ABNORMAL_VIBRATION, severity=0.9)
    fv = sim_v.step()
    assert fv.vibration_rms_mm_s > normal_low_load_vib + 3.0
    assert fv.vibration_bands_mm_s.broadband_mm_s > 3.5


@pytest.mark.parametrize(
    "fault_type,metric_extractor",
    [
        (FaultType.OVERLOAD, lambda f: f.line_current_a),
        (FaultType.BEARING_DEGRADATION, lambda f: f.bearing_temp_c),
        (FaultType.ROTOR_IMBALANCE, lambda f: f.vibration_bands_mm_s.one_x_mm_s),
        (FaultType.PHASE_IMBALANCE, lambda f: f.current_unbalance_percent),
        (FaultType.OVERHEATING, lambda f: f.winding_temp_c),
        (FaultType.ABNORMAL_VIBRATION, lambda f: f.vibration_rms_mm_s),
    ],
)
def test_each_fault_statistically_distinguishable_from_normal(
    fault_type: FaultType, metric_extractor
) -> None:
    """Verify Welch/z separation (> 5 sigma) between normal and every fault mode."""
    sim_normal = MotorSimulator(seed=101, sample_rate_hz=10.0)
    _run_to_steady_state(sim_normal, load_pct=80.0, steps=150)
    normal_vals = np.array([metric_extractor(sim_normal.step()) for _ in range(50)])

    sim_fault = MotorSimulator(seed=102, sample_rate_hz=10.0)
    _run_to_steady_state(sim_fault, load_pct=80.0, steps=50)
    sim_fault.activate_fault(fault_type, severity=0.8)
    # Allow thermal faults to develop before sampling window; avoid overload trip during warmup
    warmup = 45 if fault_type == FaultType.OVERLOAD else 180
    for _ in range(warmup):
        sim_fault.step()
    fault_vals = np.array([metric_extractor(sim_fault.step()) for _ in range(50)])

    diff = float(np.mean(fault_vals) - np.mean(normal_vals))
    pooled_se = float(
        np.sqrt(
            (np.var(normal_vals, ddof=1) + np.var(fault_vals, ddof=1)) / len(normal_vals)
            + 1e-12
        )
    )
    z_score = diff / pooled_se
    assert z_score > 5.0
