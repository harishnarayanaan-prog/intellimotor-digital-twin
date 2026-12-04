import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { TelemetryFrame } from '../types/telemetry';

interface TelemetryChartsProps {
  history: TelemetryFrame[];
  greyedOut: boolean;
}

export function TelemetryCharts({ history, greyedOut }: TelemetryChartsProps) {
  const chartData = history.map((f) => ({
    time: Number(f.sim_time_s.toFixed(1)),
    speed_rpm: Number(f.speed_rpm.toFixed(1)),
    line_current_a: Number(f.line_current_a.toFixed(2)),
    winding_temp_c: Number(f.winding_temp_c.toFixed(2)),
    bearing_temp_c: Number(f.bearing_temp_c.toFixed(2)),
    vibration_rms: Number(f.vibration_rms_mm_s.toFixed(3)),
    vib_1x: Number(f.vibration_bands_mm_s.one_x_mm_s.toFixed(3)),
    vib_hf: Number(f.vibration_bands_mm_s.high_freq_bearing_mm_s.toFixed(3)),
  }));

  return (
    <section
      aria-labelledby="charts-heading"
      className={`grid grid-cols-1 gap-4 lg:grid-cols-2 ${greyedOut ? 'opacity-50 grayscale' : ''}`}
    >
      <h2 id="charts-heading" className="sr-only">
        Telemetry History and Vibration Trends
      </h2>

      <article className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-200">
          Rolling History: Current (A) & Temperatures (°C)
        </h3>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height={240} minWidth={240}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis
                dataKey="time"
                stroke="#94a3b8"
                fontSize={11}
                tickFormatter={(v) => `${v}s`}
              />
              <YAxis stroke="#94a3b8" fontSize={11} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f172a',
                  borderColor: '#334155',
                  color: '#f8fafc',
                  fontSize: '12px',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              <Line
                type="monotone"
                dataKey="line_current_a"
                name="Current (A)"
                stroke="#fbbf24"
                dot={false}
                strokeWidth={2}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="winding_temp_c"
                name="Winding (°C)"
                stroke="#f87171"
                dot={false}
                strokeWidth={2}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="bearing_temp_c"
                name="Bearing (°C)"
                stroke="#38bdf8"
                dot={false}
                strokeWidth={2}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </article>

      <article className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-200">
          Vibration RMS Trend & Components (mm/s)
        </h3>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height={240} minWidth={240}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis
                dataKey="time"
                stroke="#94a3b8"
                fontSize={11}
                tickFormatter={(v) => `${v}s`}
              />
              <YAxis stroke="#94a3b8" fontSize={11} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f172a',
                  borderColor: '#334155',
                  color: '#f8fafc',
                  fontSize: '12px',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              <Line
                type="monotone"
                dataKey="vibration_rms"
                name="Total RMS (mm/s)"
                stroke="#34d399"
                dot={false}
                strokeWidth={2}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="vib_1x"
                name="1x Rotor (mm/s)"
                stroke="#a78bfa"
                dot={false}
                strokeWidth={1.5}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="vib_hf"
                name="HF Bearing (mm/s)"
                stroke="#fb7185"
                dot={false}
                strokeWidth={1.5}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </article>
    </section>
  );
}
