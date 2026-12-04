import { useState, type FormEvent } from 'react';
import { ShieldAlert, ShieldCheck } from 'lucide-react';
import type { FaultInfo, FaultType } from '../types/telemetry';

interface FaultInjectorPanelProps {
  activeFault: FaultType | null;
  activeSeverity: number | null;
  availableFaults: FaultInfo[];
  busy: boolean;
  onActivateFault: (faultType: FaultType, severity: number) => Promise<void>;
  onClearFault: () => Promise<void>;
}

const DEFAULT_FAULT_OPTIONS: { fault_type: FaultType; label: string }[] = [
  { fault_type: 'overload', label: 'Overload (Up to 140% load)' },
  { fault_type: 'bearing_degradation', label: 'Bearing Degradation' },
  { fault_type: 'rotor_imbalance', label: 'Rotor Imbalance' },
  { fault_type: 'phase_imbalance', label: 'Phase Imbalance' },
  { fault_type: 'overheating', label: 'Overheating (Blocked Cooling)' },
  { fault_type: 'abnormal_vibration', label: 'Abnormal Vibration' },
];

export function FaultInjectorPanel({
  activeFault,
  activeSeverity,
  availableFaults,
  busy,
  onActivateFault,
  onClearFault,
}: FaultInjectorPanelProps) {
  const [selectedFault, setSelectedFault] = useState<FaultType>('overload');
  const [severity, setSeverity] = useState<number>(0.75);

  const selectedDescription =
    availableFaults.find((f) => f.fault_type === selectedFault)?.description ??
    'Select a fault mode and severity to inject into the simulated motor.';

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await onActivateFault(selectedFault, severity);
  };

  return (
    <section
      aria-labelledby="fault-injector-heading"
      className="rounded-xl border border-slate-800 bg-slate-900/80 p-4"
    >
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2
          id="fault-injector-heading"
          className="text-sm font-semibold uppercase tracking-wider text-slate-300"
        >
          Fault Injection
        </h2>
        <span
          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
            activeFault && activeFault !== 'normal'
              ? 'border-rose-500/50 bg-rose-500/15 text-rose-200'
              : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
          }`}
          data-testid="active-fault-badge"
        >
          {activeFault && activeFault !== 'normal' ? (
            <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
          ) : (
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
          )}
          <span>
            {activeFault
              ? activeFault === 'normal'
                ? 'Normal'
                : `${activeFault} (s=${(activeSeverity ?? 0).toFixed(2)})`
              : '--'}
          </span>
        </span>
      </div>

      <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3">
        <div>
          <label
            htmlFor="fault-type-select"
            className="mb-1 block text-xs font-medium text-slate-300"
          >
            Simulated Fault Mode
          </label>
          <select
            id="fault-type-select"
            name="fault_type"
            value={selectedFault}
            onChange={(e) => setSelectedFault(e.target.value as FaultType)}
            className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
          >
            {DEFAULT_FAULT_OPTIONS.map((opt) => (
              <option key={opt.fault_type} value={opt.fault_type}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <p className="text-xs leading-relaxed text-slate-400">
          {selectedDescription}
        </p>

        <div>
          <div className="mb-1 flex items-center justify-between">
            <label
              htmlFor="fault-severity-range"
              className="text-xs font-medium text-slate-300"
            >
              Fault Severity (s ∈ [0.0, 1.0])
            </label>
            <span className="font-mono text-sm font-semibold text-amber-300">
              {severity.toFixed(2)}
            </span>
          </div>
          <input
            id="fault-severity-range"
            name="severity"
            type="range"
            min={0.1}
            max={1.0}
            step={0.05}
            value={severity}
            onChange={(e) => setSeverity(Number(e.target.value))}
            className="w-full accent-amber-500"
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <button
            type="submit"
            disabled={busy}
            className="min-h-11 rounded-lg bg-amber-600 px-3 py-2 text-sm font-semibold text-white transition hover:bg-amber-500 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
          >
            Inject Fault
          </button>
          <button
            type="button"
            onClick={() => void onClearFault()}
            disabled={busy || !activeFault || activeFault === 'normal'}
            className="min-h-11 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm font-semibold text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Clear Fault
          </button>
        </div>
      </form>
    </section>
  );
}
