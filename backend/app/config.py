"""Illustrative configuration defaults for the 3-phase induction motor digital twin.

NOTE: Every parameter below is an illustrative default for simulation only,
NOT a real motor nameplate or hardware calibration value.
"""

from pydantic import BaseModel, Field


class MotorConfig(BaseModel):
    """Rated parameters and safety limits for the simulated 3-phase induction motor.

    All values are illustrative engineering defaults, not a real nameplate.
    """

    rated_output_power_w: float = Field(
        default=4000.0,
        description="Illustrative rated mechanical output power in Watts (4.0 kW), not a real nameplate.",
    )
    rated_line_voltage_v: float = Field(
        default=400.0,
        description="Illustrative rated RMS line-to-line voltage in Volts (V), not a real nameplate.",
    )
    rated_frequency_hz: float = Field(
        default=50.0,
        description="Illustrative rated electrical supply frequency in Hertz (Hz), not a real nameplate.",
    )
    poles: int = Field(
        default=4,
        description="Illustrative number of magnetic stator poles (dimensionless), not a real nameplate.",
    )
    rated_speed_rpm: float = Field(
        default=1440.0,
        description="Illustrative rated rotor shaft speed in revolutions per minute (rpm), not a real nameplate.",
    )
    rated_current_a: float = Field(
        default=8.5,
        description="Illustrative rated RMS line current in Amperes (A), not a real nameplate.",
    )
    rated_power_factor: float = Field(
        default=0.82,
        description="Illustrative rated power factor (dimensionless, 0-1), not a real nameplate.",
    )
    rated_efficiency: float = Field(
        default=0.83,
        description="Illustrative rated electromechanical efficiency (dimensionless, 0-1), not a real nameplate.",
    )
    ambient_temp_c: float = Field(
        default=30.0,
        description="Illustrative ambient air temperature in degrees Celsius (°C), not a site measurement.",
    )
    winding_alarm_temp_c: float = Field(
        default=120.0,
        description="Illustrative stator winding high-temperature alarm threshold in degrees Celsius (°C).",
    )
    bearing_alarm_temp_c: float = Field(
        default=90.0,
        description="Illustrative bearing high-temperature alarm threshold in degrees Celsius (°C).",
    )
    no_load_current_a: float = Field(
        default=3.1,
        description="Illustrative magnetizing / no-load line current in Amperes (A), not a real nameplate.",
    )
    overload_trip_ratio: float = Field(
        default=1.25,
        description="Illustrative overload trip current threshold ratio relative to rated current (125%).",
    )
    overload_trip_duration_s: float = Field(
        default=10.0,
        description="Illustrative continuous overcurrent duration in seconds (s) before protective trip.",
    )


class ThermalConfig(BaseModel):
    """Illustrative first-order lumped thermal parameters (not real hardware measurements).

    Note: Thermal capacitances (C_th) are illustrative and scaled for interactive
    digital-twin observability over seconds/minutes rather than multi-hour thermal soaking.
    """

    winding_r_th_c_per_w: float = Field(
        default=0.075,
        description="Illustrative winding thermal resistance in °C/W.",
    )
    winding_c_th_j_per_c: float = Field(
        default=130.0,
        description="Illustrative winding thermal capacitance in J/°C (scaled for interactive simulation).",
    )
    winding_r_eq_ohm: float = Field(
        default=6.2,
        description="Illustrative effective lumped stator copper loss resistance in Ohms (Ω) for I²R heat.",
    )
    winding_core_loss_w: float = Field(
        default=150.0,
        description="Illustrative core/iron loss heat input in Watts (W) when stator is energized.",
    )
    bearing_r_th_c_per_w: float = Field(
        default=0.32,
        description="Illustrative bearing thermal resistance in °C/W.",
    )
    bearing_c_th_j_per_c: float = Field(
        default=80.0,
        description="Illustrative bearing thermal capacitance in J/°C (scaled for interactive simulation).",
    )


class VibrationConfig(BaseModel):
    """Illustrative vibration RMS baseline and alarm parameters (mm/s, simulated only)."""

    base_rms_mm_s: float = Field(
        default=0.65,
        description="Illustrative baseline shaft/housing vibration RMS in mm/s at idle running speed.",
    )
    speed_coeff_mm_s: float = Field(
        default=0.55,
        description="Illustrative vibration RMS contribution scaling with normalized speed (mm/s).",
    )
    load_coeff_mm_s: float = Field(
        default=0.45,
        description="Illustrative vibration RMS contribution scaling with normalized load (mm/s).",
    )
    vibration_alarm_mm_s: float = Field(
        default=4.5,
        description="Illustrative ISO-style vibration RMS alarm threshold in mm/s.",
    )


class SimulationConfig(BaseModel):
    """Illustrative simulator timing and controlled Gaussian noise parameters."""

    sample_rate_hz: float = Field(
        default=10.0,
        description="Default simulation telemetry sampling rate in Hertz (Hz).",
    )
    default_seed: int = Field(
        default=42,
        description="Default deterministic NumPy RNG seed.",
    )
    startup_duration_s: float = Field(
        default=3.0,
        description="Illustrative direct-on-line startup ramp duration in seconds (s).",
    )
    stop_duration_s: float = Field(
        default=2.5,
        description="Illustrative coast-down stopping duration in seconds (s).",
    )
    inrush_multiplier: float = Field(
        default=4.5,
        description="Illustrative peak startup inrush current multiplier relative to rated current.",
    )
    voltage_noise_std_v: float = Field(
        default=1.2,
        description="Illustrative Gaussian measurement noise std dev for line voltage in Volts (V).",
    )
    current_noise_std_a: float = Field(
        default=0.06,
        description="Illustrative Gaussian measurement noise std dev for line current in Amperes (A).",
    )
    speed_noise_std_rpm: float = Field(
        default=1.5,
        description="Illustrative Gaussian measurement noise std dev for rotor speed in rpm.",
    )
    temp_noise_std_c: float = Field(
        default=0.05,
        description="Illustrative Gaussian measurement noise std dev for temperature sensors in °C.",
    )
    vibration_noise_std_mm_s: float = Field(
        default=0.04,
        description="Illustrative Gaussian measurement noise std dev for vibration RMS in mm/s.",
    )
    phase_unbalance_alarm_pct: float = Field(
        default=5.0,
        description="Illustrative phase current unbalance alarm threshold in percent (%).",
    )


DEFAULT_MOTOR_CONFIG = MotorConfig()
DEFAULT_THERMAL_CONFIG = ThermalConfig()
DEFAULT_VIBRATION_CONFIG = VibrationConfig()
DEFAULT_SIMULATION_CONFIG = SimulationConfig()
