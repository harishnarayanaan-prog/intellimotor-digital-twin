import { Gauge, Thermometer, Zap, Waves } from 'lucide-react';
import type { TelemetryFrame } from '../types/telemetry';

interface TelemetryCardsProps {
  frame: TelemetryFrame | null;
  greyedOut: boolean;
}

function fmt(val: number | undefined, digits: number, unit = ''): string {
  if (val === undefined || Number.isNaN(val)) return '--';
  return `${val.toFixed(digits)}${unit ? ` ${unit}` : ''}`;
}

export function TelemetryCards({ frame, greyedOut }: TelemetryCardsProps) {
  const dimClass = greyedOut ? 'opacity-50 grayscale' : '';
  const speedPct = frame ? Math.min(100, (frame.speed_rpm / 1500) * 100) : 0;
  const gaugeDash = (speedPct / 100) * 251.2;

  return (
    <section aria-labelledby="live-telemetry-heading" className={dimClass}>
      <h2 id="live-telemetry-heading" className="sr-only">
        Live Simulated Telemetry Readings
      </h2>

      {!frame && (
        <div
          role="status"
          className="mb-4 rounded-xl border border-slate-800 bg-slate-900/70 px-4 py-3 text-sm text-slate-300"
          data-testid="awaiting-telemetry"
        >
          Awaiting live simulated telemetry stream from backend... (no placeholder values shown)
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {/* RPM Gauge Card */}
        <article className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="mb-2 flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-400">
            <span>Rotor Speed & Slip</span>
            <Gauge className="h-4 w-4 text-sky-400" aria-hidden="true" />
          </div>

          <div className="flex items-center gap-4">
            <svg
              role="img"
              aria-label={
                frame
                  ? `Rotor speed gauge showing ${frame.speed_rpm.toFixed(1)} rpm`
                  : 'Rotor speed gauge awaiting telemetry'
              }
              viewBox="0 0 100 60"
              className="h-20 w-28 shrink-0"
            >
              <path
                d="M 10 50 A 40 40 0 0 1 90 50"
                fill="none"
                stroke="#1e293b"
                strokeWidth="10"
                strokeLinecap="round"
              />
              <path
                d="M 10 50 A 40 40 0 0 1 90 50"
                fill="none"
                stroke="#38bdf8"
                strokeWidth="10"
                strokeLinecap="round"
                strokeDasharray={`${gaugeDash * 0.5} 251.2`}
              />
            </svg>
            <div>
              <p className="font-mono text-2xl font-bold text-white" data-testid="rpm-value">
                {fmt(frame?.speed_rpm, 1, 'rpm')}
              </p>
              <p className="text-xs text-slate-400">
                Sync: {fmt(frame?.sync_speed_rpm, 0, 'rpm')} | Slip:{' '}
                {frame ? `${(frame.slip * 100).toFixed(2)}%` : '--'}
              </p>
              <p className="text-xs text-slate-400">
                Eff. Load: {fmt(frame?.effective_load_percent, 1, '%')}
              </p>
            </div>
          </div>
        </article>

        {/* Voltage & Phase Currents Card */}
        <article className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="mb-2 flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-400">
            <span>Voltage & 3-Phase Current</span>
            <Zap className="h-4 w-4 text-amber-400" aria-hidden="true" />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <span className="text-xs text-slate-400">Line Voltage</span>
              <p className="font-mono text-xl font-bold text-white">
                {fmt(frame?.line_voltage_v, 1, 'V')}
              </p>
            </div>
            <div>
              <span className="text-xs text-slate-400">Line Current</span>
              <p className="font-mono text-xl font-bold text-amber-300" data-testid="current-value">
                {fmt(frame?.line_current_a, 2, 'A')}
              </p>
            </div>
          </div>

          <div className="mt-2 grid grid-cols-3 gap-1 border-t border-slate-800 pt-2 font-mono text-xs text-slate-300">
            <span>Ia: {fmt(frame?.phase_currents_a.phase_a_a, 2, 'A')}</span>
            <span>Ib: {fmt(frame?.phase_currents_a.phase_b_a, 2, 'A')}</span>
            <span>Ic: {fmt(frame?.phase_currents_a.phase_c_a, 2, 'A')}</span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Unbalance: {fmt(frame?.current_unbalance_percent, 2, '%')} | Freq:{' '}
            {fmt(frame?.frequency_hz, 1, 'Hz')}
          </p>
        </article>

        {/* Torque, Power, PF, Efficiency Card */}
        <article className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="mb-2 flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-400">
            <span>Power & Shaft Torque</span>
            <Waves className="h-4 w-4 text-emerald-400" aria-hidden="true" />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <span className="text-xs text-slate-400">Shaft Torque</span>
              <p className="font-mono text-xl font-bold text-white">
                {fmt(frame?.torque_nm, 2, 'N·m')}
              </p>
            </div>
            <div>
              <span className="text-xs text-slate-400">Mech Power</span>
              <p className="font-mono text-xl font-bold text-emerald-300">
                {frame ? `${(frame.mechanical_power_w / 1000).toFixed(2)} kW` : '--'}
              </p>
            </div>
          </div>

          <div className="mt-2 grid grid-cols-2 gap-x-2 border-t border-slate-800 pt-2 text-xs text-slate-300">
            <span>P_in: {fmt(frame?.active_power_w, 0, 'W')}</span>
            <span>Q: {fmt(frame?.reactive_power_var, 0, 'var')}</span>
            <span>PF: {fmt(frame?.power_factor, 3)}</span>
            <span>
              Eff: {frame ? `${(frame.efficiency * 100).toFixed(1)}%` : '--'}
            </span>
          </div>
        </article>

        {/* Thermal & Vibration Card */}
        <article className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="mb-2 flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-400">
            <span>Thermal & Vibration</span>
            <Thermometer className="h-4 w-4 text-rose-400" aria-hidden="true" />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <span className="text-xs text-slate-400">Winding (Alarm 120°C)</span>
              <p
                className={`font-mono text-xl font-bold ${
                  frame && frame.winding_temp_c >= 120 ? 'text-rose-400' : 'text-white'
                }`}
              >
                {fmt(frame?.winding_temp_c, 1, '°C')}
              </p>
            </div>
            <div>
              <span className="text-xs text-slate-400">Bearing (Alarm 90°C)</span>
              <p
                className={`font-mono text-xl font-bold ${
                  frame && frame.bearing_temp_c >= 90 ? 'text-rose-400' : 'text-white'
                }`}
              >
                {fmt(frame?.bearing_temp_c, 1, '°C')}
              </p>
            </div>
          </div>

          <div className="mt-2 border-t border-slate-800 pt-2 text-xs text-slate-300">
            <p>
              Vibration RMS:{' '}
              <span className="font-mono font-semibold text-sky-300">
                {fmt(frame?.vibration_rms_mm_s, 3, 'mm/s')}
              </span>
            </p>
            <p className="text-slate-400">
              1x: {fmt(frame?.vibration_bands_mm_s.one_x_mm_s, 2)} | HF:{' '}
              {fmt(frame?.vibration_bands_mm_s.high_freq_bearing_mm_s, 2)} | BB:{' '}
              {fmt(frame?.vibration_bands_mm_s.broadband_mm_s, 2)} mm/s
            </p>
          </div>
        </article>
      </div>
    </section>
  );
}
