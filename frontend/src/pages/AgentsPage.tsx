import { useState } from 'react';
import { Bot, Clock, Layers, Lock } from 'lucide-react';
import type { AgentsResponse } from '../types/nova';

interface AgentsPageProps {
  agentsData: AgentsResponse | null;
}

const TIER_STYLES = {
  core: 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/35',
  read_only: 'bg-[#22C55E]/15 text-[#4ADE80] border-[#22C55E]/35',
  standard: 'bg-[#38BDF8]/15 text-[#7DD3FC] border-[#38BDF8]/35',
  sensitive: 'bg-[#F59E0B]/15 text-[#FBBF24] border-[#F59E0B]/35',
};

export function AgentsPage({ agentsData }: AgentsPageProps) {
  const [filter, setFilter] = useState<'all' | 'active' | 'planned'>('all');
  const agents = agentsData?.agents ?? [];
  const filtered = agents.filter((a) => (filter === 'all' ? true : a.status === filter));

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
            <Bot className="w-6 h-6 text-[#00D9FF]" />
            NOVA Specialised Agent Network
          </h1>
          <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
            {agentsData
              ? `${agentsData.active_count} active in Phase 1 · ${agentsData.total_count - agentsData.active_count} scheduled for Phases 4–8 with strict tool isolation.`
              : 'Unable to load agent registry while backend is offline.'}
          </p>
        </div>

        <div className="inline-flex rounded-xl bg-[#0D1525] border border-slate-800 p-1 self-start">
          {(['all', 'active', 'planned'] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setFilter(tab)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition-colors cursor-pointer ${
                filter === tab
                  ? 'bg-[#00D9FF]/15 text-[#67E8F9]'
                  : 'text-[#94A3B8] hover:text-[#E6F1FF]'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {filtered.map((agent) => (
          <article
            key={agent.id}
            className="nova-glass rounded-2xl p-5 flex flex-col justify-between gap-4"
          >
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-[#E6F1FF]">{agent.name}</h2>
                  <p className="text-xs text-[#38BDF8] mt-0.5">{agent.role}</p>
                </div>
                <span
                  className={`text-[10px] font-mono px-2 py-0.5 rounded-full border shrink-0 ${
                    agent.status === 'active'
                      ? 'bg-[#22C55E]/15 text-[#4ADE80] border-[#22C55E]/35'
                      : 'bg-slate-800 text-[#94A3B8] border-slate-700'
                  }`}
                >
                  {agent.status === 'active' ? 'ACTIVE' : `PHASE ${agent.phase}`}
                </span>
              </div>

              <p className="text-xs text-[#94A3B8] leading-relaxed">{agent.description}</p>

              <div className="flex flex-wrap gap-1.5">
                {agent.allowed_tools.map((tool) => (
                  <span
                    key={tool}
                    className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#070B14] border border-slate-800 text-[#94A3B8]"
                  >
                    {tool}
                  </span>
                ))}
              </div>
            </div>

            <div className="pt-3 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border capitalize ${TIER_STYLES[agent.permission_tier]}`}
              >
                <Lock className="w-3 h-3" />
                {agent.permission_tier.replace('_', ' ')}
              </span>
              <span className="inline-flex items-center gap-3 text-[#94A3B8]">
                <span className="inline-flex items-center gap-1">
                  <Layers className="w-3 h-3" />
                  Max {agent.max_steps} steps
                </span>
                <span className="inline-flex items-center gap-1">
                  <Clock className="w-3 h-3" />
                  {agent.timeout_seconds}s
                </span>
              </span>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
