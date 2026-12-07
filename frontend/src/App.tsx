import { useCallback, useEffect, useState } from 'react';
import { Bell, Menu, MessageSquare, RefreshCw, X } from 'lucide-react';
import type {
  ActivityLogItem,
  AgentsResponse,
  ConversationSummary,
  ModelCatalogItem,
  NavModuleId,
  NovaCoreState,
  SystemReadinessResponse,
  UserPreferences,
} from './types/nova';
import { novaApi } from './services/api';
import { getNavItem } from './utils/navigation';
import { ErrorBoundary } from './components/common/ErrorBoundary';
import { AmbientParticles } from './components/common/AmbientParticles';
import { StatusBadge } from './components/common/StatusBadge';
import { StartupSequence } from './components/core/StartupSequence';
import { Sidebar } from './components/layout/Sidebar';
import { CommandCentrePage } from './pages/CommandCentrePage';
import { ChatPage } from './pages/ChatPage';
import { AgentsPage } from './pages/AgentsPage';
import { ActivityLogsPage } from './pages/ActivityLogsPage';
import { SecurityPage } from './pages/SecurityPage';
import { SettingsPage } from './pages/SettingsPage';
import { ModuleRoadmapPage } from './pages/ModuleRoadmapPage';

const DEFAULT_PREFERENCES: UserPreferences = {
  preferred_name: 'Operator',
  greeting_style: 'professional',
  tone: 'balanced',
  response_length: 'concise',
  preferred_model: 'gemini-3.8-flash',
  max_output_tokens: 2048,
  temperature: 0.7,
  timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
  animation_intensity: 'standard',
  reduced_motion: false,
  skip_startup_animation: false,
  startup_voice_enabled: false,
  ambient_particles: true,
};

function NovaAppContent() {
  const [activeModule, setActiveModule] = useState<NavModuleId>('command-centre');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  const [showStartup, setShowStartup] = useState(true);
  const [readiness, setReadiness] = useState<SystemReadinessResponse | null>(null);
  const [readinessLoading, setReadinessLoading] = useState(true);
  const [readinessError, setReadinessError] = useState<string | null>(null);

  const [preferences, setPreferences] = useState<UserPreferences>(DEFAULT_PREFERENCES);
  const [models, setModels] = useState<ModelCatalogItem[]>([]);
  const [defaultModel, setDefaultModel] = useState('gemini-3.8-flash');
  const [agentsData, setAgentsData] = useState<AgentsResponse | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activity, setActivity] = useState<ActivityLogItem[]>([]);

  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [pendingPrompt, setPendingPrompt] = useState<string | null>(null);
  const [chatCoreState, setChatCoreState] = useState<NovaCoreState>('standby');

  const refreshConversations = useCallback(async () => {
    try {
      const list = await novaApi.listConversations();
      setConversations(list);
    } catch {
      // Handled by global readiness state
    }
  }, []);

  const refreshActivity = useCallback(async () => {
    try {
      const data = await novaApi.getActivity(60);
      setActivity(data.items);
    } catch {
      // Handled by global readiness state
    }
  }, []);

  const loadBootstrap = useCallback(async () => {
    setReadinessLoading(true);
    setReadinessError(null);
    try {
      const [readinessRes, prefsRes, modelsRes, agentsRes, convsRes, actRes] = await Promise.all([
        novaApi.getReadiness(),
        novaApi.getPreferences(),
        novaApi.getModels(),
        novaApi.getAgents(),
        novaApi.listConversations(),
        novaApi.getActivity(60),
      ]);
      setReadiness(readinessRes);
      setPreferences(prefsRes);
      if (prefsRes.skip_startup_animation) {
        setShowStartup(false);
      }
      setModels(modelsRes.models);
      setDefaultModel(modelsRes.default_model);
      setAgentsData(agentsRes);
      setConversations(convsRes);
      setActivity(actRes.items);
    } catch (err) {
      setReadiness(null);
      setReadinessError(
        err instanceof Error
          ? err.message
          : 'Unable to contact NOVA Core backend on http://127.0.0.1:8000.',
      );
    } finally {
      setReadinessLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBootstrap();
  }, [loadBootstrap]);

  const handleSavePreferences = async (next: UserPreferences) => {
    const saved = await novaApi.savePreferences(next);
    setPreferences(saved);
    await refreshActivity();
  };

  const handleQuickPrompt = (prompt: string) => {
    setActiveConversationId(null);
    setPendingPrompt(prompt);
    setActiveModule('ai-chat');
  };

  const handleOpenConversation = (id: string) => {
    setActiveConversationId(id);
    setActiveModule('ai-chat');
  };

  const backendOnline = Boolean(readiness && !readinessError);
  const aiConfigured = Boolean(readiness?.ai_configured);

  const effectiveCoreState: NovaCoreState = !backendOnline
    ? 'offline'
    : chatCoreState !== 'standby'
      ? chatCoreState
      : aiConfigured
        ? 'standby'
        : 'awaiting_approval';

  const currentNav = getNavItem(activeModule);
  const notificationItems = [
    ...(readinessError
      ? [{ id: 'offline', title: 'Backend Offline', detail: readinessError, severity: 'error' as const }]
      : []),
    ...(readiness && !readiness.ai_configured
      ? [
          {
            id: 'ai-key',
            title: 'Gemini API Key Unconfigured',
            detail: 'Add GEMINI_API_KEY to backend/.env and restart the backend to enable live AI chat.',
            severity: 'unconfigured' as const,
          },
        ]
      : []),
    {
      id: 'phase1',
      title: 'Phase 1 Local Dev Mode',
      detail: 'SQLite storage is active. Firebase Authentication and Cloud Firestore arrive in Phase 3.',
      severity: 'local_dev' as const,
    },
  ];

  if (showStartup) {
    return (
      <StartupSequence
        readiness={readiness}
        loading={readinessLoading}
        error={readinessError}
        preferences={preferences}
        onRetry={() => void loadBootstrap()}
        onComplete={() => setShowStartup(false)}
      />
    );
  }

  return (
    <div className="min-h-screen w-full bg-[#070B14] nova-grid-bg text-[#E6F1FF] flex relative">
      <AmbientParticles
        enabled={preferences.ambient_particles}
        intensity={preferences.animation_intensity}
        reducedMotion={preferences.reduced_motion}
      />

      <Sidebar
        activeModule={activeModule}
        onSelect={setActiveModule}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        aiConfigured={aiConfigured}
        backendOnline={backendOnline}
      />

      <div className="flex-1 min-w-0 flex flex-col relative z-10">
        {/* Top Bar */}
        <header className="h-16 px-3.5 sm:px-6 border-b border-[#00D9FF]/12 bg-[#070B14]/85 backdrop-blur-md sticky top-0 z-30 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden p-2 rounded-lg text-[#94A3B8] hover:text-[#E6F1FF] hover:bg-[#111C2E] cursor-pointer"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <div className="text-sm font-semibold text-[#E6F1FF] truncate">{currentNav.label}</div>
              <div className="text-[11px] text-[#94A3B8] truncate hidden sm:block">
                NOVA &mdash; Your world. Intelligently connected.
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <div className="hidden sm:block">
              <StatusBadge
                status={!backendOnline ? 'offline' : aiConfigured ? 'connected' : 'unconfigured'}
                label={!backendOnline ? 'Core Offline' : aiConfigured ? 'AI Connected' : 'AI Unconfigured'}
              />
            </div>

            {activeModule !== 'ai-chat' && (
              <button
                type="button"
                onClick={() => setActiveModule('ai-chat')}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-medium cursor-pointer"
              >
                <MessageSquare className="w-3.5 h-3.5" />
                <span className="hidden xs:inline">Chat</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => void loadBootstrap()}
              aria-label="Refresh system status"
              title="Refresh system readiness"
              className="p-2 rounded-lg text-[#94A3B8] hover:text-[#67E8F9] hover:bg-[#111C2E] cursor-pointer"
            >
              <RefreshCw className={`w-4 h-4 ${readinessLoading ? 'animate-spin' : ''}`} />
            </button>

            <div className="relative">
              <button
                type="button"
                onClick={() => setNotificationsOpen((v) => !v)}
                aria-label="Open notifications"
                aria-expanded={notificationsOpen}
                className="relative p-2 rounded-lg text-[#94A3B8] hover:text-[#67E8F9] hover:bg-[#111C2E] cursor-pointer"
              >
                <Bell className="w-4 h-4" />
                {(!backendOnline || !aiConfigured) && (
                  <span
                    className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-[#F59E0B]"
                    aria-hidden="true"
                  />
                )}
              </button>

              {notificationsOpen && (
                <div className="absolute right-0 mt-2 w-80 max-w-[90vw] nova-glass rounded-2xl p-4 shadow-2xl z-40 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wider text-[#67E8F9]">
                      Notification Centre
                    </span>
                    <button
                      type="button"
                      onClick={() => setNotificationsOpen(false)}
                      aria-label="Close notifications"
                      className="text-[#94A3B8] hover:text-[#E6F1FF] cursor-pointer"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>
                  <div className="space-y-2">
                    {notificationItems.map((note) => (
                      <div
                        key={note.id}
                        className="rounded-xl bg-[#070B14]/80 border border-slate-800 p-3 space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-medium text-[#E6F1FF]">{note.title}</span>
                          <StatusBadge status={note.severity} label={note.severity.replace('_', ' ')} />
                        </div>
                        <p className="text-[11px] text-[#94A3B8] leading-relaxed">{note.detail}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Main View */}
        <main className="flex-1 p-3.5 sm:p-6 min-w-0">
          {activeModule === 'command-centre' && (
            <CommandCentrePage
              readiness={readiness}
              readinessLoading={readinessLoading}
              readinessError={readinessError}
              onRefreshReadiness={() => void loadBootstrap()}
              preferences={preferences}
              agentsData={agentsData}
              conversations={conversations}
              activity={activity}
              coreState={effectiveCoreState}
              onNavigate={setActiveModule}
              onQuickPrompt={handleQuickPrompt}
              onOpenConversation={handleOpenConversation}
            />
          )}

          {activeModule === 'ai-chat' && (
            <ChatPage
              aiConfigured={aiConfigured}
              models={models}
              defaultModel={defaultModel}
              preferences={preferences}
              conversations={conversations}
              activeConversationId={activeConversationId}
              pendingPrompt={pendingPrompt}
              onConsumePendingPrompt={() => setPendingPrompt(null)}
              onSelectConversation={setActiveConversationId}
              onConversationsChanged={refreshConversations}
              onActivityChanged={refreshActivity}
              onCoreStateChange={setChatCoreState}
            />
          )}

          {activeModule === 'ai-agents' && <AgentsPage agentsData={agentsData} />}

          {activeModule === 'activity-logs' && (
            <ActivityLogsPage items={activity} onRefresh={() => void refreshActivity()} />
          )}

          {activeModule === 'security' && <SecurityPage readiness={readiness} />}

          {activeModule === 'settings' && (
            <SettingsPage
              preferences={preferences}
              models={models}
              readiness={readiness}
              onSave={handleSavePreferences}
              onReplayStartup={() => setShowStartup(true)}
            />
          )}

          {!currentNav.activeInPhase1 && (
            <ModuleRoadmapPage
              module={currentNav}
              onAskNova={handleQuickPrompt}
              onReturnHome={() => setActiveModule('command-centre')}
            />
          )}
        </main>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <NovaAppContent />
    </ErrorBoundary>
  );
}
