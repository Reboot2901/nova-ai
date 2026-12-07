import { useCallback, useEffect, useState } from 'react';
import { BarChart3, RefreshCw } from 'lucide-react';
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { novaApi } from '../services/api';

type AnalyticsData = Awaited<ReturnType<typeof novaApi.getAnalyticsSummary>>;

export function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await novaApi.getAnalyticsSummary());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load genuine NOVA analytics.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
            <BarChart3 className="w-6 h-6 text-[#00D9FF]" />
            NOVA Analytics — Genuine Recorded Telemetry
          </h1>
          <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
            All metrics are queried directly from your persisted NOVA database. Zero synthetic or
            placeholder numbers.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#0D1525] border border-slate-700 text-xs text-[#E6F1FF] cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh Metrics
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3 text-xs text-[#FCA5A5]"
        >
          {error}
        </div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="nova-glass rounded-2xl p-4 space-y-1">
              <div className="text-[11px] uppercase tracking-wider text-[#94A3B8]">
                Productivity Tasks
              </div>
              <div className="text-2xl font-bold text-[#E6F1FF]">
                {data.productivity.tasks_completed} / {data.productivity.tasks_total}
              </div>
              <div className="text-[11px] text-[#94A3B8]">
                {data.productivity.habits_count} habits · {data.productivity.flashcards_count}{' '}
                flashcards · {data.productivity.reminders_count} reminders
              </div>
            </div>

            <div className="nova-glass rounded-2xl p-4 space-y-1">
              <div className="text-[11px] uppercase tracking-wider text-[#94A3B8]">
                Measured AI Tokens
              </div>
              <div className="text-2xl font-bold text-[#00D9FF]">
                {data.ai_usage.measured_total_tokens.toLocaleString()}
              </div>
              <div className="text-[11px] text-[#94A3B8]">
                {data.ai_usage.conversations_count} chats · {data.ai_usage.messages_count} messages
              </div>
            </div>

            <div className="nova-glass rounded-2xl p-4 space-y-1">
              <div className="text-[11px] uppercase tracking-wider text-[#94A3B8]">
                Estimated API Cost (USD)
              </div>
              <div className="text-2xl font-bold text-[#4ADE80]">
                ${data.ai_usage.estimated_cost_usd.toFixed(4)}
              </div>
              <div className="text-[11px] text-[#FDE68A]">
                Estimate only (Flash reference rates)
              </div>
            </div>

            <div className="nova-glass rounded-2xl p-4 space-y-1">
              <div className="text-[11px] uppercase tracking-wider text-[#94A3B8]">
                Multi-Agent &amp; Governance
              </div>
              <div className="text-2xl font-bold text-[#E6F1FF]">
                {data.intelligence.agent_success_rate_pct !== null
                  ? `${data.intelligence.agent_success_rate_pct}%`
                  : 'N/A'}
              </div>
              <div className="text-[11px] text-[#94A3B8]">
                {data.intelligence.agent_runs_total} agent runs ·{' '}
                {data.intelligence.workflows_total} workflows ·{' '}
                {data.intelligence.approvals_pending} pending approvals
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <section className="lg:col-span-8 nova-glass rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-semibold text-[#E6F1FF]">
                Recorded Daily Audit Activity (Last 7 Active Days)
              </h2>
              {data.daily_activity.length === 0 ? (
                <p className="text-xs text-[#94A3B8] py-12 text-center">
                  No recorded activity events yet.
                </p>
              ) : (
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.daily_activity}>
                      <XAxis dataKey="date" stroke="#94A3B8" fontSize={11} />
                      <YAxis stroke="#94A3B8" fontSize={11} allowDecimals={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#0D1525',
                          borderColor: '#1E293B',
                          borderRadius: '10px',
                          fontSize: '12px',
                        }}
                      />
                      <Bar dataKey="events" fill="#00D9FF" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>

            <section className="lg:col-span-4 nova-glass rounded-2xl p-5 space-y-3 text-xs">
              <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider">
                Knowledge &amp; Security Posture
              </h2>
              <div className="space-y-2">
                <div className="flex justify-between py-1.5 border-b border-slate-800">
                  <span className="text-[#94A3B8]">Stored Memories</span>
                  <span className="font-mono text-[#E6F1FF]">
                    {data.intelligence.memories_stored}
                  </span>
                </div>
                <div className="flex justify-between py-1.5 border-b border-slate-800">
                  <span className="text-[#94A3B8]">Indexed RAG Documents</span>
                  <span className="font-mono text-[#E6F1FF]">
                    {data.intelligence.documents_indexed}
                  </span>
                </div>
                <div className="flex justify-between py-1.5 border-b border-slate-800">
                  <span className="text-[#94A3B8]">Security &amp; Approval Events</span>
                  <span className="font-mono text-[#E6F1FF]">
                    {data.security.security_events_count}
                  </span>
                </div>
                <div className="flex justify-between py-1.5 border-b border-slate-800">
                  <span className="text-[#94A3B8]">Blocked / Error Events</span>
                  <span className="font-mono text-[#FCA5A5]">
                    {data.security.blocked_or_error_events_count}
                  </span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-[#94A3B8]">Emergency Stop Status</span>
                  <span
                    className={`font-mono ${
                      data.security.emergency_stop_active ? 'text-[#EF4444]' : 'text-[#4ADE80]'
                    }`}
                  >
                    {data.security.emergency_stop_active ? 'ACTIVE' : 'STANDBY'}
                  </span>
                </div>
              </div>
              <p className="text-[11px] text-[#94A3B8] pt-2 leading-relaxed">
                {data.ai_usage.cost_note}
              </p>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
