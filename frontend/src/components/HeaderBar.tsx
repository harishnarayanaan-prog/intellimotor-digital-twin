import { Activity, AlertTriangle, Wifi, WifiOff } from 'lucide-react';
import type { ConnectionState, MotorState } from '../types/telemetry';
import { SimulatedBadge } from './SimulatedBadge';

interface HeaderBarProps {
  motorState: MotorState | null;
  connectionState: ConnectionState;
  isStale: boolean;
  errorMessage: string | null;
  reconnectAttempt: number;
  sequence: number | null;
}

const MOTOR_STATE_STYLES: Record<MotorState, string> = {
  STOPPED: 'border-slate-600 bg-slate-800 text-slate-200',
  STARTING: 'border-sky-500/60 bg-sky-500/20 text-sky-200',
  RUNNING: 'border-emerald-500/60 bg-emerald-500/20 text-emerald-200',
  STOPPING: 'border-amber-500/60 bg-amber-500/20 text-amber-200',
};

export function HeaderBar({
  motorState,
  connectionState,
  isStale,
  errorMessage,
  reconnectAttempt,
  sequence,
}: HeaderBarProps) {
  const connLabel = (() => {
    switch (connectionState) {
      case 'loading':
        return 'Loading stream...';
      case 'connecting':
        return reconnectAttempt > 0
          ? `Reconnecting (attempt ${reconnectAttempt})...`
          : 'Connecting to WebSocket...';
      case 'connected':
        return isStale ? 'Connected (Stale > 2s)' : 'Connected (Live 10 Hz)';
      case 'disconnected':
        return `Disconnected — retrying (#${reconnectAttempt})`;
      case 'error':
        return errorMessage ? `Connection Error: ${errorMessage}` : 'Connection Error';
    }
  })();

  const connBadgeClass =
    connectionState === 'connected' && !isStale
      ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
      : connectionState === 'connected' && isStale
        ? 'border-amber-500/50 bg-amber-500/20 text-amber-200'
        : 'border-rose-500/50 bg-rose-500/15 text-rose-200';

  return (
    <header className="border-b border-slate-800 bg-slate-900/90 px-4 py-4 sm:px-6">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-sky-500/40 bg-sky-500/15 text-sky-300">
            <Activity className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight text-white sm:text-xl">
              IntelliMotor Digital Twin
            </h1>
            <p className="text-xs text-slate-400">
              Software-Only 3-Phase Induction Motor Simulator (4.0 kW / 400 V / 50 Hz Illustrative)
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <SimulatedBadge />

          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${
              motorState ? MOTOR_STATE_STYLES[motorState] : 'border-slate-700 bg-slate-800 text-slate-400'
            }`}
            data-testid="motor-state-badge"
          >
            <span>State: {motorState ?? '--'}</span>
          </span>

          <span
            role="status"
            aria-live="polite"
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${connBadgeClass}`}
            data-testid="connection-badge"
          >
            {connectionState === 'connected' && !isStale ? (
              <Wifi className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>{connLabel}</span>
            {sequence !== null && (
              <span className="ml-1 text-slate-400">#{sequence}</span>
            )}
          </span>
        </div>
      </div>

      {isStale && (
        <div
          role="alert"
          className="mx-auto mt-3 flex max-w-7xl items-center gap-2 rounded-lg border border-amber-500/50 bg-amber-500/15 px-3 py-2 text-xs font-medium text-amber-200"
          data-testid="stale-warning"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            Stale telemetry warning: no WebSocket frame received for more than 2 seconds. Displayed values are greyed out until live data resumes.
          </span>
        </div>
      )}
    </header>
  );
}
