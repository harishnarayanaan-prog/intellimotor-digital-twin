import { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { AlertsAndDiagnosticsPanel } from './components/AlertsAndDiagnosticsPanel';
import { ControlPanel } from './components/ControlPanel';
import { FaultInjectorPanel } from './components/FaultInjectorPanel';
import { HeaderBar } from './components/HeaderBar';
import { TelemetryCards } from './components/TelemetryCards';
import { motorApi } from './hooks/useMotorApi';

const TelemetryCharts = lazy(() =>
  import('./components/TelemetryCharts').then((m) => ({
    default: m.TelemetryCharts,
  }))
);
import { useTelemetrySocket } from './hooks/useTelemetrySocket';
import type {
  DiagnosticsResponse,
  FaultInfo,
  FaultType,
  MlStatusResponse,
} from './types/telemetry';

export function App() {
  const {
    frame,
    history,
    connectionState,
    isStale,
    errorMessage,
    reconnectAttempt,
  } = useTelemetrySocket();

  const [faultsList, setFaultsList] = useState<FaultInfo[]>([]);
  const [diagnostics, setDiagnostics] = useState<DiagnosticsResponse | null>(
    null
  );
  const [mlStatus, setMlStatus] = useState<MlStatusResponse | null>(null);
  const [busy, setBusy] = useState<boolean>(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const refreshMetadata = useCallback(async () => {
    try {
      const [faultsRes, diagRes, mlRes] = await Promise.all([
        motorApi.getFaults(),
        motorApi.getDiagnostics(),
        motorApi.getMlStatus(),
      ]);
      setFaultsList(faultsRes.available_faults);
      setDiagnostics(diagRes);
      setMlStatus(mlRes);
    } catch {
      // Metadata polls quietly; WebSocket badge handles connectivity status
    }
  }, []);

  useEffect(() => {
    void refreshMetadata();
    const timer = setInterval(() => {
      void refreshMetadata();
    }, 2000);
    return () => clearInterval(timer);
  }, [refreshMetadata]);

  const runAction = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setActionError(null);
    try {
      await fn();
      await refreshMetadata();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Action failed');
    } finally {
      setBusy(false);
    }
  };

  const greyedOut =
    isStale ||
    connectionState === 'disconnected' ||
    connectionState === 'error';

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <HeaderBar
        motorState={frame?.motor_state ?? null}
        connectionState={connectionState}
        isStale={isStale}
        errorMessage={errorMessage}
        reconnectAttempt={reconnectAttempt}
        sequence={frame?.sequence ?? null}
      />

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        <TelemetryCards frame={frame} greyedOut={greyedOut} />

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <ControlPanel
            motorState={frame?.motor_state ?? null}
            currentLoadSetpoint={frame?.load_setpoint_percent ?? null}
            busy={busy}
            actionError={actionError}
            onStart={() => runAction(() => motorApi.startMotor())}
            onStop={() => runAction(() => motorApi.stopMotor())}
            onReset={() => runAction(() => motorApi.resetMotor())}
            onSetLoad={(load) => runAction(() => motorApi.setLoad(load))}
          />

          <FaultInjectorPanel
            activeFault={frame?.active_fault ?? null}
            activeSeverity={frame?.fault_severity ?? null}
            availableFaults={faultsList}
            busy={busy}
            onActivateFault={(ft: FaultType, sev: number) =>
              runAction(() => motorApi.activateFault(ft, sev))
            }
            onClearFault={() => runAction(() => motorApi.clearFault())}
          />
        </div>

        <Suspense
          fallback={
            <div
              data-testid="charts-loading"
              className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 text-xs text-slate-400"
            >
              Loading telemetry charts...
            </div>
          }
        >
          <TelemetryCharts history={history} greyedOut={greyedOut} />
        </Suspense>

        <AlertsAndDiagnosticsPanel
          alerts={frame?.alerts ?? []}
          diagnostics={diagnostics}
          mlStatus={mlStatus}
        />
      </main>
    </div>
  );
}

export default App;
