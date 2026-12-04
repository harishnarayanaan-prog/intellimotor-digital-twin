import { AlertCircle, BrainCircuit, CheckCircle2 } from 'lucide-react';
import type {
  AlertItem,
  DiagnosticsResponse,
  MlStatusResponse,
} from '../types/telemetry';

interface AlertsAndDiagnosticsPanelProps {
  alerts: AlertItem[];
  diagnostics: DiagnosticsResponse | null;
  mlStatus: MlStatusResponse | null;
}

export function AlertsAndDiagnosticsPanel({
  alerts,
  diagnostics,
  mlStatus,
}: AlertsAndDiagnosticsPanelProps) {
  return (
    <section
      aria-labelledby="diagnostics-ml-heading"
      className="grid grid-cols-1 gap-4 lg:grid-cols-2"
    >
      <h2 id="diagnostics-ml-heading" className="sr-only">
        Active Alerts, Diagnostics, and ML Status
      </h2>

      {/* Active Alerts & Diagnostics */}
      <article className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
            Active Alerts & Diagnostics
          </h3>
          {diagnostics && (
            <span
              className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold uppercase ${
                diagnostics.health_status === 'critical'
                  ? 'border-rose-500/50 bg-rose-500/15 text-rose-200'
                  : diagnostics.health_status === 'warning'
                    ? 'border-amber-500/50 bg-amber-500/15 text-amber-200'
                    : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
              }`}
            >
              {diagnostics.health_status}
            </span>
          )}
        </div>

        {alerts.length === 0 ? (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-500/20 bg-emerald-500/10 px-3 py-2.5 text-xs text-emerald-200">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>No active threshold alerts in current simulated frame.</span>
          </div>
        ) : (
          <ul className="space-y-2" data-testid="alerts-list">
            {alerts.map((alert) => (
              <li
                key={alert.code}
                className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-xs ${
                  alert.severity === 'critical'
                    ? 'border-rose-500/50 bg-rose-500/15 text-rose-100'
                    : 'border-amber-500/50 bg-amber-500/15 text-amber-100'
                }`}
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <div>
                  <p className="font-semibold">
                    {alert.code} ({alert.value} vs threshold {alert.threshold})
                  </p>
                  <p className="text-slate-200/90">{alert.message}</p>
                </div>
              </li>
            ))}
          </ul>
        )}

        {diagnostics &&
          Array.isArray(diagnostics.recommendations) &&
          diagnostics.recommendations.length > 0 && (
          <div className="mt-3 border-t border-slate-800 pt-3">
            <h4 className="mb-1 text-xs font-semibold text-slate-400">
              Diagnostic Notes
            </h4>
            <ul className="list-inside list-disc space-y-1 text-xs text-slate-300">
              {diagnostics.recommendations.map((rec, i) => (
                <li key={i}>{rec}</li>
              ))}
            </ul>
          </div>
        )}
      </article>

      {/* ML Anomaly Detection Status */}
      <article className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold uppercase tracking-wider text-slate-300">
            <BrainCircuit className="h-4 w-4 text-sky-400" aria-hidden="true" />
            <span>ML Anomaly Baseline (Synthetic)</span>
          </h3>
          <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-xs text-slate-300">
            {mlStatus?.trained ? 'Model Loaded' : 'Not Trained'}
          </span>
        </div>

        {!mlStatus ? (
          <p className="text-xs text-slate-400">Loading ML status...</p>
        ) : !mlStatus.trained || !mlStatus.metrics ? (
          <p className="text-xs text-slate-400">
            {mlStatus.message ?? 'Isolation Forest baseline not yet trained.'}
          </p>
        ) : (
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-3 gap-2">
              <div className="rounded-lg bg-slate-950/70 p-2.5">
                <span className="text-slate-400">Test Precision</span>
                <p className="font-mono text-base font-bold text-white">
                  {(mlStatus.metrics.precision * 100).toFixed(1)}%
                </p>
              </div>
              <div className="rounded-lg bg-slate-950/70 p-2.5">
                <span className="text-slate-400">Test Recall</span>
                <p className="font-mono text-base font-bold text-white">
                  {(mlStatus.metrics.recall * 100).toFixed(1)}%
                </p>
              </div>
              <div className="rounded-lg bg-slate-950/70 p-2.5">
                <span className="text-slate-400">Test F1</span>
                <p className="font-mono text-base font-bold text-sky-300">
                  {(mlStatus.metrics.f1 * 100).toFixed(1)}%
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-slate-300">
              <span>
                Live Inference:{' '}
                <strong className="text-white">
                  {diagnostics?.ml_status ?? 'pending'}
                </strong>
                {diagnostics?.ml_anomaly_score !== null &&
                  diagnostics?.ml_anomaly_score !== undefined &&
                  ` (score ${diagnostics.ml_anomaly_score.toFixed(3)}, ${
                    diagnostics.ml_is_anomaly ? 'ANOMALY' : 'normal'
                  })`}
              </span>
              <span className="text-slate-400">
                Split: {mlStatus.split_summary?.split_method}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-1.5 border-t border-slate-800 pt-2 text-slate-400 sm:grid-cols-3">
              {Object.entries(mlStatus.metrics.per_fault_recall).map(
                ([fault, rec]) => (
                  <span key={fault} className="truncate">
                    {fault}: <strong className="text-slate-200">{(rec * 100).toFixed(0)}%</strong>
                  </span>
                )
              )}
            </div>
          </div>
        )}
      </article>
    </section>
  );
}
