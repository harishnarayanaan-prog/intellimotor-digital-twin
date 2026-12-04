import { FlaskConical } from 'lucide-react';

export function SimulatedBadge() {
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border border-amber-400/50 bg-amber-500/15 px-3 py-1 text-xs font-semibold tracking-wider text-amber-200"
      data-testid="simulated-badge"
    >
      <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
      <span>SIMULATED DATA — NO HARDWARE</span>
    </span>
  );
}
