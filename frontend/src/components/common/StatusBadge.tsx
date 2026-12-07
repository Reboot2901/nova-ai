import type { ReadinessState } from '../../types/nova';

interface StatusBadgeProps {
  status: ReadinessState;
  label: string;
}

const STYLE_MAP: Record<ReadinessState, string> = {
  online: 'bg-[#22C55E]/15 text-[#4ADE80] border-[#22C55E]/35',
  connected: 'bg-[#22C55E]/15 text-[#4ADE80] border-[#22C55E]/35',
  active: 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/35',
  ready: 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/35',
  local_dev: 'bg-[#38BDF8]/15 text-[#7DD3FC] border-[#38BDF8]/35',
  unconfigured: 'bg-[#F59E0B]/15 text-[#FBBF24] border-[#F59E0B]/35',
  offline: 'bg-slate-700/40 text-[#94A3B8] border-slate-600/50',
  unavailable: 'bg-[#EF4444]/15 text-[#F87171] border-[#EF4444]/35',
  error: 'bg-[#EF4444]/15 text-[#F87171] border-[#EF4444]/35',
};

const DOT_MAP: Record<ReadinessState, string> = {
  online: 'bg-[#22C55E]',
  connected: 'bg-[#22C55E]',
  active: 'bg-[#00D9FF]',
  ready: 'bg-[#00D9FF]',
  local_dev: 'bg-[#38BDF8]',
  unconfigured: 'bg-[#F59E0B]',
  offline: 'bg-slate-500',
  unavailable: 'bg-[#EF4444]',
  error: 'bg-[#EF4444]',
};

export function StatusBadge({ status, label }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border whitespace-nowrap ${STYLE_MAP[status]}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${DOT_MAP[status]}`} aria-hidden="true" />
      {label}
    </span>
  );
}
