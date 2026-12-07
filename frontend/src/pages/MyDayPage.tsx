import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Bell, Calendar, CheckCircle2, Save, Sun } from 'lucide-react';
import { novaApi } from '../services/api';
import type { NavModuleId } from '../types/nova';

interface MyDayPageProps {
  onNavigate: (id: NavModuleId) => void;
}

interface BriefingData {
  date_iso: string;
  summary: {
    active_tasks: number;
    completed_tasks: number;
    overdue_tasks: number;
    pending_reminders: number;
    completion_rate_percent: number;
    calendar_proposals: number;
  };
  priority_tasks: Array<{ id: string; title: string; priority: string; category: string; is_overdue: boolean }>;
  pending_reminders: Array<{ id: string; title: string; remind_at: string; timezone: string }>;
  calendar_proposals: Array<{ id: string; title: string; status: string }>;
  reflection: { wins: string; blockers: string; tomorrow_focus: string };
}

export function MyDayPage({ onNavigate }: MyDayPageProps) {
  const [data, setData] = useState<BriefingData | null>(null);
  const [wins, setWins] = useState('');
  const [blockers, setBlockers] = useState('');
  const [tomorrowFocus, setTomorrowFocus] = useState('');
  const [saved, setSaved] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = (await novaApi.getMyDayBriefing()) as BriefingData;
      setData(res);
      setWins(res.reflection.wins || '');
      setBlockers(res.reflection.blockers || '');
      setTomorrowFocus(res.reflection.tomorrow_focus || '');
    } catch {
      // Handled gracefully
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSaveReflection = async (e: FormEvent) => {
    e.preventDefault();
    await novaApi.saveReflection({ wins, blockers, tomorrow_focus: tomorrowFocus });
    setSaved(true);
    window.setTimeout(() => setSaved(false), 1800);
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
            <Sun className="w-6 h-6 text-[#00D9FF]" />
            My Day Briefing
          </h1>
          <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
            Genuine daily overview synthesised strictly from your saved tasks, reminders, and reflections.
          </p>
        </div>
        <button
          type="button"
          onClick={() => onNavigate('tasks-reminders')}
          className="px-4 py-2 rounded-xl bg-[#00D9FF] text-[#070B14] font-semibold text-xs cursor-pointer"
        >
          Manage Tasks &amp; Reminders
        </button>
      </div>

      {data && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              { label: 'Active Tasks', val: data.summary.active_tasks, accent: 'text-[#00D9FF]' },
              { label: 'Completed', val: data.summary.completed_tasks, accent: 'text-[#22C55E]' },
              { label: 'Overdue', val: data.summary.overdue_tasks, accent: 'text-[#EF4444]' },
              { label: 'Pending Reminders', val: data.summary.pending_reminders, accent: 'text-[#F59E0B]' },
            ].map((m) => (
              <div key={m.label} className="nova-glass rounded-2xl p-4">
                <div className="text-xs text-[#94A3B8]">{m.label}</div>
                <div className={`text-2xl font-bold mt-1 ${m.accent}`}>{m.val}</div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <section className="nova-glass rounded-2xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 text-[#00D9FF]" />
                  Priority Tasks
                </h2>
                <span className="text-xs font-mono text-[#67E8F9]">
                  {data.summary.completion_rate_percent}% done
                </span>
              </div>
              {data.priority_tasks.length === 0 ? (
                <p className="text-xs text-[#94A3B8] py-4">No active tasks yet. Add tasks in Tasks &amp; Reminders.</p>
              ) : (
                <ul className="space-y-2">
                  {data.priority_tasks.map((t) => (
                    <li
                      key={t.id}
                      className="rounded-xl bg-[#070B14]/70 border border-slate-800 px-3.5 py-2.5 flex items-center justify-between gap-2 text-xs"
                    >
                      <span className="text-[#E6F1FF] truncate">{t.title}</span>
                      <span className="font-mono uppercase text-[10px] px-2 py-0.5 rounded bg-slate-800 text-[#67E8F9] shrink-0">
                        {t.priority}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="nova-glass rounded-2xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2">
                  <Bell className="w-4 h-4 text-[#F59E0B]" />
                  Pending Reminders &amp; Agenda
                </h2>
                <button
                  type="button"
                  onClick={() => onNavigate('calendar')}
                  className="text-xs text-[#38BDF8] hover:text-[#67E8F9] inline-flex items-center gap-1 cursor-pointer"
                >
                  <Calendar className="w-3.5 h-3.5" />
                  Calendar
                </button>
              </div>
              {data.pending_reminders.length === 0 ? (
                <p className="text-xs text-[#94A3B8] py-4">No pending reminders scheduled.</p>
              ) : (
                <ul className="space-y-2">
                  {data.pending_reminders.map((r) => (
                    <li
                      key={r.id}
                      className="rounded-xl bg-[#070B14]/70 border border-slate-800 px-3.5 py-2.5 flex items-center justify-between gap-2 text-xs"
                    >
                      <span className="text-[#E6F1FF] truncate">{r.title}</span>
                      <span className="font-mono text-[10px] text-[#94A3B8] shrink-0">
                        {r.remind_at.slice(0, 16).replace('T', ' ')}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <form onSubmit={handleSaveReflection} className="nova-glass rounded-2xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider">
                End-of-Day Reflection &amp; Tomorrow Preview ({data.date_iso})
              </h2>
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#00D9FF] text-[#070B14] font-semibold text-xs cursor-pointer"
              >
                <Save className="w-3.5 h-3.5" />
                {saved ? 'Saved' : 'Save Reflection'}
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label htmlFor="ref-wins" className="block text-xs text-[#94A3B8] mb-1">Key Wins Today</label>
                <textarea
                  id="ref-wins"
                  rows={3}
                  value={wins}
                  onChange={(e) => setWins(e.target.value)}
                  className="w-full rounded-xl bg-[#070B14] border border-slate-700 p-2.5 text-xs text-[#E6F1FF]"
                />
              </div>
              <div>
                <label htmlFor="ref-blockers" className="block text-xs text-[#94A3B8] mb-1">Blockers / Notes</label>
                <textarea
                  id="ref-blockers"
                  rows={3}
                  value={blockers}
                  onChange={(e) => setBlockers(e.target.value)}
                  className="w-full rounded-xl bg-[#070B14] border border-slate-700 p-2.5 text-xs text-[#E6F1FF]"
                />
              </div>
              <div>
                <label htmlFor="ref-tomorrow" className="block text-xs text-[#94A3B8] mb-1">Tomorrow Focus</label>
                <textarea
                  id="ref-tomorrow"
                  rows={3}
                  value={tomorrowFocus}
                  onChange={(e) => setTomorrowFocus(e.target.value)}
                  className="w-full rounded-xl bg-[#070B14] border border-slate-700 p-2.5 text-xs text-[#E6F1FF]"
                />
              </div>
            </div>
          </form>
        </>
      )}
    </div>
  );
}
