import type { ReadinessState } from '../../types/nova';

interface StatusBadgeProps {
  status: ReadinessState;
  label: string;
}

const STYLE_MAP: Record<ReadinessState, string> = {
  online: 'bg-[#22C55E]/15 text-[#4ADE80] border-[#22C55E]/35',
  connected: 'bg-[#22C55E]/15 text-[#4ADE80] border-[#22C55E]/35',
  ai_operational: 'bg-[#22C55E]/15 text-[#4ADE80] border-[#22C55E]/35',
  active: 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/35',
  ready: 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/35',
  ai_configured: 'bg-[#38BDF8]/15 text-[#7DD3FC] border-[#38BDF8]/35',
  connecting: 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/35',
  processing: 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/45',
  local_dev: 'bg-[#38BDF8]/15 text-[#7DD3FC] border-[#38BDF8]/35',
  unconfigured: 'bg-[#F59E0B]/15 text-[#FBBF24] border-[#F59E0B]/35',
  retrying: 'bg-[#F59E0B]/15 text-[#FDE68A] border-[#F59E0B]/45',
  fallback_active: 'bg-[#F59E0B]/15 text-[#FDE68A] border-[#F59E0B]/45',
  service_degraded: 'bg-[#F59E0B]/15 text-[#FBBF24] border-[#F59E0B]/45',
  rate_limited: 'bg-[#F59E0B]/15 text-[#FBBF24] border-[#F59E0B]/45',
  offline: 'bg-slate-700/40 text-[#94A3B8] border-slate-600/50',
  backend_offline: 'bg-[#EF4444]/15 text-[#F87171] border-[#EF4444]/35',
  unavailable: 'bg-[#EF4444]/15 text-[#F87171] border-[#EF4444]/35',
  provider_unavailable: 'bg-[#EF4444]/15 text-[#F87171] border-[#EF4444]/35',
  authentication_failed: 'bg-[#EF4444]/15 text-[#F87171] border-[#EF4444]/45',
  error: 'bg-[#EF4444]/15 text-[#F87171] border-[#EF4444]/35',
};

const DOT_MAP: Record<ReadinessState, string> = {
  online: 'bg-[#22C55E]',
  connected: 'bg-[#22C55E]',
  ai_operational: 'bg-[#22C55E]',
  active: 'bg-[#00D9FF]',
  ready: 'bg-[#00D9FF]',
  ai_configured: 'bg-[#38BDF8]',
  connecting: 'bg-[#00D9FF] animate-pulse',
  processing: 'bg-[#00D9FF] animate-pulse',
  local_dev: 'bg-[#38BDF8]',
  unconfigured: 'bg-[#F59E0B]',
  retrying: 'bg-[#F59E0B] animate-pulse',
  fallback_active: 'bg-[#F59E0B]',
  service_degraded: 'bg-[#F59E0B]',
  rate_limited: 'bg-[#F59E0B]',
  offline: 'bg-slate-500',
  backend_offline: 'bg-[#EF4444]',
  unavailable: 'bg-[#EF4444]',
  provider_unavailable: 'bg-[#EF4444]',
  authentication_failed: 'bg-[#EF4444]',
  error: 'bg-[#EF4444]',
};

export function StatusBadge({ status, label }: StatusBadgeProps) {
  const style = STYLE_MAP[status] ?? STYLE_MAP.offline;
  const dot = DOT_MAP[status] ?? DOT_MAP.offline;
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border whitespace-nowrap ${style}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${dot}`} aria-hidden="true" />
      {label}
    </span>
  );
}
