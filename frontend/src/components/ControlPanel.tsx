import { useEffect, useState, type FormEvent } from 'react';
import { Play, RotateCcw, Square, SlidersHorizontal } from 'lucide-react';
import type { MotorState } from '../types/telemetry';

interface ControlPanelProps {
  motorState: MotorState | null;
  currentLoadSetpoint: number | null;
  busy: boolean;
  actionError: string | null;
  onStart: () => Promise<void>;
  onStop: () => Promise<void>;
  onReset: () => Promise<void>;
  onSetLoad: (loadPercent: number) => Promise<void>;
}

export function ControlPanel({
  motorState,
  currentLoadSetpoint,
  busy,
  actionError,
  onStart,
  onStop,
  onReset,
  onSetLoad,
}: ControlPanelProps) {
  const [loadInput, setLoadInput] = useState<number>(75);

  useEffect(() => {
    if (currentLoadSetpoint !== null) {
      setLoadInput(currentLoadSetpoint);
    }
  }, [currentLoadSetpoint]);

  const canStart = motorState === 'STOPPED' && !busy;
  const canStop = (motorState === 'STARTING' || motorState === 'RUNNING') && !busy;

  const handleLoadSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await onSetLoad(loadInput);
  };

  return (
    <section
      aria-labelledby="motor-controls-heading"
      className="rounded-xl border border-slate-800 bg-slate-900/80 p-4"
    >
      <div className="mb-3 flex items-center justify-between">
        <h2
          id="motor-controls-heading"
          className="text-sm font-semibold uppercase tracking-wider text-slate-300"
        >
          Motor Controls
        </h2>
        <span className="text-xs text-slate-400">
          Setpoint: {currentLoadSetpoint !== null ? `${currentLoadSetpoint.toFixed(0)}%` : '--'}
        </span>
      </div>

      <div className="grid grid-cols-3 gap-2">
        <button
          type="button"
          onClick={() => void onStart()}
          disabled={!canStart}
          className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-sm font-semibold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
        >
          <Play className="h-4 w-4" aria-hidden="true" />
          <span>Start</span>
        </button>

        <button
          type="button"
          onClick={() => void onStop()}
          disabled={!canStop}
          className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-lg bg-rose-600 px-3 py-2 text-sm font-semibold text-white transition hover:bg-rose-500 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
        >
          <Square className="h-4 w-4" aria-hidden="true" />
          <span>Stop</span>
        </button>

        <button
          type="button"
          onClick={() => void onReset()}
          disabled={busy}
          className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm font-semibold text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <RotateCcw className="h-4 w-4" aria-hidden="true" />
          <span>Reset</span>
        </button>
      </div>

      <form onSubmit={(e) => void handleLoadSubmit(e)} className="mt-4 space-y-2.5">
        <div className="flex items-center justify-between">
          <label
            htmlFor="load-setpoint-range"
            className="flex items-center gap-1.5 text-xs font-medium text-slate-300"
          >
            <SlidersHorizontal className="h-3.5 w-3.5 text-sky-400" aria-hidden="true" />
            <span>Shaft Load Setpoint (0–120% rated)</span>
          </label>
          <span className="font-mono text-sm font-semibold text-sky-300">
            {loadInput}%
          </span>
        </div>

        <input
          id="load-setpoint-range"
          name="load_percent"
          type="range"
          min={0}
          max={120}
          step={5}
          value={loadInput}
          onChange={(e) => setLoadInput(Number(e.target.value))}
          className="w-full accent-sky-500"
        />

        <button
          type="submit"
          disabled={busy || motorState === null}
          className="min-h-11 w-full rounded-lg bg-sky-600 px-3 py-2 text-sm font-semibold text-white transition hover:bg-sky-500 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
        >
          Apply Load Setpoint
        </button>
      </form>

      {actionError && (
        <p
          role="alert"
          className="mt-3 rounded-md border border-rose-500/40 bg-rose-500/15 px-2.5 py-1.5 text-xs text-rose-200"
        >
          {actionError}
        </p>
      )}
    </section>
  );
}
