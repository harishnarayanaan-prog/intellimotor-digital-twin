export type MotorState = 'STOPPED' | 'STARTING' | 'RUNNING' | 'STOPPING';

export type FaultType =
  | 'normal'
  | 'overload'
  | 'bearing_degradation'
  | 'rotor_imbalance'
  | 'phase_imbalance'
  | 'overheating'
  | 'abnormal_vibration';

export type ConnectionState =
  | 'loading'
  | 'connecting'
  | 'connected'
  | 'disconnected'
  | 'error';

export interface PhaseCurrents {
  phase_a_a: number;
  phase_b_a: number;
  phase_c_a: number;
}

export interface VibrationBands {
  baseline_mm_s: number;
  one_x_mm_s: number;
  high_freq_bearing_mm_s: number;
  torque_ripple_mm_s: number;
  broadband_mm_s: number;
}

export interface AlertItem {
  code: string;
  severity: 'warning' | 'critical';
  message: string;
  metric: string;
  value: number;
  threshold: number;
}

export interface TelemetryFrame {
  timestamp: string;
  sim_time_s: number;
  sequence: number;
  source: 'simulated';
  motor_state: MotorState;
  active_fault: FaultType;
  fault_severity: number;
  tripped: boolean;
  load_setpoint_percent: number;
  effective_load_percent: number;
  frequency_hz: number;
  sync_speed_rpm: number;
  speed_rpm: number;
  slip: number;
  line_voltage_v: number;
  line_current_a: number;
  phase_currents_a: PhaseCurrents;
  current_unbalance_percent: number;
  power_factor: number;
  efficiency: number;
  apparent_power_va: number;
  active_power_w: number;
  reactive_power_var: number;
  mechanical_power_w: number;
  torque_nm: number;
  winding_temp_c: number;
  bearing_temp_c: number;
  ambient_temp_c: number;
  vibration_rms_mm_s: number;
  vibration_bands_mm_s: VibrationBands;
  alerts: AlertItem[];
}

export interface MotorStatusResponse {
  source: 'simulated';
  motor_state: MotorState;
  active_fault: FaultType;
  fault_severity: number;
  load_setpoint_percent: number;
  tripped: boolean;
  sequence: number;
  sim_time_s: number;
  sample_rate_hz: number;
  seed: number;
  alerts: AlertItem[];
}

export interface FaultInfo {
  fault_type: FaultType;
  description: string;
  severity_range: [number, number];
}

export interface FaultsResponse {
  source: 'simulated';
  active_fault: FaultType;
  fault_severity: number;
  available_faults: FaultInfo[];
}

export interface DiagnosticsResponse {
  source: 'simulated';
  motor_state: MotorState;
  health_status: 'healthy' | 'warning' | 'critical';
  active_fault: FaultType;
  fault_severity: number;
  tripped: boolean;
  alerts: AlertItem[];
  ml_anomaly_score: number | null;
  ml_is_anomaly: boolean | null;
  ml_status: string;
  recommendations: string[];
}

export interface MlStatusResponse {
  source: 'simulated';
  model_loaded: boolean;
  trained: boolean;
  algorithm: string;
  dataset_synthetic?: boolean;
  window_size?: number;
  threshold?: number;
  message?: string;
  split_summary?: {
    train_runs: number;
    train_windows: number;
    val_runs: number;
    val_windows: number;
    test_runs: number;
    test_windows: number;
    split_method: string;
  };
  metrics?: {
    confusion_matrix: { tn: number; fp: number; fn: number; tp: number };
    precision: number;
    recall: number;
    f1: number;
    per_fault_recall: Record<string, number>;
  } | null;
}
