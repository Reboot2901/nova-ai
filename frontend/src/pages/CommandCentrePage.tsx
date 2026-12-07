import { useEffect, useState, type FormEvent } from 'react';
import {
  Activity,
  ArrowRight,
  Bot,
  Calendar,
  CheckSquare,
  Cpu,
  MessageSquare,
  Mic,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type {
  ActivityLogItem,
  AgentsResponse,
  ConversationSummary,
  NavModuleId,
  NovaCoreState,
  SystemReadinessResponse,
  UserPreferences,
} from '../types/nova';
import { NovaCore } from '../components/core/NovaCore';
import { StatusBadge } from '../components/common/StatusBadge';
import { formatRelativeTime, getTimeOfDayGreeting } from '../utils/navigation';

interface CommandCentrePageProps {
  readiness: SystemReadinessResponse | null;
  readinessLoading: boolean;
  readinessError: string | null;
  onRefreshReadiness: () => void;
  preferences: UserPreferences;
  agentsData: AgentsResponse | null;
  conversations: ConversationSummary[];
  activity: ActivityLogItem[];
  coreState: NovaCoreState;
  audioLevels: number[];
  micActive: boolean;
  onToggleVoice: () => void;
  onNavigate: (module: NavModuleId) => void;
  onQuickPrompt: (prompt: string) => void;
  onOpenConversation: (id: string) => void;
}

const QUICK_COMMANDS = [
  {
    label: 'Daily Planning Prompt',
    prompt: 'Help me structure my top 3 priorities and time blocks for today.',
  },
  {
    label: 'Cybersecurity Triage Guide',
    prompt: 'Give me a concise SOC triage checklist for investigating anomalous logins.',
  },
  {
    label: 'Python Architecture Review',
    prompt: 'What are the best practices for structuring a modular FastAPI + React monorepo?',
  },
  {
    label: 'Study Plan Generator',
    prompt: 'Build a focused 7-day study schedule for CompTIA Security+ fundamentals.',
  },
];

interface WidgetPrefs {
  readiness: boolean;
  agents: boolean;
  conversations: boolean;
  activity: boolean;
  roadmapSlots: boolean;
}

const DEFAULT_WIDGETS: WidgetPrefs = {
  readiness: true,
  agents: true,
  conversations: true,
  activity: true,
  roadmapSlots: true,
};

export function CommandCentrePage({
  readiness,
  readinessLoading,
  readinessError,
  onRefreshReadiness,
  preferences,
  agentsData,
  conversations,
  activity,
  coreState,
  audioLevels,
  micActive,
  onToggleVoice,
  onNavigate,
  onQuickPrompt,
  onOpenConversation,
}: CommandCentrePageProps) {
  const [now, setNow] = useState(() => new Date());
  const [quickInput, setQuickInput] = useState('');
  const [showWidgetMenu, setShowWidgetMenu] = useState(false);
  const [widgets, setWidgets] = useState<WidgetPrefs>(() => {
    try {
      const saved = window.localStorage.getItem('nova_dashboard_widgets_v1');
      if (saved) return { ...DEFAULT_WIDGETS, ...JSON.parse(saved) };
    } catch {
      // Ignore storage failures
    }
    return DEFAULT_WIDGETS;
  });

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const toggleWidget = (key: keyof WidgetPrefs) => {
    setWidgets((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      try {
        window.localStorage.setItem('nova_dashboard_widgets_v1', JSON.stringify(next));
      } catch {
        // Ignore storage failures
      }
      return next;
    });
  };

  const handleQuickSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = quickInput.trim();
    if (!trimmed) return;
    setQuickInput('');
    onQuickPrompt(trimmed);
  };

  // Real data breakdown of the 12 registered agents by rollout phase
  const agentPhaseChartData = (() => {
    const agents = agentsData?.agents ?? [];
    const counts = new Map<number, { phase: string; count: number; active: boolean }>();
    for (const agent of agents) {
      const existing = counts.get(agent.phase);
      if (existing) {
        existing.count += 1;
      } else {
        counts.set(agent.phase, {
          phase: `P${agent.phase}`,
          count: 1,
          active: agent.status === 'active',
        });
      }
    }
    return Array.from(counts.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([, val]) => val);
  })();

  const formattedTime = now.toLocaleTimeString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
  const formattedDate = now.toLocaleDateString(undefined, {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Unconfigured Gemini Setup Notice */}
      {readiness && !readiness.ai_configured && (
        <div
          role="alert"
          className="rounded-xl border border-[#F59E0B]/40 bg-[#F59E0B]/10 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="flex items-start gap-3">
            <ShieldAlert className="w-5 h-5 text-[#F59E0B] shrink-0 mt-0.5" />
            <div className="text-sm">
              <div className="font-semibold text-[#FDE68A]">Gemini API Key Not Configured</div>
              <p className="text-xs text-[#E6F1FF]/85 mt-0.5 leading-relaxed">
                Copy <code className="text-[#67E8F9]">.env.example</code> to{' '}
                <code className="text-[#67E8F9]">backend/.env</code>, set{' '}
                <code className="text-[#67E8F9]">GEMINI_API_KEY</code>, and restart the backend to
                enable live AI chat responses.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('settings')}
            className="shrink-0 px-3.5 py-2 rounded-lg bg-[#F59E0B]/20 hover:bg-[#F59E0B]/30 text-[#FDE68A] border border-[#F59E0B]/40 text-xs font-medium cursor-pointer"
          >
            View AI Settings
          </button>
        </div>
      )}

      {/* Hero Greeting + Core + Quick Command */}
      <section className="nova-glass rounded-2xl p-5 sm:p-7 relative overflow-hidden">
        <div className="flex flex-col lg:flex-row items-center lg:items-stretch justify-between gap-6">
          <div className="flex-1 min-w-0 flex flex-col justify-between space-y-5 w-full">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs font-mono uppercase tracking-widest text-[#00D9FF]">
                  {formattedDate} &middot; {formattedTime}
                </p>
                <h1 className="text-xl sm:text-2xl lg:text-3xl font-bold text-[#E6F1FF] mt-1.5 tracking-tight">
                  {getTimeOfDayGreeting(preferences.preferred_name, preferences.greeting_style, now)}
                </h1>
                <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
                  Model: <span className="text-[#67E8F9] font-mono">{preferences.preferred_model}</span>
                  {' · '}Storage: <span className="text-[#E6F1FF]">Local SQLite (Phase 1)</span>
                </p>
              </div>

              <div className="relative">
                <button
                  type="button"
                  onClick={() => setShowWidgetMenu((v) => !v)}
                  aria-expanded={showWidgetMenu}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs text-[#94A3B8] hover:text-[#E6F1FF] bg-[#070B14]/70 border border-slate-700/80 hover:border-[#00D9FF]/40 cursor-pointer"
                >
                  <SlidersHorizontal className="w-3.5 h-3.5" />
                  Widgets
                </button>
                {showWidgetMenu && (
                  <div className="absolute right-0 mt-2 w-56 rounded-xl nova-glass p-3 shadow-2xl z-20 space-y-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                      Dashboard Widgets
                    </div>
                    {(
                      [
                        ['readiness', 'System Readiness'],
                        ['agents', 'Agent Network'],
                        ['conversations', 'Recent Conversations'],
                        ['activity', 'Activity Feed'],
                        ['roadmapSlots', 'Upcoming Modules'],
                      ] as Array<[keyof WidgetPrefs, string]>
                    ).map(([key, label]) => (
                      <label
                        key={key}
                        className="flex items-center justify-between text-xs text-[#E6F1FF] cursor-pointer py-0.5"
                      >
                        <span>{label}</span>
                        <input
                          type="checkbox"
                          checked={widgets[key]}
                          onChange={() => toggleWidget(key)}
                          className="accent-[#00D9FF]"
                        />
                      </label>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Quick AI Chat Input */}
            <form onSubmit={handleQuickSubmit} className="space-y-3">
              <label htmlFor="nova-quick-command" className="sr-only">
                Ask NOVA Core
              </label>
              <div className="flex flex-col sm:flex-row gap-2">
                <div className="relative flex-1 min-w-0">
                  <Sparkles className="w-4 h-4 text-[#00D9FF] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="nova-quick-command"
                    type="text"
                    value={quickInput}
                    onChange={(e) => setQuickInput(e.target.value)}
                    placeholder="Ask NOVA Core anything to start a streaming session..."
                    className="w-full rounded-xl bg-[#070B14]/85 border border-[#00D9FF]/25 focus:border-[#00D9FF] pl-10 pr-4 py-3 text-sm text-[#E6F1FF] placeholder:text-[#94A3B8]/70"
                  />
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={preferences.voice_enabled ? onToggleVoice : () => onNavigate('voice-assistant')}
                    title={
                      preferences.voice_enabled
                        ? micActive
                          ? 'Stop listening'
                          : 'Push to talk (Alt+V)'
                        : 'Voice disabled — open Voice Console'
                    }
                    className={`inline-flex items-center justify-center gap-1.5 px-3.5 py-3 rounded-xl border text-xs font-medium cursor-pointer shrink-0 transition-colors ${
                      micActive
                        ? 'bg-[#EF4444]/20 text-[#FCA5A5] border-[#EF4444]/50'
                        : 'bg-[#111C2E] hover:bg-[#16243b] text-[#67E8F9] border-[#00D9FF]/30'
                    }`}
                  >
                    <Mic className={`w-4 h-4 ${micActive ? 'animate-pulse' : ''}`} />
                    <span className="sm:hidden">{micActive ? 'Stop Mic' : 'Voice'}</span>
                  </button>
                  <button
                    type="submit"
                    disabled={!quickInput.trim()}
                    className="flex-1 sm:flex-none inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] disabled:opacity-45 disabled:cursor-not-allowed text-[#070B14] font-semibold text-sm transition-colors cursor-pointer shrink-0"
                  >
                    <Send className="w-4 h-4" />
                    Ask NOVA
                  </button>
                </div>
              </div>

              {/* Quick Command Pills */}
              <div className="flex flex-wrap gap-2">
                {QUICK_COMMANDS.map((cmd) => (
                  <button
                    key={cmd.label}
                    type="button"
                    onClick={() => onQuickPrompt(cmd.prompt)}
                    className="text-xs px-3 py-1.5 rounded-lg bg-[#070B14]/65 hover:bg-[#00D9FF]/12 text-[#94A3B8] hover:text-[#67E8F9] border border-slate-800 hover:border-[#00D9FF]/35 transition-colors cursor-pointer"
                  >
                    {cmd.label}
                  </button>
                ))}
              </div>
            </form>
          </div>

          {/* Animated NOVA Intelligence Core */}
          <div className="lg:w-64 shrink-0 flex flex-col items-center justify-center rounded-xl bg-[#070B14]/60 border border-[#00D9FF]/15 p-4">
            <NovaCore
              state={coreState}
              size="md"
              intensity={preferences.animation_intensity}
              reducedMotion={preferences.reduced_motion}
              audioLevels={audioLevels}
              sublabel={
                readinessError
                  ? 'Backend unreachable'
                  : readiness?.ai_configured
                    ? 'Gemini SDK · Voice Ready'
                    : 'Awaiting Gemini API key'
              }
            />
          </div>
        </div>
      </section>

      {/* Main Grid: System Readiness & Agent Network */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {widgets.readiness && (
          <section className="lg:col-span-7 nova-glass rounded-2xl p-5 flex flex-col">
            <div className="flex items-center justify-between gap-2 mb-4">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-[#00D9FF]" />
                <h2 className="text-sm font-semibold text-[#E6F1FF]">Live System Readiness</h2>
              </div>
              <button
                type="button"
                onClick={onRefreshReadiness}
                disabled={readinessLoading}
                className="inline-flex items-center gap-1.5 text-xs text-[#94A3B8] hover:text-[#67E8F9] px-2.5 py-1 rounded-lg border border-slate-700/80 hover:border-[#00D9FF]/35 cursor-pointer disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${readinessLoading ? 'animate-spin' : ''}`} />
                Refresh
              </button>
            </div>

            {readinessError ? (
              <div className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/35 p-4 text-xs text-[#FCA5A5]">
                {readinessError}
              </div>
            ) : !readiness ? (
              <div className="py-8 text-center text-xs text-[#94A3B8]">Checking backend services...</div>
            ) : (
              <div className="space-y-2.5">
                {readiness.checks.map((check) => (
                  <div
                    key={check.key}
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-1.5 rounded-xl bg-[#070B14]/65 border border-slate-800/80 px-3.5 py-2.5"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-medium text-[#E6F1FF]">{check.label}</div>
                      <div className="text-[11px] text-[#94A3B8] truncate">{check.detail}</div>
                    </div>
                    <div className="shrink-0">
                      <StatusBadge status={check.status} label={check.display_status} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {widgets.agents && (
          <section className={`${widgets.readiness ? 'lg:col-span-5' : 'lg:col-span-12'} nova-glass rounded-2xl p-5 flex flex-col justify-between`}>
            <div>
              <div className="flex items-center justify-between gap-2 mb-3">
                <div className="flex items-center gap-2">
                  <Bot className="w-4 h-4 text-[#00D9FF]" />
                  <h2 className="text-sm font-semibold text-[#E6F1FF]">Agent Network Rollout</h2>
                </div>
                <button
                  type="button"
                  onClick={() => onNavigate('ai-agents')}
                  className="text-xs text-[#38BDF8] hover:text-[#67E8F9] inline-flex items-center gap-1 cursor-pointer"
                >
                  Inspect all 12
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
              <p className="text-xs text-[#94A3B8] mb-4">
                {agentsData
                  ? `${agentsData.active_count} of ${agentsData.total_count} agents active (NOVA Core online in Phase 1; 11 specialised agents scheduled across Phases 4–8).`
                  : 'Loading registered NOVA agents...'}
              </p>

              {/* Real registered agent count by phase chart */}
              <div className="h-44 w-full">
                {agentPhaseChartData.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={agentPhaseChartData} margin={{ top: 8, right: 8, left: -24, bottom: 0 }}>
                      <XAxis dataKey="phase" stroke="#94A3B8" fontSize={11} tickLine={false} axisLine={false} />
                      <YAxis allowDecimals={false} stroke="#94A3B8" fontSize={11} tickLine={false} axisLine={false} />
                      <Tooltip
                        cursor={{ fill: 'rgba(0, 217, 255, 0.08)' }}
                        contentStyle={{
                          backgroundColor: '#0D1525',
                          borderColor: 'rgba(0, 217, 255, 0.3)',
                          borderRadius: '10px',
                          fontSize: '12px',
                          color: '#E6F1FF',
                        }}
                      />
                      <Bar dataKey="count" name="Registered Agents" radius={[6, 6, 0, 0]}>
                        {agentPhaseChartData.map((entry, idx) => (
                          <Cell key={idx} fill={entry.active ? '#00D9FF' : '#334155'} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="h-full flex items-center justify-center text-xs text-[#94A3B8]">
                    Agent registry unavailable while backend is offline.
                  </div>
                )}
              </div>
            </div>

            <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs">
              <span className="text-[#94A3B8]">Active Core Agent</span>
              <span className="font-mono text-[#67E8F9]">nova_core (Phase 1)</span>
            </div>
          </section>
        )}
      </div>

      {/* Recent Conversations & Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {widgets.conversations && (
          <section className="nova-glass rounded-2xl p-5">
            <div className="flex items-center justify-between gap-2 mb-4">
              <div className="flex items-center gap-2">
                <MessageSquare className="w-4 h-4 text-[#00D9FF]" />
                <h2 className="text-sm font-semibold text-[#E6F1FF]">Recent Conversations</h2>
              </div>
              <button
                type="button"
                onClick={() => onNavigate('ai-chat')}
                className="text-xs text-[#38BDF8] hover:text-[#67E8F9] inline-flex items-center gap-1 cursor-pointer"
              >
                Open AI Chat
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {conversations.length === 0 ? (
              <div className="rounded-xl bg-[#070B14]/60 border border-dashed border-slate-700/80 p-6 text-center">
                <p className="text-xs text-[#94A3B8]">
                  No conversations recorded yet. Use the command bar above or open AI Chat to begin.
                </p>
              </div>
            ) : (
              <ul className="space-y-2">
                {conversations.slice(0, 5).map((conv) => (
                  <li key={conv.id}>
                    <button
                      type="button"
                      onClick={() => onOpenConversation(conv.id)}
                      className="w-full text-left rounded-xl bg-[#070B14]/65 hover:bg-[#111C2E] border border-slate-800/80 hover:border-[#00D9FF]/35 px-3.5 py-2.5 transition-colors cursor-pointer"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-[#E6F1FF] truncate">{conv.title}</span>
                        <span className="text-[11px] text-[#94A3B8] shrink-0">
                          {formatRelativeTime(conv.updated_at)}
                        </span>
                      </div>
                      <p className="text-[11px] text-[#94A3B8] truncate mt-0.5">
                        {conv.last_message_preview || `${conv.message_count} messages · ${conv.model}`}
                      </p>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {widgets.activity && (
          <section className="nova-glass rounded-2xl p-5">
            <div className="flex items-center justify-between gap-2 mb-4">
              <div className="flex items-center gap-2">
                <Activity className="w-4 h-4 text-[#00D9FF]" />
                <h2 className="text-sm font-semibold text-[#E6F1FF]">Recent Activity Logs</h2>
              </div>
              <button
                type="button"
                onClick={() => onNavigate('activity-logs')}
                className="text-xs text-[#38BDF8] hover:text-[#67E8F9] inline-flex items-center gap-1 cursor-pointer"
              >
                Full audit log
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {activity.length === 0 ? (
              <div className="rounded-xl bg-[#070B14]/60 border border-dashed border-slate-700/80 p-6 text-center">
                <p className="text-xs text-[#94A3B8]">No audit entries loaded yet.</p>
              </div>
            ) : (
              <ul className="space-y-2">
                {activity.slice(0, 5).map((item) => (
                  <li
                    key={item.id}
                    className="rounded-xl bg-[#070B14]/65 border border-slate-800/80 px-3.5 py-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-mono text-[#67E8F9] truncate">{item.action}</span>
                      <span className="text-[11px] text-[#94A3B8] shrink-0">
                        {formatRelativeTime(item.timestamp)}
                      </span>
                    </div>
                    <p className="text-[11px] text-[#94A3B8] truncate mt-0.5">{item.detail}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </div>

      {/* Honest Upcoming Phase Slots (No Fabricated Metrics) */}
      {widgets.roadmapSlots && (
        <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {[
            {
              id: 'my-day' as NavModuleId,
              title: 'Daily Agenda & Meetings',
              phase: 'Phase 5',
              icon: Calendar,
              text: 'Google Calendar & My Day briefings activate in Phase 5. Zero fabricated events shown.',
            },
            {
              id: 'tasks-reminders' as NavModuleId,
              title: 'Priority Tasks & Reminders',
              phase: 'Phase 5',
              icon: CheckSquare,
              text: 'Persistent Firestore tasks & timezone reminders activate in Phase 5.',
            },
            {
              id: 'system-monitor' as NavModuleId,
              title: 'Windows System Health',
              phase: 'Phase 4',
              icon: Cpu,
              text: 'Real CPU, RAM, disk, and battery metrics connect via the Phase 4 desktop companion.',
            },
            {
              id: 'approval-centre' as NavModuleId,
              title: 'Pending Approvals',
              phase: 'Phase 7',
              icon: ShieldCheck,
              text: 'Human-in-the-loop sensitive action approvals and Emergency Stop activate in Phase 7.',
            },
          ].map((slot) => {
            const Icon = slot.icon;
            return (
              <button
                key={slot.id}
                type="button"
                onClick={() => onNavigate(slot.id)}
                className="text-left nova-glass nova-glass-hover rounded-2xl p-4 flex flex-col justify-between gap-3 cursor-pointer"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <Icon className="w-4 h-4 text-[#38BDF8] shrink-0" />
                    <span className="text-xs font-semibold text-[#E6F1FF] truncate">{slot.title}</span>
                  </div>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-slate-800 text-[#94A3B8] shrink-0">
                    {slot.phase}
                  </span>
                </div>
                <p className="text-xs text-[#94A3B8] leading-relaxed">{slot.text}</p>
              </button>
            );
          })}
        </section>
      )}
    </div>
  );
}
