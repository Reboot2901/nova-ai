import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  Activity,
  Check,
  Cpu,
  RefreshCw,
  RotateCcw,
  Save,
  Settings as SettingsIcon,
  Zap,
} from 'lucide-react';
import { novaApi } from '../services/api';
import type {
  AIDiagnosticsResponse,
  AITestConnectionResponse,
  ModelCatalogItem,
  RoutingMode,
  SystemReadinessResponse,
  UserPreferences,
  VoiceConfigResponse,
} from '../types/nova';
import { StatusBadge } from '../components/common/StatusBadge';

interface SettingsPageProps {
  preferences: UserPreferences;
  models: ModelCatalogItem[];
  readiness: SystemReadinessResponse | null;
  voiceConfig: VoiceConfigResponse | null;
  onSave: (next: UserPreferences) => Promise<void>;
  onReplayStartup: () => void;
  onRefreshSystem?: () => Promise<void>;
}

export function SettingsPage({
  preferences,
  models,
  readiness,
  voiceConfig,
  onSave,
  onReplayStartup,
  onRefreshSystem,
}: SettingsPageProps) {
  const [draft, setDraft] = useState<UserPreferences>(preferences);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [localAi, setLocalAi] = useState<{
    available: boolean;
    status_label: string;
    base_url: string;
    models: string[];
    hardware_note: string;
  } | null>(null);
  const [localModel, setLocalModel] = useState('llama3.2');
  const [localPrompt, setLocalPrompt] = useState('');
  const [localReply, setLocalReply] = useState<string | null>(null);
  const [localBusy, setLocalBusy] = useState(false);

  const [diagnostics, setDiagnostics] = useState<AIDiagnosticsResponse | null>(null);
  const [diagLoading, setDiagLoading] = useState(false);
  const [testingConnection, setTestingConnection] = useState(false);
  const [testResult, setTestResult] = useState<AITestConnectionResponse | null>(null);

  const loadDiagnostics = useCallback(async (refreshModels = false) => {
    setDiagLoading(true);
    try {
      if (refreshModels) {
        await novaApi.getModels(true).catch(() => null);
      }
      const res = await novaApi.getAiDiagnostics();
      setDiagnostics(res);
    } catch {
      setDiagnostics(null);
    } finally {
      setDiagLoading(false);
    }
  }, []);

  useEffect(() => {
    setDraft(preferences);
  }, [preferences]);

  useEffect(() => {
    void loadDiagnostics(false);
    void novaApi
      .getLocalAiStatus()
      .then((res) => {
        setLocalAi(res);
        if (res.models.length > 0) setLocalModel(res.models[0]);
      })
      .catch(() => setLocalAi(null));
  }, [loadDiagnostics]);

  const handleTestConnection = async (allowFallback: boolean) => {
    setTestingConnection(true);
    setTestResult(null);
    try {
      const res = await novaApi.testAiConnection({
        model: draft.preferred_model,
        allow_fallback: allowFallback,
      });
      setTestResult(res);
      await loadDiagnostics(false);
      await onRefreshSystem?.();
    } catch (err) {
      setTestResult({
        ok: false,
        ai_status: 'provider_unavailable',
        ai_status_label: 'Provider Unavailable',
        requested_model: draft.preferred_model,
        model_used: null,
        fallback_used: false,
        latency_ms: 0,
        error_code: 'CONNECTION_TEST_FAILED',
        message: err instanceof Error ? err.message : 'Unable to execute connection test.',
      });
    } finally {
      setTestingConnection(false);
    }
  };

  const toggleFallbackModel = (modelId: string) => {
    const current = draft.ai_fallback_models || [];
    const next = current.includes(modelId)
      ? current.filter((id) => id !== modelId)
      : [...current, modelId];
    setDraft({ ...draft, ai_fallback_models: next });
  };

  const handleTestLocalAi = async () => {
    if (!localPrompt.trim()) return;
    setLocalBusy(true);
    setLocalReply(null);
    try {
      const res = await novaApi.chatLocalAi(localPrompt.trim(), localModel);
      setLocalReply(`[Local · ${res.model} · ${res.latency_ms} ms]\n${res.reply}`);
    } catch (err) {
      setLocalReply(err instanceof Error ? err.message : 'Local Ollama call failed.');
    } finally {
      setLocalBusy(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSavedNotice(false);
    try {
      await onSave(draft);
      setSavedNotice(true);
      window.setTimeout(() => setSavedNotice(false), 2400);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save preferences.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-6 max-w-4xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
            <SettingsIcon className="w-6 h-6 text-[#00D9FF]" />
            NOVA Settings
          </h1>
          <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
            Personalise NOVA Core identity, Gemini model preferences, and visual motion settings.
          </p>
        </div>

        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] disabled:opacity-50 text-[#070B14] font-semibold text-xs sm:text-sm cursor-pointer self-start sm:self-auto"
        >
          {savedNotice ? <Check className="w-4 h-4" /> : <Save className="w-4 h-4" />}
          {saving ? 'Saving...' : savedNotice ? 'Saved' : 'Save Preferences'}
        </button>
      </div>

      {error && (
        <div role="alert" className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3.5 text-xs text-[#FCA5A5]">
          {error}
        </div>
      )}

      {/* General & Personality */}
      <section className="nova-glass rounded-2xl p-5 space-y-4">
        <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider">
          General &amp; Personality
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="pref-name" className="block text-xs text-[#94A3B8] mb-1.5">
              Preferred Name
            </label>
            <input
              id="pref-name"
              type="text"
              maxLength={60}
              value={draft.preferred_name}
              onChange={(e) => setDraft({ ...draft, preferred_name: e.target.value })}
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            />
          </div>

          <div>
            <label htmlFor="pref-tz" className="block text-xs text-[#94A3B8] mb-1.5">
              Local Time Zone
            </label>
            <input
              id="pref-tz"
              type="text"
              value={draft.timezone}
              onChange={(e) => setDraft({ ...draft, timezone: e.target.value })}
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            />
          </div>

          <div>
            <label htmlFor="pref-greeting" className="block text-xs text-[#94A3B8] mb-1.5">
              Greeting Style
            </label>
            <select
              id="pref-greeting"
              value={draft.greeting_style}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  greeting_style: e.target.value as UserPreferences['greeting_style'],
                })
              }
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            >
              <option value="professional">Professional</option>
              <option value="warm">Warm</option>
              <option value="minimal">Minimal</option>
            </select>
          </div>

          <div>
            <label htmlFor="pref-tone" className="block text-xs text-[#94A3B8] mb-1.5">
              Communication Tone
            </label>
            <select
              id="pref-tone"
              value={draft.tone}
              onChange={(e) =>
                setDraft({ ...draft, tone: e.target.value as UserPreferences['tone'] })
              }
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            >
              <option value="formal">Formal</option>
              <option value="balanced">Balanced</option>
              <option value="casual">Casual</option>
            </select>
          </div>
          <div>
            <label htmlFor="pref-theme" className="block text-xs text-[#94A3B8] mb-1.5">
              Interface Theme
            </label>
            <select
              id="pref-theme"
              value={draft.theme || 'dark'}
              onChange={(e) =>
                setDraft({ ...draft, theme: e.target.value as 'dark' | 'light' })
              }
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            >
              <option value="dark">Futuristic Dark (Default)</option>
              <option value="light">Light Theme (Optional)</option>
            </select>
          </div>
        </div>
      </section>

      {/* AI Provider & Model Routing */}
      <section className="nova-glass rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider">
            AI Intelligence &amp; Model Router ({draft.ai_provider === 'ollama' ? 'Ollama Local' : 'Gemini Cloud'})
          </h2>
          <StatusBadge
            status={
              diagnostics?.ai_status ||
              readiness?.ai_status ||
              (readiness?.ai_configured ? 'ai_configured' : 'unconfigured')
            }
            label={
              diagnostics?.ai_status_label ||
              readiness?.ai_status_label ||
              (readiness?.ai_configured ? 'AI Configured' : 'Unconfigured')
            }
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="sm:col-span-2">
            <label htmlFor="pref-provider" className="block text-xs text-[#94A3B8] mb-1.5">
              Active AI Provider
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {(
                [
                  {
                    id: 'ollama' as const,
                    title: 'Ollama (Local On-Device)',
                    desc: 'Runs locally on your PC (zero API quotas, full privacy, works offline).',
                  },
                  {
                    id: 'gemini' as const,
                    title: 'Google Gemini (Cloud)',
                    desc: 'Cloud API with dynamic discovery, retries, and fallback routing.',
                  },
                ]
              ).map((opt) => {
                const selected = (draft.ai_provider || 'gemini') === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => {
                      const matchingModels = models.filter((m) => m.provider === opt.id);
                      const bestModel =
                        matchingModels.find((m) => m.recommended)?.id ||
                        matchingModels[0]?.id ||
                        (opt.id === 'ollama' ? 'gemma3:4b' : 'gemini-3.6-flash');
                      setDraft({
                        ...draft,
                        ai_provider: opt.id,
                        ai_routing_mode: opt.id === 'ollama' ? 'local' : 'auto',
                        preferred_model: bestModel,
                      });
                    }}
                    className={`text-left rounded-xl p-3.5 border transition-colors cursor-pointer ${
                      selected
                        ? 'bg-[#00D9FF]/15 border-[#00D9FF]/50 text-[#E6F1FF]'
                        : 'bg-[#070B14]/70 border-slate-800 hover:border-slate-600 text-[#94A3B8]'
                    }`}
                  >
                    <div className="text-xs font-semibold text-[#E6F1FF] flex items-center justify-between">
                      <span>{opt.title}</span>
                      {selected && (
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#00D9FF]/20 text-[#67E8F9]">
                          Active
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-[#94A3B8] mt-1 leading-relaxed">{opt.desc}</p>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label htmlFor="pref-model" className="block text-xs text-[#94A3B8] mb-1.5">
              Preferred Primary Model
            </label>
            <select
              id="pref-model"
              value={draft.preferred_model}
              onChange={(e) => {
                const chosen = models.find((m) => m.id === e.target.value);
                setDraft({
                  ...draft,
                  preferred_model: e.target.value,
                  ai_provider: chosen?.provider === 'ollama' ? 'ollama' : draft.ai_provider,
                  ai_routing_mode:
                    chosen?.provider === 'ollama' ? 'local' : draft.ai_routing_mode,
                });
              }}
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            >
              {models.map((m) => (
                <option
                  key={m.id}
                  value={m.id}
                  disabled={m.availability_status === 'unavailable'}
                >
                  {m.label} ({m.tier})
                  {m.availability_status === 'operational'
                    ? ' · Live'
                    : m.availability_status === 'degraded'
                      ? ' · Degraded'
                      : m.availability_status === 'rate_limited'
                        ? ' · Quota Limit'
                        : m.availability_status === 'unavailable'
                          ? ' · Unavailable'
                          : ''}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="pref-routing-mode" className="block text-xs text-[#94A3B8] mb-1.5">
              Intelligent Routing Mode
            </label>
            <select
              id="pref-routing-mode"
              value={draft.ai_routing_mode}
              onChange={(e) =>
                setDraft({ ...draft, ai_routing_mode: e.target.value as RoutingMode })
              }
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            >
              <option value="auto">Auto (Best Operational Authorised Model)</option>
              <option value="fast">Fast (Lowest Latency Flash-Lite)</option>
              <option value="balanced">Balanced (Flash Daily Driver)</option>
              <option value="advanced">Advanced Reasoning</option>
              <option value="local">Local Intelligence (Ollama)</option>
              <option value="manual">Manual (Selected Model Only)</option>
            </select>
          </div>

          <label className="sm:col-span-2 flex items-start justify-between gap-3 rounded-xl bg-[#070B14]/70 border border-slate-800 p-3.5 cursor-pointer">
            <div>
              <div className="text-xs font-medium text-[#E6F1FF]">
                Automatic Authorised Fallback
              </div>
              <div className="text-[11px] text-[#94A3B8] mt-0.5">
                Automatically switch to the next operational authorised Gemini model when the
                primary model hits a temporary 503 overload or 504 timeout. Never enables billing
                or switches to unconfigured external providers.
              </div>
            </div>
            <input
              type="checkbox"
              checked={draft.ai_auto_fallback}
              onChange={(e) => setDraft({ ...draft, ai_auto_fallback: e.target.checked })}
              className="accent-[#00D9FF] mt-0.5"
            />
          </label>

          <div className="sm:col-span-2 space-y-2">
            <div className="text-xs text-[#94A3B8]">Configured Fallback Models (Authorised Only)</div>
            <div className="flex flex-wrap gap-2">
              {models
                .filter((m) => m.availability_status !== 'unavailable')
                .slice(0, 8)
                .map((m) => {
                  const active = (draft.ai_fallback_models || []).includes(m.id);
                  return (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => toggleFallbackModel(m.id)}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-mono border cursor-pointer transition-colors ${
                        active
                          ? 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/45'
                          : 'bg-[#070B14] text-[#94A3B8] border-slate-800 hover:text-[#E6F1FF]'
                      }`}
                    >
                      {active ? '✓ ' : '+ '}
                      {m.id}
                    </button>
                  );
                })}
            </div>
          </div>

          <div>
            <label htmlFor="pref-length" className="block text-xs text-[#94A3B8] mb-1.5">
              Response Length
            </label>
            <select
              id="pref-length"
              value={draft.response_length}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  response_length: e.target.value as UserPreferences['response_length'],
                })
              }
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            >
              <option value="concise">Concise (Default)</option>
              <option value="balanced">Balanced</option>
              <option value="detailed">Detailed</option>
            </select>
          </div>

          <div>
            <label htmlFor="pref-tokens" className="block text-xs text-[#94A3B8] mb-1.5">
              Max Output Tokens ({draft.max_output_tokens})
            </label>
            <input
              id="pref-tokens"
              type="range"
              min={512}
              max={4096}
              step={256}
              value={draft.max_output_tokens}
              onChange={(e) => setDraft({ ...draft, max_output_tokens: Number(e.target.value) })}
              className="w-full accent-[#00D9FF]"
            />
          </div>

          <div>
            <label htmlFor="pref-temp" className="block text-xs text-[#94A3B8] mb-1.5">
              Creativity / Temperature ({draft.temperature.toFixed(1)})
            </label>
            <input
              id="pref-temp"
              type="range"
              min={0}
              max={1.2}
              step={0.1}
              value={draft.temperature}
              onChange={(e) => setDraft({ ...draft, temperature: Number(e.target.value) })}
              className="w-full accent-[#00D9FF]"
            />
          </div>
        </div>
      </section>

      {/* Voice & Audio Privacy (Phase 2) */}
      <section className="nova-glass rounded-2xl p-5 space-y-4">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider">
            Voice &amp; Audio Privacy (Phase 2)
          </h2>
          <StatusBadge
            status={draft.voice_enabled ? 'ready' : 'offline'}
            label={draft.voice_enabled ? 'Enabled' : 'Disabled'}
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="pref-voice-lang" className="block text-xs text-[#94A3B8] mb-1.5">
              Preferred Spoken Language
            </label>
            <select
              id="pref-voice-lang"
              value={draft.voice_language}
              onChange={(e) => {
                const lang = e.target.value;
                const match = voiceConfig?.voices.find((v) => v.language === lang);
                setDraft({
                  ...draft,
                  voice_language: lang,
                  voice_id: match ? match.id : draft.voice_id,
                });
              }}
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            >
              {(voiceConfig?.languages ?? []).map((lang) => (
                <option key={lang.code} value={lang.code}>
                  {lang.label} ({lang.native_label})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="pref-voice-id" className="block text-xs text-[#94A3B8] mb-1.5">
              Voice Profile
            </label>
            <select
              id="pref-voice-id"
              value={draft.voice_id}
              onChange={(e) => setDraft({ ...draft, voice_id: e.target.value })}
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            >
              {(voiceConfig?.voices ?? []).map((v) => (
                <option key={v.id} value={v.id}>
                  {v.label} ({v.language})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="pref-voice-speed" className="block text-xs text-[#94A3B8] mb-1.5">
              Speaking Speed ({draft.voice_speed.toFixed(1)}x)
            </label>
            <input
              id="pref-voice-speed"
              type="range"
              min={0.6}
              max={1.8}
              step={0.1}
              value={draft.voice_speed}
              onChange={(e) => setDraft({ ...draft, voice_speed: Number(e.target.value) })}
              className="w-full accent-[#00D9FF]"
            />
          </div>

          <div>
            <label htmlFor="pref-voice-vol" className="block text-xs text-[#94A3B8] mb-1.5">
              Voice Volume ({Math.round(draft.voice_volume * 100)}%)
            </label>
            <input
              id="pref-voice-vol"
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={draft.voice_volume}
              onChange={(e) => setDraft({ ...draft, voice_volume: Number(e.target.value) })}
              className="w-full accent-[#00D9FF]"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
          {[
            {
              key: 'voice_enabled' as const,
              label: 'Enable Voice Features',
              desc: 'Turn off to disable all microphone and voice playback controls.',
            },
            {
              key: 'voice_cloud_processing_enabled' as const,
              label: 'Cloud Speech Processing (Edge TTS + Gemini STT)',
              desc: 'Disable to keep STT & TTS strictly inside local browser APIs.',
            },
            {
              key: 'voice_auto_speak' as const,
              label: 'Auto-Speak Voice Console Replies',
              desc: 'Speak NOVA responses aloud automatically in Voice Console.',
            },
            {
              key: 'voice_muted' as const,
              label: 'Mute Voice Output',
              desc: 'Silence spoken audio while keeping transcription available.',
            },
          ].map((toggle) => (
            <label
              key={toggle.key}
              className="flex items-start justify-between gap-3 rounded-xl bg-[#070B14]/70 border border-slate-800 p-3.5 cursor-pointer"
            >
              <div>
                <div className="text-xs font-medium text-[#E6F1FF]">{toggle.label}</div>
                <div className="text-[11px] text-[#94A3B8] mt-0.5">{toggle.desc}</div>
              </div>
              <input
                type="checkbox"
                checked={draft[toggle.key]}
                onChange={(e) => setDraft({ ...draft, [toggle.key]: e.target.checked })}
                className="accent-[#00D9FF] mt-0.5"
              />
            </label>
          ))}
        </div>
      </section>

      {/* Visual Core & Startup */}
      <section className="nova-glass rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider">
            Intelligence Core &amp; Motion
          </h2>
          <button
            type="button"
            onClick={onReplayStartup}
            className="inline-flex items-center gap-1.5 text-xs text-[#38BDF8] hover:text-[#67E8F9] px-3 py-1 rounded-lg border border-slate-700 cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Replay Startup Sequence
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="pref-anim" className="block text-xs text-[#94A3B8] mb-1.5">
              Core Animation Intensity
            </label>
            <select
              id="pref-anim"
              value={draft.animation_intensity}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  animation_intensity: e.target.value as UserPreferences['animation_intensity'],
                })
              }
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
            >
              <option value="off">Off</option>
              <option value="subtle">Subtle</option>
              <option value="standard">Standard</option>
              <option value="enhanced">Enhanced</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
          {[
            {
              key: 'reduced_motion' as const,
              label: 'Reduced Motion Mode',
              desc: 'Minimises rings, transitions, and ambient motion.',
            },
            {
              key: 'ambient_particles' as const,
              label: 'Ambient Background Particles',
              desc: 'Subtle cyan starfield canvas behind cards.',
            },
            {
              key: 'skip_startup_animation' as const,
              label: 'Skip Startup Sequence',
              desc: 'Boot directly into the Command Centre.',
            },
            {
              key: 'startup_voice_enabled' as const,
              label: 'Startup Voice Greeting',
              desc: 'Use browser speech synthesis after readiness check.',
            },
          ].map((toggle) => (
            <label
              key={toggle.key}
              className="flex items-start justify-between gap-3 rounded-xl bg-[#070B14]/70 border border-slate-800 p-3.5 cursor-pointer"
            >
              <div>
                <div className="text-xs font-medium text-[#E6F1FF]">{toggle.label}</div>
                <div className="text-[11px] text-[#94A3B8] mt-0.5">{toggle.desc}</div>
              </div>
              <input
                type="checkbox"
                checked={draft[toggle.key]}
                onChange={(e) => setDraft({ ...draft, [toggle.key]: e.target.checked })}
                className="accent-[#00D9FF] mt-0.5"
              />
            </label>
          ))}
        </div>
      </section>
      {/* AI Diagnostics Dashboard (Section 8) */}
      <section className="nova-glass rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider flex items-center gap-2">
            <Activity className="w-4 h-4" />
            AI Diagnostics &amp; Live Verification
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={diagLoading}
              onClick={() => void loadDiagnostics(true).then(() => onRefreshSystem?.())}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-[#E6F1FF] cursor-pointer disabled:opacity-45"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${diagLoading ? 'animate-spin' : ''}`} />
              Refresh Models
            </button>
            <button
              type="button"
              disabled={testingConnection}
              onClick={() => void handleTestConnection(false)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#00D9FF] hover:bg-[#38BDF8] text-[#070B14] text-xs font-semibold cursor-pointer disabled:opacity-45"
            >
              <Zap className="w-3.5 h-3.5" />
              {testingConnection ? 'Testing...' : 'Test AI Connection'}
            </button>
            <button
              type="button"
              disabled={testingConnection}
              onClick={() => void handleTestConnection(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-medium cursor-pointer disabled:opacity-45"
            >
              Test with Fallback
            </button>
          </div>
        </div>

        {testResult && (
          <div
            role="status"
            className={`rounded-xl border p-3.5 text-xs space-y-1 ${
              testResult.ok
                ? 'bg-[#22C55E]/10 border-[#22C55E]/40 text-[#86EFAC]'
                : 'bg-[#EF4444]/10 border-[#EF4444]/40 text-[#FCA5A5]'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 font-semibold">
              <span>{testResult.message}</span>
              <StatusBadge status={testResult.ai_status} label={testResult.ai_status_label} />
            </div>
            <div className="font-mono text-[11px] opacity-90">
              Requested: {testResult.requested_model} · Actual Used:{' '}
              {testResult.model_used || 'None'} · Latency: {testResult.latency_ms} ms
              {testResult.error_code ? ` · Error: ${testResult.error_code}` : ''}
            </div>
          </div>
        )}

        {diagnostics && (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
              {[
                ['Configured Provider', diagnostics.configured_provider],
                ['Backend Connection', diagnostics.backend_connected ? 'Online' : 'Offline'],
                ['API Configuration', diagnostics.api_configured ? 'Configured' : 'Unconfigured'],
                ['Provider Availability', diagnostics.provider_availability],
                ['Selected Model', diagnostics.selected_model],
                ['Actual Model Last Used', diagnostics.actual_model_last_used || 'Not yet verified'],
                [
                  'Last Successful Request',
                  diagnostics.last_successful_request
                    ? new Date(diagnostics.last_successful_request).toLocaleString()
                    : 'None yet',
                ],
                [
                  'Last Failed Request',
                  diagnostics.last_failed_request
                    ? new Date(diagnostics.last_failed_request).toLocaleString()
                    : 'None',
                ],
                [
                  'Response Latency',
                  diagnostics.response_latency_ms !== null
                    ? `${diagnostics.response_latency_ms} ms`
                    : 'N/A',
                ],
                ['Recent Error Code', diagnostics.recent_error_code || 'None'],
                [
                  'Retries / Fallbacks',
                  `${diagnostics.retry_count} retries · ${diagnostics.fallback_count} fallbacks`,
                ],
                [
                  'Last Token Usage',
                  diagnostics.last_token_usage?.total_tokens
                    ? `${diagnostics.last_token_usage.total_tokens} tokens`
                    : 'N/A',
                ],
              ].map(([label, value]) => (
                <div
                  key={label}
                  className="rounded-xl bg-[#070B14]/75 border border-slate-800 p-3 space-y-0.5"
                >
                  <div className="text-[10px] uppercase tracking-wider text-[#94A3B8]">{label}</div>
                  <div className="font-mono text-[11px] text-[#E6F1FF] break-words">{value}</div>
                </div>
              ))}
            </div>

            {diagnostics.providers.length > 0 && (
              <div className="space-y-2">
                <div className="text-xs font-semibold text-[#94A3B8] uppercase tracking-wider">
                  Modular AI Provider Registry
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                  {diagnostics.providers.map((p) => (
                    <div
                      key={p.id}
                      className="rounded-xl bg-[#070B14]/70 border border-slate-800 p-3 space-y-1 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[#E6F1FF]">{p.name}</span>
                        <span className="font-mono text-[10px] uppercase text-[#67E8F9]">
                          {p.availability}
                        </span>
                      </div>
                      <p className="text-[11px] text-[#94A3B8] leading-relaxed">{p.notes}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </section>

      {/* Local AI Mode (Ollama) */}
      <section className="nova-glass rounded-2xl p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider flex items-center gap-2">
            <Cpu className="w-4 h-4" />
            Local AI Mode (Ollama — On-Device)
          </h2>
          <StatusBadge
            status={localAi?.available ? 'online' : 'offline'}
            label={localAi ? `Ollama ${localAi.status_label}` : 'Ollama Offline'}
          />
        </div>
        <p className="text-xs text-[#94A3B8] leading-relaxed">
          {localAi?.hardware_note ||
            'Check local Ollama runtime availability to run private on-device models without external cloud calls.'}
        </p>
        {localAi?.available && (
          <div className="space-y-2 pt-1">
            <div className="flex flex-col sm:flex-row gap-2">
              <select
                aria-label="Local Ollama model"
                value={localModel}
                onChange={(e) => setLocalModel(e.target.value)}
                className="rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
              >
                {(localAi.models.length ? localAi.models : ['llama3.2']).map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
              <input
                type="text"
                value={localPrompt}
                onChange={(e) => setLocalPrompt(e.target.value)}
                placeholder="Test a local on-device Ollama prompt..."
                className="flex-1 rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
              />
              <button
                type="button"
                disabled={localBusy || !localPrompt.trim()}
                onClick={() => void handleTestLocalAi()}
                className="px-4 py-2 rounded-xl bg-[#00D9FF]/20 text-[#67E8F9] border border-[#00D9FF]/40 text-xs font-semibold cursor-pointer disabled:opacity-45"
              >
                {localBusy ? 'Running...' : 'Run Local'}
              </button>
            </div>
            {localReply && (
              <pre className="rounded-xl bg-[#070B14] border border-slate-800 p-3 text-xs text-[#E6F1FF] whitespace-pre-wrap">
                {localReply}
              </pre>
            )}
          </div>
        )}
      </section>
    </form>
  );
}
