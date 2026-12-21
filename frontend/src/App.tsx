import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Bell,
  CheckSquare,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Mic,
  MicOff,
  OctagonAlert,
  RefreshCw,
  Settings,
  Smartphone,
  Square,
  Volume2,
  VolumeX,
  Workflow,
  X,
  Zap,
} from 'lucide-react';
import type { User as FirebaseUser } from 'firebase/auth';
import type {
  ActivityLogItem,
  AgentsResponse,
  ConversationSummary,
  ModelCatalogItem,
  NavModuleId,
  NovaCoreState,
  ReadinessState,
  SystemReadinessResponse,
  UserPreferences,
  VoiceConfigResponse,
} from './types/nova';
import { novaApi, setApiTokenProvider } from './services/api';
import {
  getFreshFirebaseIdToken,
  isFirebaseClientConfigured,
  signOutFirebase,
  subscribeFirebaseAuth,
} from './services/firebase';
import { getNavItem } from './utils/navigation';
import { useVoiceEngine } from './hooks/useVoiceEngine';
import { AuthGate } from './components/auth/AuthGate';
import { ErrorBoundary } from './components/common/ErrorBoundary';
import { AmbientParticles } from './components/common/AmbientParticles';
import { StatusBadge } from './components/common/StatusBadge';
import { StartupSequence } from './components/core/StartupSequence';
import { Sidebar } from './components/layout/Sidebar';
import { CommandCentrePage } from './pages/CommandCentrePage';
import { ChatPage } from './pages/ChatPage';
import { VoiceAssistantPage } from './pages/VoiceAssistantPage';
import { MemoryPage } from './pages/MemoryPage';
import { SystemMonitorPage } from './pages/SystemMonitorPage';
import { MyDayPage } from './pages/MyDayPage';
import { TasksPage } from './pages/TasksPage';
import { OfficePage } from './pages/OfficePage';
import { DocumentsPage } from './pages/DocumentsPage';
import { VisionPage } from './pages/VisionPage';
import { CybersecurityPage } from './pages/CybersecurityPage';
import { LearningPage, LifestylePage, ResearchPage } from './pages/IntelligenceModulesPage';
import { AutomationsPage } from './pages/AutomationsPage';
import { ConnectedDevicesPage } from './pages/ConnectedDevicesPage';
import { MobileAccessPage } from './pages/MobileAccessPage';
import { ApprovalCentrePage } from './pages/ApprovalCentrePage';
import { AnalyticsPage } from './pages/AnalyticsPage';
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
  ai_provider: 'gemini',
  preferred_model: 'gemini-3.8-flash',
  ai_routing_mode: 'auto',
  ai_auto_fallback: true,
  ai_fallback_models: [
    'gemini-3.6-flash',
    'gemini-3.5-flash-lite',
    'gemini-2.5-flash',
    'gemini-3.1-flash-lite',
  ],
  max_output_tokens: 2048,
  temperature: 0.7,
  timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
  animation_intensity: 'standard',
  reduced_motion: false,
  skip_startup_animation: false,
  startup_voice_enabled: false,
  ambient_particles: true,
  voice_enabled: true,
  voice_language: 'en-US',
  voice_id: 'en-US-AriaNeural',
  voice_speed: 1.0,
  voice_volume: 0.9,
  voice_muted: false,
  voice_auto_speak: true,
  voice_continuous_mode: false,
  voice_wake_word_enabled: false,
  voice_cloud_processing_enabled: true,
  voice_silence_timeout_ms: 1800,
  memory_enabled: true,
  memory_retention_days: 365,
};

function NovaAppContent() {
  const firebaseClientEnabled = isFirebaseClientConfigured();
  const [firebaseUser, setFirebaseUser] = useState<FirebaseUser | null>(null);
  const [authResolved, setAuthResolved] = useState(!firebaseClientEnabled);
  const [authGateError, setAuthGateError] = useState<string | null>(null);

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
  const [defaultModel, setDefaultModel] = useState('gemini-3.6-flash');
  const [agentsData, setAgentsData] = useState<AgentsResponse | null>(null);
  const [voiceConfig, setVoiceConfig] = useState<VoiceConfigResponse | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activity, setActivity] = useState<ActivityLogItem[]>([]);

  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [pendingPrompt, setPendingPrompt] = useState<string | null>(null);
  const [chatCoreState, setChatCoreState] = useState<NovaCoreState>('standby');
  const [liveAiOverride, setLiveAiOverride] = useState<{
    status: ReadinessState;
    label: string;
  } | null>(null);
  const [emergencyStop, setEmergencyStop] = useState<{
    active: boolean;
    reason: string;
    triggered_by: string;
    triggered_at: string | null;
    cancelled_runs: number;
  } | null>(null);
  const [pendingApprovalsCount, setPendingApprovalsCount] = useState(0);
  const [handsFreeActive, setHandsFreeActive] = useState(false);
  const [lastVoiceTranscript, setLastVoiceTranscript] = useState<{
    text: string;
    provider: string;
    isExternal: boolean;
    seq: number;
  } | null>(null);

  const activeModuleRef = useRef<NavModuleId>(activeModule);
  useEffect(() => {
    activeModuleRef.current = activeModule;
  }, [activeModule]);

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

  const refreshGovernance = useCallback(async () => {
    try {
      const [stopRes, appRes] = await Promise.all([
        novaApi.getEmergencyStop().catch(() => null),
        novaApi.listApprovals().catch(() => null),
      ]);
      if (stopRes) setEmergencyStop(stopRes);
      if (appRes) setPendingApprovalsCount(appRes.pending_count);
    } catch {
      // Handled by global readiness state
    }
  }, []);

  const loadBootstrap = useCallback(async () => {
    setReadinessLoading(true);
    setReadinessError(null);
    try {
      const [
        readinessRes,
        prefsRes,
        modelsRes,
        agentsRes,
        convsRes,
        actRes,
        voiceRes,
        stopRes,
        approvalsRes,
      ] = await Promise.all([
        novaApi.getReadiness(),
        novaApi.getPreferences(),
        novaApi.getModels(),
        novaApi.getAgents(),
        novaApi.listConversations(),
        novaApi.getActivity(60),
        novaApi.getVoiceConfig().catch(() => null),
        novaApi.getEmergencyStop().catch(() => null),
        novaApi.listApprovals().catch(() => null),
      ]);
      setReadiness(readinessRes);
      const browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      const mergedPrefs: UserPreferences = {
        ...DEFAULT_PREFERENCES,
        ...prefsRes,
        timezone:
          prefsRes.timezone && prefsRes.timezone !== 'UTC'
            ? prefsRes.timezone
            : browserTz || prefsRes.timezone || 'UTC',
      };
      setPreferences(mergedPrefs);
      if (browserTz && browserTz !== 'UTC' && prefsRes.timezone === 'UTC') {
        void novaApi.savePreferences(mergedPrefs).catch(() => {});
      }
      if (prefsRes.skip_startup_animation) {
        setShowStartup(false);
      }
      setModels(modelsRes.models);
      setDefaultModel(modelsRes.default_model);
      setAgentsData(agentsRes);
      setConversations(convsRes);
      setActivity(actRes.items);
      if (voiceRes) setVoiceConfig(voiceRes);
      if (stopRes) setEmergencyStop(stopRes);
      if (approvalsRes) setPendingApprovalsCount(approvalsRes.pending_count);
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
    if (!firebaseClientEnabled) {
      setApiTokenProvider(null);
      setAuthResolved(true);
      return;
    }
    setApiTokenProvider(getFreshFirebaseIdToken);
    const unsub = subscribeFirebaseAuth((fbUser) => {
      setFirebaseUser(fbUser);
      setAuthResolved(true);
      if (fbUser) setAuthGateError(null);
    });
    return () => unsub();
  }, [firebaseClientEnabled]);

  useEffect(() => {
    if (!authResolved) return;
    if (firebaseClientEnabled && !firebaseUser) return;
    void loadBootstrap();
  }, [authResolved, firebaseClientEnabled, firebaseUser, loadBootstrap]);

  const handleSavePreferences = useCallback(
    async (next: UserPreferences) => {
      const saved = await novaApi.savePreferences(next);
      setPreferences({ ...DEFAULT_PREFERENCES, ...saved });
      const [newReadiness, newVoice] = await Promise.all([
        novaApi.getReadiness().catch(() => null),
        novaApi.getVoiceConfig().catch(() => null),
      ]);
      if (newReadiness) setReadiness(newReadiness);
      if (newVoice) setVoiceConfig(newVoice);
      await refreshActivity();
    },
    [refreshActivity],
  );

  const handleVoiceTranscript = useCallback(
    (transcript: string, meta: { provider: string; isExternal: boolean }) => {
      if (activeModuleRef.current === 'voice-assistant') {
        setLastVoiceTranscript({
          text: transcript,
          provider: meta.provider,
          isExternal: meta.isExternal,
          seq: Date.now(),
        });
      } else {
        setPendingPrompt(transcript);
        setActiveModule('ai-chat');
      }
    },
    [],
  );

  const handleDisableWakeWord = useCallback(() => {
    if (preferences.voice_wake_word_enabled) {
      void handleSavePreferences({ ...preferences, voice_wake_word_enabled: false });
    }
  }, [handleSavePreferences, preferences]);

  const backendOnline = Boolean(readiness && !readinessError);
  const aiConfigured = Boolean(readiness?.ai_configured);

  const effectiveAiStatus: ReadinessState = !backendOnline
    ? 'backend_offline'
    : liveAiOverride
      ? liveAiOverride.status
      : readiness?.ai_status || (aiConfigured ? 'ai_configured' : 'unconfigured');

  const effectiveAiLabel = !backendOnline
    ? 'Backend Offline'
    : liveAiOverride
      ? liveAiOverride.label
      : readiness?.ai_status_label || (aiConfigured ? 'AI Configured' : 'Unconfigured');

  const handleAiStatusChanged = useCallback(
    (override?: { status: ReadinessState; label: string } | null) => {
      setLiveAiOverride(override ?? null);
      if (!override) {
        void Promise.all([
          novaApi.getReadiness().then((r) => setReadiness(r)).catch(() => null),
          novaApi.getModels().then((m) => setModels(m.models)).catch(() => null),
        ]);
      }
    },
    [],
  );

  const voice = useVoiceEngine({
    preferences,
    aiConfigured,
    onTranscriptReady: handleVoiceTranscript,
    onDisableWakeWord: handleDisableWakeWord,
  });

  const handleToggleHandsFree = useCallback(async () => {
    if (handsFreeActive) {
      setHandsFreeActive(false);
      voice.stopSpeaking();
      voice.killMicrophone();
      return;
    }
    setHandsFreeActive(true);
    const nextPrefs: UserPreferences = {
      ...preferences,
      voice_enabled: true,
      voice_muted: false,
      voice_auto_speak: true,
      voice_continuous_mode: true,
    };
    setPreferences(nextPrefs);
    void handleSavePreferences(nextPrefs).catch(() => {});
    await voice.speak(
      `Hello ${preferences.preferred_name}. NOVA autonomous voice mode is active. I am listening.`,
    );
    await voice.startListening();
  }, [handsFreeActive, handleSavePreferences, preferences, voice]);

  const handleClientCommand = useCallback(
    (cmd: string) => {
      if (cmd === 'stop_listening') {
        setHandsFreeActive(false);
        voice.killMicrophone();
      } else if (cmd === 'mute_voice') {
        setHandsFreeActive(false);
        voice.stopSpeaking();
        void handleSavePreferences({ ...preferences, voice_muted: true }).catch(() => {});
      }
    },
    [handleSavePreferences, preferences, voice],
  );

  const handleToggleAutoSpeak = useCallback(() => {
    const currentlySpeaking = preferences.voice_enabled && preferences.voice_auto_speak && !preferences.voice_muted;
    const next: UserPreferences = currentlySpeaking
      ? { ...preferences, voice_muted: true, voice_auto_speak: false }
      : { ...preferences, voice_enabled: true, voice_muted: false, voice_auto_speak: true };
    setPreferences(next);
    void handleSavePreferences(next).catch(() => {});
  }, [handleSavePreferences, preferences]);

  const handleEnterWithVoice = useCallback(() => {
    setShowStartup(false);
    void handleToggleHandsFree();
  }, [handleToggleHandsFree]);

  const handleQuickPrompt = (prompt: string) => {
    setActiveConversationId(null);
    setPendingPrompt(prompt);
    setActiveModule('ai-chat');
  };

  const handleOpenConversation = (id: string) => {
    setActiveConversationId(id);
    setActiveModule('ai-chat');
  };

  const effectiveCoreState: NovaCoreState = !backendOnline
    ? 'offline'
    : emergencyStop?.active
      ? 'emergency_stopped'
      : liveAiOverride?.status === 'retrying'
        ? 'retrying'
        : liveAiOverride?.status === 'fallback_active'
          ? 'fallback_active'
          : voice.stage === 'listening'
            ? 'listening'
            : voice.stage === 'transcribing'
              ? 'thinking'
              : voice.stage === 'speaking'
                ? 'speaking'
                : chatCoreState !== 'standby'
                  ? chatCoreState
                  : pendingApprovalsCount > 0 || !aiConfigured
                    ? 'awaiting_approval'
                    : 'standby';

  useEffect(() => {
    document.documentElement.dataset.theme = preferences.theme || 'dark';
  }, [preferences.theme]);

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
      id: 'phase2',
      title: 'Phase 2 Voice Engine Ready',
      detail: preferences.voice_enabled
        ? 'Push-to-talk (Alt+V), multi-language Edge TTS, silence detection, and optional wake word are available.'
        : 'Voice features are currently disabled in Settings.',
      severity: preferences.voice_enabled ? ('ready' as const) : ('offline' as const),
    },
    {
      id: 'phase1',
      title: 'Local Dev Storage Active',
      detail: 'SQLite storage is active. Firebase Authentication and Cloud Firestore arrive in Phase 3.',
      severity: 'local_dev' as const,
    },
  ];

  if (firebaseClientEnabled && !authResolved) {
    return (
      <div className="min-h-screen w-full bg-[#070B14] text-[#94A3B8] flex items-center justify-center text-sm">
        Verifying NOVA session...
      </div>
    );
  }

  if (firebaseClientEnabled && !firebaseUser) {
    return <AuthGate externalError={authGateError} />;
  }

  if (showStartup) {
    return (
      <StartupSequence
        readiness={readiness}
        loading={readinessLoading}
        error={readinessError}
        preferences={preferences}
        onRetry={() => void loadBootstrap()}
        onComplete={() => setShowStartup(false)}
        onEnterWithVoice={handleEnterWithVoice}
        onSpeak={voice.speak}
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
        aiStatus={effectiveAiStatus}
        aiStatusLabel={effectiveAiLabel}
        backendOnline={backendOnline}
      />

      <div className="flex-1 min-w-0 flex flex-col relative z-10">
        {/* Top Bar with Persistent Microphone Activity Indicator & Instant Mic-Off */}
        <header className="h-16 px-3.5 sm:px-6 border-b border-[#00D9FF]/12 bg-[#070B14]/85 backdrop-blur-md sticky top-0 z-30 flex items-center justify-between gap-2 sm:gap-3">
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

          <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
            {/* One-Click Auto-Pilot Hands-Free Voice Mode */}
            <button
              type="button"
              onClick={() => void handleToggleHandsFree()}
              aria-label={handsFreeActive ? 'Stop Hands-Free Auto-Pilot Voice' : 'Start Hands-Free Auto-Pilot Voice'}
              title="Auto-Pilot Voice: listen, execute authorised actions, speak answers aloud, and keep listening"
              data-testid="top-bar-autopilot"
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold cursor-pointer border transition-colors ${
                handsFreeActive
                  ? 'bg-[#22C55E]/20 hover:bg-[#22C55E]/30 text-[#86EFAC] border-[#22C55E]/50'
                  : 'bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border-[#00D9FF]/40'
              }`}
            >
              <Zap className={`w-3.5 h-3.5 ${handsFreeActive ? 'animate-pulse' : ''}`} />
              <span className="hidden sm:inline">
                {handsFreeActive ? 'Auto-Pilot ON' : 'Auto-Pilot'}
              </span>
            </button>

            {/* Auto-Speak Output Toggle */}
            <button
              type="button"
              onClick={handleToggleAutoSpeak}
              aria-label={
                preferences.voice_auto_speak && !preferences.voice_muted
                  ? 'Mute NOVA Auto-Speak'
                  : 'Enable NOVA Auto-Speak'
              }
              title={
                preferences.voice_auto_speak && !preferences.voice_muted
                  ? 'Auto-Speak ON — NOVA reads replies aloud automatically (click to mute)'
                  : 'Auto-Speak Muted — click to let NOVA speak replies aloud'
              }
              className={`inline-flex items-center gap-1 px-2 py-1 rounded-full text-xs font-medium cursor-pointer border ${
                preferences.voice_auto_speak && !preferences.voice_muted
                  ? 'bg-[#0D1525] text-[#67E8F9] border-[#00D9FF]/30'
                  : 'bg-[#0D1525] text-[#94A3B8] border-slate-700'
              }`}
            >
              {preferences.voice_auto_speak && !preferences.voice_muted ? (
                <Volume2 className="w-3.5 h-3.5" />
              ) : (
                <VolumeX className="w-3.5 h-3.5 text-[#F59E0B]" />
              )}
              <span className="hidden lg:inline">
                {preferences.voice_auto_speak && !preferences.voice_muted ? 'Speak ON' : 'Muted'}
              </span>
            </button>

            {/* Persistent Global Mic-Active Indicator + Immediate Mic-Off */}
            {(voice.micActive || voice.wakeWordListening) && (
              <button
                type="button"
                onClick={() => {
                  setHandsFreeActive(false);
                  voice.killMicrophone();
                }}
                aria-label="Turn microphone off immediately"
                data-testid="global-mic-off"
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#EF4444]/20 hover:bg-[#EF4444]/30 text-[#FCA5A5] border border-[#EF4444]/50 text-xs font-semibold cursor-pointer"
              >
                <span className="w-2 h-2 rounded-full bg-[#EF4444] animate-pulse" aria-hidden="true" />
                <span className="hidden sm:inline">
                  {voice.micActive ? 'Mic Active · Off' : 'Wake Word · Off'}
                </span>
                <MicOff className="w-3.5 h-3.5" />
              </button>
            )}

            {/* Instant Stop Speaking control when NOVA is talking */}
            {voice.stage === 'speaking' && (
              <button
                type="button"
                onClick={voice.stopSpeaking}
                aria-label="Stop NOVA speaking"
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#F59E0B]/20 hover:bg-[#F59E0B]/30 text-[#FDE68A] border border-[#F59E0B]/40 text-xs font-medium cursor-pointer"
              >
                <Square className="w-3 h-3 fill-current" />
                <span className="hidden sm:inline">Stop Audio</span>
              </button>
            )}

            {/* Persistent Global Emergency Stop Quick Button */}
            <button
              type="button"
              onClick={() => {
                if (emergencyStop?.active) {
                  setActiveModule('approval-centre');
                } else {
                  void novaApi
                    .activateEmergencyStop('Top-bar quick Emergency Stop')
                    .then(() => Promise.all([refreshGovernance(), refreshActivity()]));
                }
              }}
              aria-label={emergencyStop?.active ? 'Emergency Stop Active — Open Approval Centre' : 'Activate Global Emergency Stop'}
              title={emergencyStop?.active ? 'Emergency Stop ACTIVE' : 'Emergency Stop: halt workflows & tools immediately'}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold cursor-pointer border ${
                emergencyStop?.active
                  ? 'bg-[#EF4444] text-white border-[#EF4444] animate-pulse'
                  : 'bg-[#EF4444]/10 hover:bg-[#EF4444]/25 text-[#FCA5A5] border-[#EF4444]/35'
              }`}
            >
              <OctagonAlert className="w-3.5 h-3.5" />
              <span className="hidden xl:inline">
                {emergencyStop?.active ? 'STOP ACTIVE' : 'Emergency Stop'}
              </span>
            </button>

            <div className="hidden md:block">
              <StatusBadge status={effectiveAiStatus} label={effectiveAiLabel} />
            </div>

            {activeModule !== 'ai-chat' && (
              <button
                type="button"
                onClick={() => setActiveModule('ai-chat')}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-medium cursor-pointer"
              >
                <MessageSquare className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Chat</span>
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

            {firebaseClientEnabled && firebaseUser && (
              <button
                type="button"
                onClick={() => void signOutFirebase()}
                aria-label="Sign out"
                title={`Sign out (${firebaseUser.email || 'Authenticated'})`}
                className="p-2 rounded-lg text-[#94A3B8] hover:text-[#EF4444] hover:bg-[#111C2E] cursor-pointer"
              >
                <LogOut className="w-4 h-4" />
              </button>
            )}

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

        {/* Main View (extra bottom padding on mobile for touch bottom nav) */}
        <main className="flex-1 p-3.5 sm:p-6 pb-20 md:pb-6 min-w-0">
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
              audioLevels={voice.audioLevels}
              micActive={voice.micActive}
              handsFreeActive={handsFreeActive}
              onToggleVoice={() =>
                voice.micActive ? voice.stopListening() : void voice.startListening()
              }
              onToggleHandsFree={handleToggleHandsFree}
              onSpeak={voice.speak}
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
              onAiStatusChanged={handleAiStatusChanged}
              onCoreStateChange={setChatCoreState}
              micActive={voice.micActive}
              interimTranscript={voice.interimTranscript}
              handsFreeActive={handsFreeActive}
              onStartVoice={voice.startListening}
              onStopVoice={voice.stopListening}
              onSpeakText={voice.speak}
              onNavigate={setActiveModule}
              onClientCommand={handleClientCommand}
              onGovernanceChanged={() => void refreshGovernance()}
            />
          )}

          {activeModule === 'voice-assistant' && (
            <VoiceAssistantPage
              preferences={preferences}
              voiceConfig={voiceConfig}
              aiConfigured={aiConfigured}
              voiceStage={voice.stage}
              interimTranscript={voice.interimTranscript}
              audioLevels={voice.audioLevels}
              micActive={voice.micActive}
              wakeWordListening={voice.wakeWordListening}
              micError={voice.micError}
              activeTtsProvider={voice.activeTtsProvider}
              activeSttProvider={voice.activeSttProvider}
              browserSttSupported={voice.browserSttSupported}
              onStartListening={voice.startListening}
              onStopListening={voice.stopListening}
              onSpeak={voice.speak}
              onStopSpeaking={voice.stopSpeaking}
              onKillMicrophone={() => {
                setHandsFreeActive(false);
                voice.killMicrophone();
              }}
              onClearMicError={voice.clearMicError}
              onSavePreferences={handleSavePreferences}
              onConversationsChanged={refreshConversations}
              onActivityChanged={refreshActivity}
              onNavigate={setActiveModule}
              onClientCommand={handleClientCommand}
              onGovernanceChanged={() => void refreshGovernance()}
              handsFreeActive={handsFreeActive}
              onToggleHandsFree={handleToggleHandsFree}
              lastVoiceTranscript={lastVoiceTranscript}
            />
          )}

          {activeModule === 'memory' && (
            <MemoryPage
              preferences={preferences}
              onSavePreferences={handleSavePreferences}
              onConversationsCleared={async () => {
                setActiveConversationId(null);
                await refreshConversations();
              }}
              onActivityChanged={refreshActivity}
            />
          )}

          {activeModule === 'my-day' && <MyDayPage onNavigate={setActiveModule} />}
          {activeModule === 'tasks-reminders' && <TasksPage timezone={preferences.timezone} />}
          {activeModule === 'calendar' && <OfficePage mode="calendar" />}
          {activeModule === 'email' && <OfficePage mode="email" />}
          {activeModule === 'documents' && <DocumentsPage />}
          {activeModule === 'vision' && <VisionPage onActivityChanged={refreshActivity} />}
          {activeModule === 'research' && <ResearchPage onAskNova={handleQuickPrompt} />}
          {activeModule === 'cybersecurity' && <CybersecurityPage />}
          {activeModule === 'learning' && <LearningPage />}
          {activeModule === 'lifestyle' && <LifestylePage />}

          {activeModule === 'system-monitor' && (
            <SystemMonitorPage onActivityChanged={refreshActivity} />
          )}

          {activeModule === 'automations' && (
            <AutomationsPage
              timezone={preferences.timezone}
              emergencyStopped={Boolean(emergencyStop?.active)}
              onGovernanceChanged={() => {
                void refreshGovernance();
                void refreshActivity();
              }}
            />
          )}

          {activeModule === 'connected-devices' && (
            <ConnectedDevicesPage onActivityChanged={refreshActivity} />
          )}

          {activeModule === 'mobile-access' && <MobileAccessPage onNavigate={setActiveModule} />}

          {activeModule === 'approval-centre' && (
            <ApprovalCentrePage
              emergencyStop={emergencyStop}
              onEmergencyStopChanged={() => {
                void refreshGovernance();
                void refreshActivity();
              }}
            />
          )}

          {activeModule === 'analytics' && <AnalyticsPage />}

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
              voiceConfig={voiceConfig}
              onSave={handleSavePreferences}
              onReplayStartup={() => setShowStartup(true)}
              onRefreshSystem={loadBootstrap}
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

        {/* Mobile-Friendly Bottom Navigation (Section 39: Home, Chat, Voice, Auto, Devices, Tasks, Settings) */}
        <nav
          aria-label="Mobile quick navigation"
          className="md:hidden fixed bottom-0 inset-x-0 z-30 bg-[#0D1525]/95 backdrop-blur-md border-t border-[#00D9FF]/20 px-1 py-1.5 grid grid-cols-7 gap-0.5"
        >
          {(
            [
              ['command-centre', 'Home', LayoutDashboard],
              ['ai-chat', 'Chat', MessageSquare],
              ['voice-assistant', 'Voice', Mic],
              ['automations', 'Auto', Workflow],
              ['connected-devices', 'Devices', Smartphone],
              ['tasks-reminders', 'Tasks', CheckSquare],
              ['settings', 'Settings', Settings],
            ] as const
          ).map(([id, label, Icon]) => {
            const isActive = activeModule === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setActiveModule(id)}
                className={`flex flex-col items-center justify-center py-1 rounded-lg text-[10px] cursor-pointer ${
                  isActive ? 'text-[#00D9FF] bg-[#00D9FF]/12 font-semibold' : 'text-[#94A3B8]'
                }`}
              >
                <Icon className="w-4 h-4 mb-0.5" />
                <span className="truncate">{label}</span>
              </button>
            );
          })}
        </nav>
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
