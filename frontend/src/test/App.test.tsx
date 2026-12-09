import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import type { TelemetryFrame } from '../types/telemetry';

class MockWebSocket {
  static instances: MockWebSocket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: MessageEvent<string>) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: (() => void) | null = null;
  url: string;

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
  }

  close() {}

  emitOpen() {
    this.onopen?.();
  }

  emitMessage(data: TelemetryFrame) {
    this.onmessage?.({ data: JSON.stringify(data) } as MessageEvent<string>);
  }

  emitRawMessage(raw: string) {
    this.onmessage?.({ data: raw } as MessageEvent<string>);
  }

  emitError() {
    this.onerror?.();
  }

  emitClose() {
    this.onclose?.();
  }
}

function makeSampleFrame(overrides: Partial<TelemetryFrame> = {}): TelemetryFrame {
  return {
    timestamp: '2026-01-01T00:00:05+00:00',
    sim_time_s: 5.0,
    sequence: 50,
    source: 'simulated',
    motor_state: 'RUNNING',
    active_fault: 'normal',
    fault_severity: 0,
    tripped: false,
    load_setpoint_percent: 75,
    effective_load_percent: 75,
    frequency_hz: 50,
    sync_speed_rpm: 1500,
    speed_rpm: 1455.2,
    slip: 0.0299,
    line_voltage_v: 400.1,
    line_current_a: 6.95,
    phase_currents_a: { phase_a_a: 6.94, phase_b_a: 6.96, phase_c_a: 6.95 },
    current_unbalance_percent: 0.15,
    power_factor: 0.79,
    efficiency: 0.81,
    apparent_power_va: 4815,
    active_power_w: 3804,
    reactive_power_var: 2952,
    mechanical_power_w: 3081,
    torque_nm: 20.2,
    winding_temp_c: 64.2,
    bearing_temp_c: 52.1,
    ambient_temp_c: 30.0,
    vibration_rms_mm_s: 1.32,
    vibration_bands_mm_s: {
      baseline_mm_s: 1.3,
      one_x_mm_s: 0.15,
      high_freq_bearing_mm_s: 0.1,
      torque_ripple_mm_s: 0.0,
      broadband_mm_s: 0.0,
    },
    alerts: [],
    ...overrides,
  };
}

describe('IntelliMotor Dashboard App', () => {
  beforeEach(() => {
    MockWebSocket.instances = [];
    vi.stubGlobal('WebSocket', MockWebSocket);
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/faults')) {
          return new Response(
            JSON.stringify({
              source: 'simulated',
              active_fault: 'normal',
              fault_severity: 0,
              available_faults: [
                {
                  fault_type: 'overload',
                  description: 'Overload up to 140%',
                  severity_range: [0, 1],
                },
                {
                  fault_type: 'bearing_degradation',
                  description: 'High-frequency bearing vibration',
                  severity_range: [0, 1],
                },
              ],
            }),
            { status: 200 }
          );
        }
        if (url.endsWith('/api/diagnostics')) {
          return new Response(
            JSON.stringify({
              source: 'simulated',
              motor_state: 'RUNNING',
              health_status: 'healthy',
              active_fault: 'normal',
              fault_severity: 0,
              tripped: false,
              alerts: [],
              ml_anomaly_score: -0.08,
              ml_is_anomaly: false,
              ml_status: 'active',
              recommendations: ['Operating within simulated nominal envelopes.'],
            }),
            { status: 200 }
          );
        }
        if (url.endsWith('/api/ml/status')) {
          return new Response(
            JSON.stringify({
              source: 'simulated',
              model_loaded: true,
              trained: true,
              algorithm: 'IsolationForest',
              dataset_synthetic: true,
              split_summary: {
                train_runs: 20,
                train_windows: 100,
                val_runs: 26,
                val_windows: 130,
                test_runs: 34,
                test_windows: 170,
                split_method: 'disjoint_simulation_seeds',
              },
              metrics: {
                confusion_matrix: { tn: 36, fp: 14, fn: 4, tp: 116 },
                precision: 0.8923,
                recall: 0.9667,
                f1: 0.928,
                per_fault_recall: { overload: 1.0 },
              },
            }),
            { status: 200 }
          );
        }
        return new Response(JSON.stringify({ source: 'simulated', motor_state: 'STOPPED' }), {
          status: 200,
        });
      })
    );
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('renders simulated badge and awaits real stream without fake placeholder numbers', () => {
    render(<App />);
    expect(screen.getByTestId('simulated-badge')).toHaveTextContent('SIMULATED DATA');
    expect(screen.getByTestId('awaiting-telemetry')).toBeInTheDocument();
    expect(screen.getByTestId('rpm-value')).toHaveTextContent('--');
    expect(screen.getByTestId('connection-badge')).toHaveTextContent('Connecting');
  });

  it('updates telemetry cards, alerts, and handles stale data (>2s) and disconnect', async () => {
    vi.useFakeTimers();
    render(<App />);
    const ws = MockWebSocket.instances[0];
    expect(ws).toBeDefined();

    act(() => {
      ws.emitOpen();
      ws.emitMessage(
        makeSampleFrame({
          alerts: [
            {
              code: 'OVERLOAD_CURRENT',
              severity: 'warning',
              message: 'Line current exceeds 125% rated threshold.',
              metric: 'line_current_a',
              value: 11.2,
              threshold: 10.625,
            },
          ],
        })
      );
    });

    expect(screen.getByTestId('connection-badge')).toHaveTextContent('Connected (Live 10 Hz)');
    expect(screen.getByTestId('rpm-value')).toHaveTextContent('1455.2 rpm');
    expect(screen.getByTestId('current-value')).toHaveTextContent('6.95 A');
    expect(screen.getByTestId('alerts-list')).toHaveTextContent('OVERLOAD_CURRENT');

    // Advance clock > 2 seconds without receiving another frame -> stale warning + greyed out
    act(() => {
      vi.advanceTimersByTime(2300);
    });
    expect(screen.getByTestId('stale-warning')).toBeInTheDocument();
    expect(screen.getByTestId('connection-badge')).toHaveTextContent('Stale > 2s');
    const telemetrySection = screen.getByLabelText('Live Simulated Telemetry Readings');
    expect(telemetrySection.className).toContain('opacity-50');
    expect(telemetrySection.className).toContain('grayscale');
    expect(screen.getByTestId('simulated-badge')).toHaveTextContent('SIMULATED DATA');

    // Simulate disconnect
    act(() => {
      ws.emitClose();
    });
    expect(screen.getByTestId('connection-badge')).toHaveTextContent('Disconnected');
    expect(screen.getByTestId('simulated-badge')).toHaveTextContent('SIMULATED DATA');
  });

  it('handles auto-reconnect with exponential backoff and keeps SIMULATED DATA badge visible', () => {
    vi.useFakeTimers();
    render(<App />);
    expect(screen.getByTestId('simulated-badge')).toHaveTextContent('SIMULATED DATA');
    expect(MockWebSocket.instances).toHaveLength(1);

    act(() => {
      MockWebSocket.instances[0].emitClose();
    });
    expect(screen.getByTestId('connection-badge')).toHaveTextContent('Disconnected — retrying (#1)');
    expect(screen.getByTestId('simulated-badge')).toHaveTextContent('SIMULATED DATA');

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(MockWebSocket.instances).toHaveLength(2);
    expect(screen.getByTestId('connection-badge')).toHaveTextContent('Reconnecting (attempt 1)...');

    act(() => {
      MockWebSocket.instances[1].emitClose();
    });
    expect(screen.getByTestId('connection-badge')).toHaveTextContent('Disconnected — retrying (#2)');
    act(() => {
      vi.advanceTimersByTime(1900);
    });
    expect(MockWebSocket.instances).toHaveLength(2);
    act(() => {
      vi.advanceTimersByTime(100);
    });
    expect(MockWebSocket.instances).toHaveLength(3);
  });

  it('triggers motor start, stop, reset, load, and fault injection API requests', async () => {
    render(<App />);
    const ws = MockWebSocket.instances[0];

    act(() => {
      ws.emitOpen();
      ws.emitMessage(makeSampleFrame({ motor_state: 'STOPPED', active_fault: 'normal' }));
    });

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /start/i })).toBeEnabled();
    });

    expect(screen.getByRole('button', { name: /clear fault/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /stop/i })).toBeDisabled();

    fireEvent.click(screen.getByRole('button', { name: /start/i }));
    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/motor/start'),
        expect.objectContaining({ method: 'POST' })
      );
    });

    fireEvent.click(screen.getByRole('button', { name: /reset/i }));
    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/motor/reset'),
        expect.objectContaining({ method: 'POST' })
      );
    });

    fireEvent.change(screen.getByLabelText(/simulated fault mode/i), {
      target: { value: 'bearing_degradation' },
    });
    fireEvent.change(screen.getByLabelText(/fault severity/i), {
      target: { value: '0.6' },
    });
    fireEvent.click(screen.getByRole('button', { name: /inject fault/i }));
    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/faults/activate'),
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({ fault_type: 'bearing_degradation', severity: 0.6 }),
        })
      );
    });

    fireEvent.change(screen.getByLabelText(/shaft load setpoint/i), {
      target: { value: '90' },
    });
    fireEvent.click(screen.getByRole('button', { name: /apply load setpoint/i }));
    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/motor/load'),
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({ load_percent: 90 }),
        })
      );
    });
  });

  it('enables Clear Fault when fault is active and calls clear endpoint', async () => {
    render(<App />);
    const ws = MockWebSocket.instances[0];
    act(() => {
      ws.emitOpen();
      ws.emitMessage(
        makeSampleFrame({
          motor_state: 'RUNNING',
          active_fault: 'overload',
          fault_severity: 0.8,
        })
      );
    });

    const clearBtn = screen.getByRole('button', { name: /clear fault/i });
    expect(clearBtn).toBeEnabled();
    expect(screen.getByTestId('active-fault-badge')).toHaveTextContent('overload (s=0.80)');

    fireEvent.click(clearBtn);
    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/faults/clear'),
        expect.objectContaining({ method: 'POST' })
      );
    });
  });

  it('renders empty alerts state and critical alerts list', async () => {
    render(<App />);
    const ws = MockWebSocket.instances[0];
    act(() => {
      ws.emitOpen();
      ws.emitMessage(makeSampleFrame({ alerts: [] }));
    });
    expect(
      screen.getByText(/no active threshold alerts in current simulated frame/i)
    ).toBeInTheDocument();

    act(() => {
      ws.emitMessage(
        makeSampleFrame({
          alerts: [
            {
              code: 'THERMAL_TRIP',
              severity: 'critical',
              message: 'Winding temperature exceeded trip threshold.',
              metric: 'winding_temp_c',
              value: 132.5,
              threshold: 120.0,
            },
          ],
        })
      );
    });
    expect(screen.getByTestId('alerts-list')).toHaveTextContent('THERMAL_TRIP');
  });

  it('renders TelemetryCharts lazily with Suspense fallback then chart headings', async () => {
    render(<App />);
    expect(screen.getByTestId('charts-loading')).toBeInTheDocument();
    expect(
      await screen.findByText(
        /Rolling History: Current \(A\) & Temperatures/i,
        {},
        { timeout: 25000 }
      )
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Vibration RMS Trend & Components \(mm\/s\)/i)
    ).toBeInTheDocument();
  }, 30000);

  it('displays error connection state on malformed JSON, error event, and backend HTTP errors', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/motor/stop')) {
          return new Response(
            JSON.stringify({ detail: 'Cannot stop motor while state is STOPPED' }),
            { status: 409 }
          );
        }
        if (url.endsWith('/api/diagnostics')) {
          return new Response(
            JSON.stringify({
              source: 'simulated',
              motor_state: 'RUNNING',
              health_status: 'critical',
              active_fault: 'overheating',
              fault_severity: 0.9,
              tripped: true,
              alerts: [],
              ml_anomaly_score: null,
              ml_is_anomaly: null,
              ml_status: 'not_trained',
              recommendations: ['Inspect cooling'],
            }),
            { status: 200 }
          );
        }
        if (url.endsWith('/api/ml/status')) {
          return new Response(
            JSON.stringify({
              source: 'simulated',
              model_loaded: false,
              trained: false,
              algorithm: 'IsolationForest',
            }),
            { status: 200 }
          );
        }
        return new Response(
          JSON.stringify({ source: 'simulated', available_faults: [] }),
          { status: 200 }
        );
      })
    );

    render(<App />);
    const ws = MockWebSocket.instances[0];

    act(() => {
      ws.emitOpen();
      ws.emitMessage(makeSampleFrame({ motor_state: 'RUNNING' }));
    });

    fireEvent.click(screen.getByRole('button', { name: /stop/i }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        'Cannot stop motor while state is STOPPED'
      );
    });

    act(() => {
      ws.emitRawMessage('{bad-json');
    });
    expect(screen.getByTestId('connection-badge')).toHaveTextContent(
      'Received malformed telemetry JSON frame.'
    );
    expect(screen.getByTestId('simulated-badge')).toHaveTextContent('SIMULATED DATA');

    act(() => {
      ws.emitError();
    });
    expect(screen.getByTestId('connection-badge')).toHaveTextContent('Connection Error');
  });

  it('handles WebSocket constructor throwing an error', () => {
    vi.stubGlobal(
      'WebSocket',
      class ThrowingWebSocket {
        constructor() {
          throw new Error('WS blocked');
        }
      }
    );
    render(<App />);
    expect(screen.getByTestId('connection-badge')).toHaveTextContent('WS blocked');
    expect(screen.getByTestId('simulated-badge')).toHaveTextContent('SIMULATED DATA');
  });
});
