import { useState } from 'react';
import { Activity, RefreshCw } from 'lucide-react';
import type { ActivityLogItem } from '../types/nova';

interface ActivityLogsPageProps {
  items: ActivityLogItem[];
  onRefresh: () => void;
}

const STATUS_STYLE: Record<ActivityLogItem['status'], string> = {
  success: 'bg-[#22C55E]/15 text-[#4ADE80] border-[#22C55E]/35',
  error: 'bg-[#EF4444]/15 text-[#F87171] border-[#EF4444]/35',
  blocked: 'bg-[#F59E0B]/15 text-[#FBBF24] border-[#F59E0B]/35',
  info: 'bg-[#38BDF8]/15 text-[#7DD3FC] border-[#38BDF8]/35',
};

export function ActivityLogsPage({ items, onRefresh }: ActivityLogsPageProps) {
  const [statusFilter, setStatusFilter] = useState<'all' | ActivityLogItem['status']>('all');
  const filtered = items.filter((item) =>
    statusFilter === 'all' ? true : item.status === statusFilter,
  );

  return (
    <div className="space-y-5 max-w-6xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
            <Activity className="w-6 h-6 text-[#00D9FF]" />
            Activity &amp; Audit Logs
          </h1>
          <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
            Genuine server-recorded operations with sensitive credentials redacted.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter logs by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as 'all' | ActivityLogItem['status'])}
            className="rounded-lg bg-[#0D1525] border border-slate-700 px-3 py-1.5 text-xs text-[#E6F1FF]"
          >
            <option value="all">All statuses</option>
            <option value="success">Success</option>
            <option value="info">Info</option>
            <option value="error">Error</option>
            <option value="blocked">Blocked</option>
          </select>
          <button
            type="button"
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#111C2E] hover:bg-slate-800 border border-slate-700 text-xs text-[#E6F1FF] cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
        </div>
      </div>

      <div className="nova-glass rounded-2xl overflow-hidden">
        {filtered.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#94A3B8]">
            No audit events match this filter yet.
          </div>
        ) : (
          <div className="divide-y divide-slate-800/80">
            {filtered.map((entry) => (
              <div
                key={entry.id}
                className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 hover:bg-[#111C2E]/40"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-mono text-[#67E8F9]">{entry.action}</span>
                    <span className="text-[11px] text-[#94A3B8]">agent: {entry.agent_id}</span>
                  </div>
                  <p className="text-xs text-[#E6F1FF]/90 break-words">{entry.detail}</p>
                </div>
                <div className="flex items-center gap-3 shrink-0">
                  <span
                    className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full border ${STATUS_STYLE[entry.status]}`}
                  >
                    {entry.status}
                  </span>
                  <span className="text-[11px] font-mono text-[#94A3B8]">
                    {new Date(entry.timestamp).toLocaleString()}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
