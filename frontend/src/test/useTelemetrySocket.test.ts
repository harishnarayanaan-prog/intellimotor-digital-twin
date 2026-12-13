import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useTelemetrySocket } from '../hooks/useTelemetrySocket';
import type { TelemetryFrame } from '../types/telemetry';

class MockWebSocket {
  static instances: MockWebSocket[] = [];
  static throwOnConstruct = false;

  url: string;
  onopen: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent<string>) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;
  closed = false;

  constructor(url: string) {
    if (MockWebSocket.throwOnConstruct) {
      throw new Error('Socket construction failed');
    }
    this.url = url;
    MockWebSocket.instances.push(this);
  }

  close() {
    this.closed = true;
  }

  emitOpen() {
    this.onopen?.(new Event('open'));
  }

  emitMessage(frame: TelemetryFrame) {
    this.onmessage?.(
      new MessageEvent<string>('message', { data: JSON.stringify(frame) })
    );
  }

  emitError() {
    this.onerror?.(new Event('error'));
  }

  emitClose() {
    this.onclose?.(new CloseEvent('close'));
  }
}

function makeFrame(seq: number): TelemetryFrame {
  return {
    timestamp: '2026-12-10T00:00:00Z',
    sim_time_s: seq * 0.1,
    sequence: seq,
    source: 'simulated',
    motor_state: 'RUNNING',
    active_fault: 'normal',
    fault_severity: 0,
    tripped: false,
    load_setpoint_percent: 50,
    effective_load_percent: 50,
    frequency_hz: 50,
    sync_speed_rpm: 1500,
    speed_rpm: 1460,
    slip: 0.026,
    line_voltage_v: 400,
    line_current_a: 10,
    phase_currents_a: { phase_a_a: 10, phase_b_a: 10, phase_c_a: 10 },
    current_unbalance_percent: 0,
    power_factor: 0.85,
    efficiency: 0.9,
    apparent_power_va: 6928,
    active_power_w: 5889,
    reactive_power_var: 3648,
    mechanical_power_w: 5300,
    torque_nm: 34.6,
    winding_temp_c: 55,
    bearing_temp_c: 45,
    ambient_temp_c: 25,
    vibration_rms_mm_s: 1.2,
    vibration_bands_mm_s: {
      baseline_mm_s: 0.8,
      one_x_mm_s: 0.2,
      high_freq_bearing_mm_s: 0.1,
      torque_ripple_mm_s: 0.05,
      broadband_mm_s: 0.05,
    },
    alerts: [],
  };
}

describe('useTelemetrySocket', () => {
  const originalWebSocket = globalThis.WebSocket;

  beforeEach(() => {
    MockWebSocket.instances = [];
    MockWebSocket.throwOnConstruct = false;
    vi.useFakeTimers();
    globalThis.WebSocket = MockWebSocket as unknown as typeof WebSocket;
  });

  afterEach(() => {
    globalThis.WebSocket = originalWebSocket;
    vi.useRealTimers();
  });

  it('grows backoff exponentially up to 15000ms cap and reconnects after close', () => {
    const { result } = renderHook(() => useTelemetrySocket('ws://127.0.0.1:8000/ws/telemetry'));
    expect(result.current.connectionState).toBe('connecting');
    expect(MockWebSocket.instances).toHaveLength(1);

    const expectedDelays = [1000, 2000, 4000, 8000, 15000, 15000];
    expectedDelays.forEach((delay, idx) => {
      act(() => {
        MockWebSocket.instances[idx].emitClose();
      });
      expect(result.current.connectionState).toBe('disconnected');
      expect(result.current.reconnectAttempt).toBe(idx + 1);

      act(() => {
        vi.advanceTimersByTime(delay - 1);
      });
      expect(MockWebSocket.instances).toHaveLength(idx + 1);

      act(() => {
        vi.advanceTimersByTime(1);
      });
      expect(MockWebSocket.instances).toHaveLength(idx + 2);
    });

    // Successful open resets reconnectAttempt to 0
    act(() => {
      MockWebSocket.instances[MockWebSocket.instances.length - 1].emitOpen();
    });
    expect(result.current.connectionState).toBe('connected');
    expect(result.current.reconnectAttempt).toBe(0);
  });

  it('cleans up reconnect timer and socket on unmount', () => {
    const { unmount } = renderHook(() => useTelemetrySocket('ws://127.0.0.1:8000/ws/telemetry'));
    const firstSocket = MockWebSocket.instances[0];

    act(() => {
      firstSocket.emitClose();
    });

    unmount();
    expect(firstSocket.closed).toBe(true);

    act(() => {
      vi.advanceTimersByTime(30000);
    });
    expect(MockWebSocket.instances).toHaveLength(1);
  });

  it('resets stale timer when a new telemetry message arrives and caps history at 120', () => {
    const { result } = renderHook(() => useTelemetrySocket('ws://127.0.0.1:8000/ws/telemetry'));
    const ws = MockWebSocket.instances[0];

    act(() => {
      ws.emitOpen();
      ws.emitMessage(makeFrame(1));
    });
    expect(result.current.isStale).toBe(false);

    // Advance past 2000ms stale threshold (checked every 250ms)
    act(() => {
      vi.advanceTimersByTime(2250);
    });
    expect(result.current.isStale).toBe(true);

    // New message resets isStale immediately
    act(() => {
      ws.emitMessage(makeFrame(2));
    });
    expect(result.current.isStale).toBe(false);

    // Send 125 more frames to verify MAX_HISTORY=120 cap
    act(() => {
      for (let i = 3; i <= 125; i++) {
        ws.emitMessage(makeFrame(i));
      }
    });
    expect(result.current.history).toHaveLength(120);
    expect(result.current.history[0].sequence).toBe(6);
    expect(result.current.history[119].sequence).toBe(125);
  });

  it('handles constructor throw and transport error events', () => {
    MockWebSocket.throwOnConstruct = true;
    const { result } = renderHook(() => useTelemetrySocket('ws://127.0.0.1:8000/ws/telemetry'));

    expect(result.current.connectionState).toBe('error');
    expect(result.current.errorMessage).toBe('Socket construction failed');

    MockWebSocket.throwOnConstruct = false;
    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(MockWebSocket.instances).toHaveLength(1);

    act(() => {
      MockWebSocket.instances[0].emitError();
    });
    expect(result.current.connectionState).toBe('error');
    expect(result.current.errorMessage).toBe('WebSocket transport error.');
  });

  it('sets error state on malformed JSON frame and ignores events after unmount', () => {
    const { result, unmount } = renderHook(() =>
      useTelemetrySocket('ws://127.0.0.1:8000/ws/telemetry')
    );
    const ws = MockWebSocket.instances[0];

    act(() => {
      ws.emitOpen();
      ws.onmessage?.(new MessageEvent<string>('message', { data: '{not-valid-json' }));
    });
    expect(result.current.connectionState).toBe('error');
    expect(result.current.errorMessage).toBe('Received malformed telemetry JSON frame.');

    unmount();
    expect(ws.closed).toBe(true);

    // Triggering handlers after unmount should hit disposed guards cleanly
    act(() => {
      ws.emitOpen();
      ws.emitMessage(makeFrame(99));
      ws.emitError();
      ws.emitClose();
    });
    expect(MockWebSocket.instances).toHaveLength(1);
  });
});
