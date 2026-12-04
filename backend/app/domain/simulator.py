"""Deterministic seeded 3-phase induction motor digital twin simulator."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
import numpy as np

from app.config import (
    DEFAULT_MOTOR_CONFIG,
    DEFAULT_SIMULATION_CONFIG,
    DEFAULT_THERMAL_CONFIG,
    DEFAULT_VIBRATION_CONFIG,
    MotorConfig,
    SimulationConfig,
    ThermalConfig,
    VibrationConfig,
)
from app.domain.faults import FaultModifiers, FaultType, compute_fault_modifiers, validate_fault_severity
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
from app.domain.state_machine import MotorState, MotorStateMachine
from app.domain.thermal import (
    compute_bearing_heat_in_w,
    compute_winding_heat_in_w,
    step_thermal_temp_c,
)
from app.domain.vibration import compute_vibration_rms
from app.schemas.telemetry import (
    AlertItem,
    PhaseCurrents,
    TelemetryFrame,
    VibrationBands,
)

DEFAULT_EPOCH_UTC = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)


class MotorSimulator:
    """Deterministic, seeded simulator for a 3-phase induction motor digital twin."""

    def __init__(
        self,
        seed: int | None = None,
        sample_rate_hz: float | None = None,
        motor_config: MotorConfig = DEFAULT_MOTOR_CONFIG,
        thermal_config: ThermalConfig = DEFAULT_THERMAL_CONFIG,
        vibration_config: VibrationConfig = DEFAULT_VIBRATION_CONFIG,
        sim_config: SimulationConfig = DEFAULT_SIMULATION_CONFIG,
        base_timestamp: datetime | None = None,
    ) -> None:
        self.motor_cfg = motor_config
        self.thermal_cfg = thermal_config
        self.vib_cfg = vibration_config
        self.sim_cfg = sim_config

        self.seed = sim_config.default_seed if seed is None else int(seed)
        rate = sim_config.sample_rate_hz if sample_rate_hz is None else float(sample_rate_hz)
        if rate <= 0.0:
            raise ValueError(f"sample_rate_hz must be > 0, got {rate}")
        self.sample_rate_hz = rate
        self.default_dt_s = 1.0 / rate
        self.base_timestamp = base_timestamp or DEFAULT_EPOCH_UTC

        self._rng = np.random.default_rng(self.seed)
        self._sm = MotorStateMachine()

        self._sequence: int = 0
        self._sim_time_s: float = 0.0
        self._load_setpoint_percent: float = 75.0
        self._active_fault: FaultType = FaultType.NORMAL
        self._fault_severity: float = 0.0

        self._speed_rpm: float = 0.0
        self._winding_temp_c: float = self.motor_cfg.ambient_temp_c
        self._bearing_temp_c: float = self.motor_cfg.ambient_temp_c
        self._overcurrent_timer_s: float = 0.0
        self._tripped: bool = False
        self._last_frame: TelemetryFrame = self._build_idle_frame()

    @property
    def state(self) -> MotorState:
        return self._sm.state

    @property
    def active_fault(self) -> FaultType:
        return self._active_fault

    @property
    def fault_severity(self) -> float:
        return self._fault_severity

    @property
    def load_setpoint_percent(self) -> float:
        return self._load_setpoint_percent

    @property
    def sequence(self) -> int:
        return self._sequence

    @property
    def sim_time_s(self) -> float:
        return self._sim_time_s

    @property
    def tripped(self) -> bool:
        return self._tripped

    @property
    def last_frame(self) -> TelemetryFrame:
        return self._last_frame

    def start(self) -> MotorState:
        """Command motor startup (STOPPED -> STARTING)."""
        self._tripped = False
        self._overcurrent_timer_s = 0.0
        return self._sm.request_start()

    def stop(self) -> MotorState:
        """Command motor stop (STARTING/RUNNING -> STOPPING)."""
        return self._sm.request_stop()

    def reset(self, new_seed: int | None = None) -> MotorState:
        """Reset simulator to initial STOPPED ambient state with deterministic RNG."""
        if new_seed is not None:
            self.seed = int(new_seed)
        self._rng = np.random.default_rng(self.seed)
        self._sm.reset()
        self._sequence = 0
        self._sim_time_s = 0.0
        self._active_fault = FaultType.NORMAL
        self._fault_severity = 0.0
        self._speed_rpm = 0.0
        self._winding_temp_c = self.motor_cfg.ambient_temp_c
        self._bearing_temp_c = self.motor_cfg.ambient_temp_c
        self._overcurrent_timer_s = 0.0
        self._tripped = False
        self._last_frame = self._build_idle_frame()
        return self._sm.state

    def set_load(self, load_percent: float) -> float:
        """Update mechanical load setpoint in [0, 120] %."""
        if load_percent < 0.0 or load_percent > 120.0 or not math.isfinite(load_percent):
            raise ValueError(f"load_percent must be in [0, 120], got {load_percent}")
        self._load_setpoint_percent = float(load_percent)
        return self._load_setpoint_percent

    def activate_fault(self, fault_type: FaultType, severity: float) -> tuple[FaultType, float]:
        """Activate a simulated fault with severity in [0, 1]."""
        validated_s = validate_fault_severity(fault_type, severity)
        if fault_type == FaultType.NORMAL or validated_s == 0.0:
            self._active_fault = FaultType.NORMAL
            self._fault_severity = 0.0
        else:
            self._active_fault = fault_type
            self._fault_severity = validated_s
        return self._active_fault, self._fault_severity

    def clear_fault(self) -> None:
        """Clear any active fault and restore normal mode."""
        self._active_fault = FaultType.NORMAL
        self._fault_severity = 0.0

    def _build_idle_frame(self) -> TelemetryFrame:
        ns = synchronous_speed_rpm(
            self.motor_cfg.rated_frequency_hz, self.motor_cfg.poles
        )
        ts = (self.base_timestamp + timedelta(seconds=self._sim_time_s)).isoformat()
        return TelemetryFrame(
            timestamp=ts,
            sim_time_s=round(self._sim_time_s, 4),
            sequence=self._sequence,
            source="simulated",
            motor_state=self._sm.state,
            active_fault=self._active_fault,
            fault_severity=self._fault_severity,
            tripped=self._tripped,
            load_setpoint_percent=self._load_setpoint_percent,
            effective_load_percent=0.0,
            frequency_hz=0.0,
            sync_speed_rpm=ns,
            speed_rpm=0.0,
            slip=1.0,
            line_voltage_v=0.0,
            line_current_a=0.0,
            phase_currents_a=PhaseCurrents(phase_a_a=0.0, phase_b_a=0.0, phase_c_a=0.0),
            current_unbalance_percent=0.0,
            power_factor=0.0,
            efficiency=0.0,
            apparent_power_va=0.0,
            active_power_w=0.0,
            reactive_power_var=0.0,
            mechanical_power_w=0.0,
            torque_nm=0.0,
            winding_temp_c=round(self._winding_temp_c, 3),
            bearing_temp_c=round(self._bearing_temp_c, 3),
            ambient_temp_c=self.motor_cfg.ambient_temp_c,
            vibration_rms_mm_s=0.0,
            vibration_bands_mm_s=VibrationBands(
                baseline_mm_s=0.0,
                one_x_mm_s=0.0,
                high_freq_bearing_mm_s=0.0,
                torque_ripple_mm_s=0.0,
                broadband_mm_s=0.0,
            ),
            alerts=[],
        )

    def _evaluate_alerts(
        self,
        winding_temp_c: float,
        bearing_temp_c: float,
        line_current_a: float,
        unbalance_pct: float,
        vibration_rms: float,
    ) -> list[AlertItem]:
        alerts: list[AlertItem] = []
        if self._tripped:
            alerts.append(
                AlertItem(
                    code="OVERLOAD_TRIP",
                    severity="critical",
                    message=(
                        f"Overload trip triggered: current exceeded "
                        f"{self.motor_cfg.overload_trip_ratio * 100:.0f}% rated for "
                        f">{self.motor_cfg.overload_trip_duration_s:.1f} s."
                    ),
                    metric="line_current_a",
                    value=round(line_current_a, 3),
                    threshold=round(
                        self.motor_cfg.rated_current_a * self.motor_cfg.overload_trip_ratio,
                        3,
                    ),
                )
            )
        elif (
            self._sm.state == MotorState.RUNNING
            and line_current_a
            > self.motor_cfg.rated_current_a * self.motor_cfg.overload_trip_ratio
        ):
            alerts.append(
                AlertItem(
                    code="OVERLOAD_CURRENT",
                    severity="warning",
                    message="Line current exceeds 125% rated threshold; trip timer active.",
                    metric="line_current_a",
                    value=round(line_current_a, 3),
                    threshold=round(
                        self.motor_cfg.rated_current_a * self.motor_cfg.overload_trip_ratio,
                        3,
                    ),
                )
            )

        if winding_temp_c >= self.motor_cfg.winding_alarm_temp_c:
            alerts.append(
                AlertItem(
                    code="WINDING_TEMP_HIGH",
                    severity="critical",
                    message=f"Stator winding temperature exceeded {self.motor_cfg.winding_alarm_temp_c:.1f} °C alarm.",
                    metric="winding_temp_c",
                    value=round(winding_temp_c, 2),
                    threshold=self.motor_cfg.winding_alarm_temp_c,
                )
            )
        if bearing_temp_c >= self.motor_cfg.bearing_alarm_temp_c:
            alerts.append(
                AlertItem(
                    code="BEARING_TEMP_HIGH",
                    severity="critical",
                    message=f"Bearing temperature exceeded {self.motor_cfg.bearing_alarm_temp_c:.1f} °C alarm.",
                    metric="bearing_temp_c",
                    value=round(bearing_temp_c, 2),
                    threshold=self.motor_cfg.bearing_alarm_temp_c,
                )
            )
        if unbalance_pct >= self.sim_cfg.phase_unbalance_alarm_pct:
            alerts.append(
                AlertItem(
                    code="PHASE_UNBALANCE_HIGH",
                    severity="warning",
                    message=f"Phase current unbalance exceeded {self.sim_cfg.phase_unbalance_alarm_pct:.1f}%.",
                    metric="current_unbalance_percent",
                    value=round(unbalance_pct, 2),
                    threshold=self.sim_cfg.phase_unbalance_alarm_pct,
                )
            )
        if vibration_rms >= self.vib_cfg.vibration_alarm_mm_s:
            alerts.append(
                AlertItem(
                    code="VIBRATION_HIGH",
                    severity="critical",
                    message=f"Vibration RMS exceeded {self.vib_cfg.vibration_alarm_mm_s:.1f} mm/s threshold.",
                    metric="vibration_rms_mm_s",
                    value=round(vibration_rms, 3),
                    threshold=self.vib_cfg.vibration_alarm_mm_s,
                )
            )
        return alerts

    def step(self, dt_s: float | None = None) -> TelemetryFrame:
        """Advance simulation by dt_s seconds and return a validated TelemetryFrame."""
        dt = self.default_dt_s if dt_s is None else float(dt_s)
        if dt <= 0.0 or not math.isfinite(dt):
            raise ValueError(f"dt_s must be > 0 and finite, got {dt}")

        self._sequence += 1
        self._sim_time_s += dt
        self._sm.advance_time(dt)

        ns = synchronous_speed_rpm(
            self.motor_cfg.rated_frequency_hz, self.motor_cfg.poles
        )
        mods: FaultModifiers = compute_fault_modifiers(
            self._active_fault, self._fault_severity, self._load_setpoint_percent
        )
        effective_load_pct = (
            mods.effective_load_percent_override
            if mods.effective_load_percent_override is not None
            else self._load_setpoint_percent
        )
        load_frac = effective_load_pct / 100.0

        chars = compute_steady_state_characteristics(
            load_fraction=load_frac,
            rated_frequency_hz=self.motor_cfg.rated_frequency_hz,
            poles=self.motor_cfg.poles,
            rated_speed_rpm=self.motor_cfg.rated_speed_rpm,
            rated_current_a=self.motor_cfg.rated_current_a,
            no_load_current_a=self.motor_cfg.no_load_current_a,
            rated_power_factor=self.motor_cfg.rated_power_factor,
            rated_efficiency=self.motor_cfg.rated_efficiency,
            efficiency_penalty=mods.efficiency_penalty,
            slip_multiplier=mods.slip_multiplier,
        )

        # 1. State-dependent speed, voltage, current, PF, efficiency
        state = self._sm.state
        if state == MotorState.STOPPED:
            freq_hz = 0.0
            vl_meas = 0.0
            il_target = 0.0
            pf = 0.0
            eff = 0.0
            self._speed_rpm = 0.0
            speed_meas = 0.0
            effective_load_pct_out = 0.0
            overcurrent_active = False

        elif state == MotorState.STARTING:
            freq_hz = self.motor_cfg.rated_frequency_hz
            p = min(1.0, self._sm.state_elapsed_s / self.sim_cfg.startup_duration_s)
            smooth_p = 3.0 * p * p - 2.0 * p * p * p
            self._speed_rpm = chars.target_speed_rpm * smooth_p

            # Inrush spike decays as rotor accelerates toward target speed
            inrush_peak = self.motor_cfg.rated_current_a * self.sim_cfg.inrush_multiplier
            inrush_decay = math.exp(-3.5 * p)
            il_target = chars.line_current_a + (inrush_peak - chars.line_current_a) * inrush_decay
            pf = 0.35 + (chars.power_factor - 0.35) * smooth_p
            eff = chars.efficiency * smooth_p
            vl_meas = max(
                0.0,
                self.motor_cfg.rated_line_voltage_v
                + float(self._rng.normal(0.0, self.sim_cfg.voltage_noise_std_v)),
            )
            speed_meas = min(
                ns - 1e-4,
                max(
                    0.0,
                    self._speed_rpm
                    + float(self._rng.normal(0.0, self.sim_cfg.speed_noise_std_rpm)),
                ),
            )
            effective_load_pct_out = effective_load_pct
            overcurrent_active = False

            if p >= 1.0:
                self._speed_rpm = chars.target_speed_rpm
                self._sm.complete_startup()

        elif state == MotorState.RUNNING:
            freq_hz = self.motor_cfg.rated_frequency_hz
            # Smooth quasi-dynamic speed response when load changes
            tau_mech = 0.45
            alpha = 1.0 - math.exp(-dt / tau_mech)
            self._speed_rpm = self._speed_rpm + alpha * (
                chars.target_speed_rpm - self._speed_rpm
            )
            ripple = (
                mods.speed_ripple_amp_rpm
                * math.sin(2.0 * math.pi * max(1.0, self._speed_rpm / 60.0) * 0.25 * self._sim_time_s)
            )
            speed_meas = min(
                ns - 1e-4,
                max(
                    0.0,
                    self._speed_rpm
                    + ripple
                    + float(self._rng.normal(0.0, self.sim_cfg.speed_noise_std_rpm)),
                ),
            )
            vl_meas = max(
                0.0,
                self.motor_cfg.rated_line_voltage_v
                + float(self._rng.normal(0.0, self.sim_cfg.voltage_noise_std_v)),
            )
            il_target = chars.line_current_a
            pf = chars.power_factor
            eff = chars.efficiency
            effective_load_pct_out = effective_load_pct

            trip_threshold = (
                self.motor_cfg.rated_current_a * self.motor_cfg.overload_trip_ratio
            )
            overcurrent_active = il_target > trip_threshold
            if overcurrent_active:
                self._overcurrent_timer_s += dt
                if self._overcurrent_timer_s > self.motor_cfg.overload_trip_duration_s:
                    self._tripped = True
                    self._sm.force_trip_stop()
            else:
                self._overcurrent_timer_s = max(0.0, self._overcurrent_timer_s - dt)

        else:  # MotorState.STOPPING
            freq_hz = 0.0
            vl_meas = 0.0
            il_target = 0.0
            pf = 0.0
            eff = 0.0
            effective_load_pct_out = 0.0
            overcurrent_active = False

            decel_rate = self.motor_cfg.rated_speed_rpm / max(
                0.5, self.sim_cfg.stop_duration_s
            )
            load_brake = 1.0 + 0.35 * load_frac
            self._speed_rpm = max(0.0, self._speed_rpm - decel_rate * load_brake * dt)
            if self._speed_rpm <= 0.5:
                self._speed_rpm = 0.0
                speed_meas = 0.0
                self._sm.complete_stop()
            else:
                speed_meas = min(
                    ns - 1e-4,
                    max(
                        0.0,
                        self._speed_rpm
                        + float(self._rng.normal(0.0, self.sim_cfg.speed_noise_std_rpm)),
                    ),
                )

        # 2. Per-phase currents & equation-consistent electrical/mechanical metrics
        if il_target > 0.0:
            raw_phases = [
                max(
                    0.0,
                    il_target * mult
                    + float(self._rng.normal(0.0, self.sim_cfg.current_noise_std_a)),
                )
                for mult in mods.phase_multipliers
            ]
            il_meas = sum(raw_phases) / 3.0
        else:
            raw_phases = [0.0, 0.0, 0.0]
            il_meas = 0.0

        unbalance_pct = current_unbalance_percent(raw_phases)
        slip_val = slip_ratio(ns, speed_meas)
        s_va = apparent_power_va(vl_meas, il_meas)

        # Apply small torque/power ripple if phase imbalance active
        if il_meas > 0.0 and mods.torque_ripple_fraction > 0.0:
            ripple_mod = 1.0 + mods.torque_ripple_fraction * math.sin(
                2.0 * math.pi * 100.0 * 0.05 * self._sim_time_s
            )
            pf_eff = min(0.99, max(0.05, pf * ripple_mod))
        else:
            pf_eff = pf

        p_in_w = active_input_power_w(vl_meas, il_meas, pf_eff)
        q_var = reactive_power_var(s_va, p_in_w)
        omega = angular_velocity_rad_s(speed_meas)
        p_mech_w = mechanical_power_w(p_in_w, eff)
        torque = shaft_torque_nm(p_mech_w, omega) if omega > 0.0 else 0.0

        # 3. First-order thermal update (winding & bearing)
        energized = self._sm.state in (MotorState.STARTING, MotorState.RUNNING)
        core_loss = self.thermal_cfg.winding_core_loss_w if energized else 0.0
        extra_w_heat = mods.extra_winding_heat_w if energized else 0.0
        winding_heat = compute_winding_heat_in_w(
            raw_phases,
            r_eq_ohm=self.thermal_cfg.winding_r_eq_ohm,
            core_loss_w=core_loss,
            extra_heat_w=extra_w_heat,
        )
        r_th_w = (
            self.thermal_cfg.winding_r_th_c_per_w * mods.winding_r_th_multiplier
        )
        self._winding_temp_c = step_thermal_temp_c(
            self._winding_temp_c,
            self.motor_cfg.ambient_temp_c,
            winding_heat,
            r_th_w,
            self.thermal_cfg.winding_c_th_j_per_c,
            dt,
        )

        extra_b_heat = mods.extra_bearing_heat_w if self._speed_rpm > 0.0 else 0.0
        bearing_heat = compute_bearing_heat_in_w(
            self._speed_rpm,
            self.motor_cfg.rated_speed_rpm,
            load_frac,
            extra_friction_heat_w=extra_b_heat,
        )
        self._bearing_temp_c = step_thermal_temp_c(
            self._bearing_temp_c,
            self.motor_cfg.ambient_temp_c,
            bearing_heat,
            self.thermal_cfg.bearing_r_th_c_per_w,
            self.thermal_cfg.bearing_c_th_j_per_c,
            dt,
        )

        w_temp_meas = self._winding_temp_c + float(
            self._rng.normal(0.0, self.sim_cfg.temp_noise_std_c)
        )
        b_temp_meas = self._bearing_temp_c + float(
            self._rng.normal(0.0, self.sim_cfg.temp_noise_std_c)
        )

        # 4. Vibration RMS model
        vib_comp = compute_vibration_rms(
            speed_rpm=speed_meas,
            rated_speed_rpm=self.motor_cfg.rated_speed_rpm,
            load_fraction=load_frac,
            base_rms_mm_s=self.vib_cfg.base_rms_mm_s,
            speed_coeff_mm_s=self.vib_cfg.speed_coeff_mm_s,
            load_coeff_mm_s=self.vib_cfg.load_coeff_mm_s,
            one_x_boost_mm_s=mods.one_x_vib_boost_mm_s,
            hf_bearing_boost_mm_s=mods.hf_bearing_vib_boost_mm_s,
            torque_ripple_boost_mm_s=mods.torque_ripple_vib_boost_mm_s,
            broadband_boost_mm_s=mods.broadband_vib_boost_mm_s,
        )
        if speed_meas > 0.0:
            vib_meas = max(
                0.0,
                vib_comp.total_rms_mm_s
                + float(self._rng.normal(0.0, self.sim_cfg.vibration_noise_std_mm_s)),
            )
        else:
            vib_meas = 0.0

        alerts = self._evaluate_alerts(
            w_temp_meas, b_temp_meas, il_meas, unbalance_pct, vib_meas
        )
        ts = (self.base_timestamp + timedelta(seconds=self._sim_time_s)).isoformat()

        frame = TelemetryFrame(
            timestamp=ts,
            sim_time_s=round(self._sim_time_s, 4),
            sequence=self._sequence,
            source="simulated",
            motor_state=self._sm.state,
            active_fault=self._active_fault,
            fault_severity=self._fault_severity,
            tripped=self._tripped,
            load_setpoint_percent=round(self._load_setpoint_percent, 2),
            effective_load_percent=round(effective_load_pct_out, 2),
            frequency_hz=round(freq_hz, 3),
            sync_speed_rpm=round(ns, 3),
            speed_rpm=round(speed_meas, 3),
            slip=round(slip_val, 6),
            line_voltage_v=round(vl_meas, 3),
            line_current_a=round(il_meas, 4),
            phase_currents_a=PhaseCurrents(
                phase_a_a=round(raw_phases[0], 4),
                phase_b_a=round(raw_phases[1], 4),
                phase_c_a=round(raw_phases[2], 4),
            ),
            current_unbalance_percent=round(unbalance_pct, 3),
            power_factor=round(pf_eff, 4),
            efficiency=round(eff, 4),
            apparent_power_va=round(s_va, 2),
            active_power_w=round(p_in_w, 2),
            reactive_power_var=round(q_var, 2),
            mechanical_power_w=round(p_mech_w, 2),
            torque_nm=round(torque, 3),
            winding_temp_c=round(w_temp_meas, 3),
            bearing_temp_c=round(b_temp_meas, 3),
            ambient_temp_c=self.motor_cfg.ambient_temp_c,
            vibration_rms_mm_s=round(vib_meas, 4),
            vibration_bands_mm_s=VibrationBands(
                baseline_mm_s=round(vib_comp.baseline_mm_s, 4),
                one_x_mm_s=round(vib_comp.one_x_mm_s, 4),
                high_freq_bearing_mm_s=round(vib_comp.high_freq_bearing_mm_s, 4),
                torque_ripple_mm_s=round(vib_comp.torque_ripple_mm_s, 4),
                broadband_mm_s=round(vib_comp.broadband_mm_s, 4),
            ),
            alerts=alerts,
        )
        self._last_frame = frame
        return frame
