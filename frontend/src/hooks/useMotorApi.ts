import type {
  DiagnosticsResponse,
  FaultsResponse,
  FaultType,
  MlStatusResponse,
  MotorStatusResponse,
  TelemetryFrame,
} from '../types/telemetry';

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000';

async function requestJson<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options?.headers ?? {}),
    },
    ...options,
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload.detail) {
        detail = payload.detail;
      }
    } catch {
      // Ignore JSON parse errors on non-JSON error responses
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export const motorApi = {
  getTelemetry: () => requestJson<TelemetryFrame>('/api/motor/telemetry'),
  startMotor: () =>
    requestJson<MotorStatusResponse>('/api/motor/start', { method: 'POST' }),
  stopMotor: () =>
    requestJson<MotorStatusResponse>('/api/motor/stop', { method: 'POST' }),
  resetMotor: () =>
    requestJson<MotorStatusResponse>('/api/motor/reset', { method: 'POST' }),
  setLoad: (loadPercent: number) =>
    requestJson<MotorStatusResponse>('/api/motor/load', {
      method: 'POST',
      body: JSON.stringify({ load_percent: loadPercent }),
    }),
  getFaults: () => requestJson<FaultsResponse>('/api/faults'),
  activateFault: (faultType: FaultType, severity: number) =>
    requestJson<FaultsResponse>('/api/faults/activate', {
      method: 'POST',
      body: JSON.stringify({ fault_type: faultType, severity }),
    }),
  clearFault: () =>
    requestJson<FaultsResponse>('/api/faults/clear', { method: 'POST' }),
  getDiagnostics: () => requestJson<DiagnosticsResponse>('/api/diagnostics'),
  getMlStatus: () => requestJson<MlStatusResponse>('/api/ml/status'),
};
