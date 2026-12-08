import { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Globe,
  Mic,
  MicOff,
  Radio,
  ShieldCheck,
  Sliders,
  Square,
  Trash2,
  Volume2,
  VolumeX,
  Zap,
} from 'lucide-react';
import type {
  AutonomousActionItem,
  ConversationDetail,
  NavModuleId,
  NovaCoreState,
  UserPreferences,
  VoiceConfigResponse,
} from '../types/nova';
import type { VoiceStage } from '../hooks/useVoiceEngine';
import { NovaCore } from '../components/core/NovaCore';
import { MarkdownContent } from '../components/chat/MarkdownContent';
import { novaApi, streamChat } from '../services/api';

interface VoiceAssistantPageProps {
  preferences: UserPreferences;
  voiceConfig: VoiceConfigResponse | null;
  aiConfigured: boolean;
  voiceStage: VoiceStage;
  interimTranscript: string;
  audioLevels: number[];
  micActive: boolean;
  wakeWordListening: boolean;
  micError: string | null;
  activeTtsProvider: string | null;
  activeSttProvider: string | null;
  browserSttSupported: boolean;
  onStartListening: () => Promise<void>;
  onStopListening: () => void;
  onSpeak: (text: string) => Promise<void>;
  onStopSpeaking: () => void;
  onKillMicrophone: () => void;
  onClearMicError: () => void;
  onSavePreferences: (next: UserPreferences) => Promise<void>;
  onConversationsChanged: () => Promise<void>;
  onActivityChanged: () => Promise<void>;
  onNavigate?: (module: NavModuleId) => void;
  onClientCommand?: (command: string) => void;
  onGovernanceChanged?: () => void;
  handsFreeActive?: boolean;
  onToggleHandsFree?: () => Promise<void>;
  lastVoiceTranscript: { text: string; provider: string; isExternal: boolean; seq: number } | null;
}

const VOICE_AUTONOMOUS_PRESETS = [
  'Start my morning briefing',
  'Check my CPU, RAM, and battery',
  'Open Calculator',
  'Remind me to review ISO 27001 tomorrow',
  'Automate every day at 8am run my morning briefing',
];

export function VoiceAssistantPage({
  preferences,
  voiceConfig,
  aiConfigured,
  voiceStage,
  interimTranscript,
  audioLevels,
  micActive,
  wakeWordListening,
  micError,
  activeTtsProvider,
  activeSttProvider,
  browserSttSupported,
  onStartListening,
  onStopListening,
  onSpeak,
  onStopSpeaking,
  onKillMicrophone,
  onClearMicError,
  onSavePreferences,
  onConversationsChanged,
  onActivityChanged,
  onNavigate,
  onClientCommand,
  onGovernanceChanged,
  handsFreeActive = false,
  onToggleHandsFree,
  lastVoiceTranscript,
}: VoiceAssistantPageProps) {
  const [voiceConversation, setVoiceConversation] = useState<ConversationDetail | null>(null);
  const [thinking, setThinking] = useState(false);
  const [streamingReply, setStreamingReply] = useState('');
  const [pipelineError, setPipelineError] = useState<string | null>(null);
  const [showWakeConsent, setShowWakeConsent] = useState(false);
  const [manualText, setManualText] = useState('');
  const [executedActions, setExecutedActions] = useState<AutonomousActionItem[]>([]);

  const lastHandledSeqRef = useRef<number>(0);
  const chatAbortRef = useRef<AbortController | null>(null);
  const continuousRef = useRef(preferences.voice_continuous_mode || handsFreeActive);

  useEffect(() => {
    continuousRef.current = preferences.voice_continuous_mode || handsFreeActive;
  }, [preferences.voice_continuous_mode, handsFreeActive]);

  const sendVoiceTurn = async (spokenText: string) => {
    const trimmed = spokenText.trim();
    if (!trimmed || thinking) return;

    setPipelineError(null);
    setExecutedActions([]);
    setThinking(true);
    setStreamingReply('');

    const controller = new AbortController();
    chatAbortRef.current = controller;
    let convId = voiceConversation?.id ?? null;

    await streamChat(
      {
        conversation_id: convId,
        message: trimmed,
        model: preferences.preferred_model,
        autonomous_actions: true,
      },
      {
        onMeta: (meta) => {
          convId = meta.conversation_id;
          setVoiceConversation((prev) => {
            const existing = prev?.messages ?? [];
            return {
              id: meta.conversation_id,
              title: meta.conversation_title,
              model: meta.model,
              created_at: prev?.created_at ?? new Date().toISOString(),
              updated_at: new Date().toISOString(),
              messages: meta.user_message ? [...existing, meta.user_message] : existing,
            };
          });
        },
        onAction: (actEv) => {
          if (actEv.actions?.length) {
            setExecutedActions(actEv.actions);
          }
          if (actEv.client_command) {
            onClientCommand?.(actEv.client_command);
          }
          if (
            actEv.actions?.some(
              (a) => a.status === 'queued_approval' || a.tool === 'emergency_stop',
            )
          ) {
            onGovernanceChanged?.();
          }
        },
        onDelta: (delta) => {
          setStreamingReply((prev) => prev + delta);
        },
        onDone: async (done) => {
          setThinking(false);
          setStreamingReply('');
          chatAbortRef.current = null;
          if (done.assistant_message) {
            setVoiceConversation((prev) =>
              prev
                ? { ...prev, messages: [...prev.messages, done.assistant_message!] }
                : prev,
            );
            await Promise.all([onConversationsChanged(), onActivityChanged()]);
            if (done.navigate_to && done.navigate_to !== 'voice-assistant') {
              onNavigate?.(done.navigate_to);
            }
            const speakable = done.spoken_reply || done.assistant_message.content;
            if (
              preferences.voice_enabled &&
              preferences.voice_auto_speak &&
              !preferences.voice_muted &&
              done.client_command !== 'mute_voice'
            ) {
              await onSpeak(speakable);
              if (
                continuousRef.current &&
                preferences.voice_enabled &&
                done.client_command !== 'stop_listening'
              ) {
                void onStartListening();
              }
            }
          }
        },
        onError: async (err) => {
          setThinking(false);
          setStreamingReply('');
          chatAbortRef.current = null;
          setPipelineError(err.message);
          await onActivityChanged();
        },
      },
      controller.signal,
    );
  };

  // Trigger pipeline whenever a fresh voice transcript arrives while on Voice Assistant
  useEffect(() => {
    if (!lastVoiceTranscript || lastVoiceTranscript.seq === lastHandledSeqRef.current) return;
    lastHandledSeqRef.current = lastVoiceTranscript.seq;
    void sendVoiceTurn(lastVoiceTranscript.text);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lastVoiceTranscript]);

  const handleInterruptAll = () => {
    chatAbortRef.current?.abort();
    chatAbortRef.current = null;
    setThinking(false);
    setStreamingReply('');
    onStopSpeaking();
    onStopListening();
  };

  const handleDeleteTranscriptMessage = async (msgId: string) => {
    if (!voiceConversation) return;
    try {
      await novaApi.deleteMessage(voiceConversation.id, msgId);
      setVoiceConversation((prev) =>
        prev ? { ...prev, messages: prev.messages.filter((m) => m.id !== msgId) } : prev,
      );
      await Promise.all([onConversationsChanged(), onActivityChanged()]);
    } catch (err) {
      setPipelineError(err instanceof Error ? err.message : 'Unable to delete transcript.');
    }
  };

  const handleClearSession = async () => {
    if (!voiceConversation) return;
    try {
      await novaApi.deleteConversation(voiceConversation.id);
      setVoiceConversation(null);
      await Promise.all([onConversationsChanged(), onActivityChanged()]);
    } catch (err) {
      setPipelineError(err instanceof Error ? err.message : 'Unable to clear session.');
    }
  };

  const updatePref = (patch: Partial<UserPreferences>) => {
    void onSavePreferences({ ...preferences, ...patch });
  };

  const handleLanguageChange = (langCode: string) => {
    const matchingVoice = voiceConfig?.voices.find((v) => v.language === langCode);
    updatePref({
      voice_language: langCode,
      voice_id: matchingVoice ? matchingVoice.id : preferences.voice_id,
    });
  };

  const coreState: NovaCoreState = !preferences.voice_enabled
    ? 'offline'
    : voiceStage === 'listening'
      ? 'listening'
      : voiceStage === 'transcribing' || thinking
        ? 'thinking'
        : voiceStage === 'speaking'
          ? 'speaking'
          : micError || pipelineError
            ? 'error'
            : 'standby';

  const voicesForLanguage =
    voiceConfig?.voices.filter((v) => v.language === preferences.voice_language) ?? [];
  const selectableVoices = voicesForLanguage.length > 0 ? voicesForLanguage : (voiceConfig?.voices ?? []);

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      {/* Header + Immediate Mic-Off Control */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
            <Mic className="w-6 h-6 text-[#00D9FF]" />
            NOVA Voice Console
          </h1>
          <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
            Natural two-way voice interaction with live audio-reactive core, silence detection, and
            zero raw-audio retention.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(micActive || wakeWordListening) && (
            <button
              type="button"
              onClick={onKillMicrophone}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-[#EF4444]/20 hover:bg-[#EF4444]/30 text-[#FCA5A5] border border-[#EF4444]/50 text-xs font-semibold cursor-pointer"
            >
              <MicOff className="w-4 h-4" />
              Mic Off Immediately
            </button>
          )}

          <button
            type="button"
            onClick={() => updatePref({ voice_enabled: !preferences.voice_enabled })}
            className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border text-xs font-semibold cursor-pointer ${
              preferences.voice_enabled
                ? 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/35'
                : 'bg-slate-800 text-[#94A3B8] border-slate-700'
            }`}
          >
            {preferences.voice_enabled ? 'Voice Enabled' : 'Voice Disabled'}
          </button>
        </div>
      </div>

      {/* Main Layout: Left Voice Core + Transcripts | Right Controls & Privacy */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left: Core + Push-to-Talk + Live Transcript */}
        <section className="lg:col-span-7 space-y-5">
          <div className="nova-glass rounded-2xl p-6 flex flex-col items-center text-center space-y-5">
            {/* Live Processing & Capture Indicator */}
            <div className="w-full flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${
                  micActive
                    ? 'bg-[#EF4444]/15 text-[#FCA5A5] border-[#EF4444]/40'
                    : wakeWordListening
                      ? 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/35'
                      : 'bg-slate-800/80 text-[#94A3B8] border-slate-700'
                }`}
              >
                <span
                  className={`w-2 h-2 rounded-full ${
                    micActive
                      ? 'bg-[#EF4444] animate-pulse'
                      : wakeWordListening
                        ? 'bg-[#00D9FF] animate-pulse'
                        : 'bg-slate-500'
                  }`}
                />
                {micActive
                  ? 'Microphone Capturing'
                  : wakeWordListening
                    ? 'Local Wake Word Active ("Hey NOVA")'
                    : 'Microphone Inactive'}
              </span>

              <span className="text-[#94A3B8] font-mono">
                {preferences.voice_cloud_processing_enabled
                  ? 'Edge TTS + Gemini Audio (External · Zero Retention)'
                  : 'Browser-Only Speech (Local)'}
              </span>
            </div>

            {/* Audio-Reactive NOVA Core */}
            <NovaCore
              state={coreState}
              size="lg"
              intensity={preferences.animation_intensity}
              reducedMotion={preferences.reduced_motion}
              audioLevels={audioLevels}
              label={
                !preferences.voice_enabled
                  ? 'Voice Disabled'
                  : voiceStage === 'listening'
                    ? 'Listening'
                    : voiceStage === 'transcribing'
                      ? 'Transcribing'
                      : thinking
                        ? 'NOVA Thinking'
                        : voiceStage === 'speaking'
                          ? 'NOVA Speaking'
                          : 'Ready for Voice'
              }
              sublabel={
                activeTtsProvider ||
                activeSttProvider ||
                `${aiConfigured ? 'Autonomous Actions + Gemini' : 'Autonomous Local Actions'} · Alt+V · ${preferences.voice_language}`
              }
            />

            {/* Interim Live Transcript */}
            {(interimTranscript || streamingReply) && (
              <div className="w-full rounded-xl bg-[#070B14]/80 border border-[#00D9FF]/25 p-3.5 text-left">
                <div className="text-[10px] font-mono uppercase tracking-wider text-[#67E8F9] mb-1">
                  {interimTranscript ? 'Live Transcription' : 'NOVA Responding'}
                </div>
                <p className="text-sm text-[#E6F1FF] leading-relaxed">
                  {interimTranscript || streamingReply}
                </p>
              </div>
            )}

            {/* Errors */}
            {(micError || pipelineError) && (
              <div
                role="alert"
                className="w-full rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3.5 text-left flex items-start justify-between gap-3"
              >
                <div className="flex items-start gap-2 text-xs text-[#FCA5A5]">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{micError || pipelineError}</span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    onClearMicError();
                    setPipelineError(null);
                  }}
                  className="text-xs text-[#94A3B8] hover:text-[#E6F1FF] cursor-pointer"
                >
                  Dismiss
                </button>
              </div>
            )}

            {/* Executed Autonomous Actions */}
            {executedActions.length > 0 && (
              <div className="w-full rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/30 p-3 text-left flex flex-wrap items-center gap-2">
                <Zap className="w-4 h-4 text-[#00D9FF] shrink-0" />
                <span className="text-[11px] font-semibold text-[#67E8F9]">Executed Autonomously:</span>
                {executedActions.map((act, idx) => (
                  <span
                    key={`${act.tool}-${idx}`}
                    title={act.detail}
                    className="px-2.5 py-0.5 rounded-full text-[11px] bg-[#070B14]/80 border border-[#00D9FF]/30 text-[#E6F1FF]"
                  >
                    {act.label}
                  </span>
                ))}
              </div>
            )}

            {/* Primary Controls */}
            <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
              {onToggleHandsFree && (
                <button
                  type="button"
                  onClick={() => void onToggleHandsFree()}
                  className={`inline-flex items-center gap-2 px-5 py-3 rounded-2xl font-semibold text-sm transition-colors cursor-pointer border ${
                    handsFreeActive
                      ? 'bg-[#22C55E]/20 hover:bg-[#22C55E]/30 text-[#86EFAC] border-[#22C55E]/50'
                      : 'bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border-[#00D9FF]/40'
                  }`}
                >
                  <Zap className={`w-4 h-4 ${handsFreeActive ? 'animate-pulse' : ''}`} />
                  {handsFreeActive ? 'Stop Auto-Pilot Voice' : 'Start Auto-Pilot Voice'}
                </button>
              )}
              <button
                type="button"
                disabled={!preferences.voice_enabled || voiceStage === 'transcribing'}
                onClick={() => {
                  if (voiceStage === 'listening') {
                    onStopListening();
                  } else {
                    void onStartListening();
                  }
                }}
                className={`inline-flex items-center gap-2.5 px-6 py-3 rounded-2xl font-semibold text-sm transition-colors cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed ${
                  voiceStage === 'listening'
                    ? 'bg-[#EF4444] hover:bg-[#DC2626] text-white'
                    : 'bg-[#00D9FF] hover:bg-[#38BDF8] text-[#070B14]'
                }`}
              >
                {voiceStage === 'listening' ? (
                  <>
                    <Square className="w-4 h-4 fill-current" />
                    Stop &amp; Send
                  </>
                ) : (
                  <>
                    <Mic className="w-4 h-4" />
                    Push to Talk (Alt+V)
                  </>
                )}
              </button>

              {(voiceStage === 'speaking' || thinking) && (
                <button
                  type="button"
                  onClick={handleInterruptAll}
                  className="inline-flex items-center gap-2 px-4 py-3 rounded-2xl bg-[#F59E0B]/20 hover:bg-[#F59E0B]/30 text-[#FDE68A] border border-[#F59E0B]/40 text-sm font-medium cursor-pointer"
                >
                  <Square className="w-4 h-4 fill-current" />
                  Interrupt / Stop Speaking
                </button>
              )}

              <button
                type="button"
                disabled={!preferences.voice_enabled || preferences.voice_muted}
                onClick={() =>
                  void onSpeak(
                    `Hello ${preferences.preferred_name}. NOVA voice systems are ready.`,
                  )
                }
                className="inline-flex items-center gap-2 px-4 py-3 rounded-2xl bg-[#111C2E] hover:bg-slate-800 text-[#E6F1FF] border border-slate-700 text-xs sm:text-sm font-medium cursor-pointer disabled:opacity-45"
              >
                <Volume2 className="w-4 h-4 text-[#00D9FF]" />
                Test Voice
              </button>

              <button
                type="button"
                onClick={() => updatePref({ voice_muted: !preferences.voice_muted })}
                aria-label={preferences.voice_muted ? 'Unmute NOVA voice' : 'Mute NOVA voice'}
                className="p-3 rounded-2xl bg-[#111C2E] hover:bg-slate-800 text-[#94A3B8] hover:text-[#E6F1FF] border border-slate-700 cursor-pointer"
              >
                {preferences.voice_muted ? (
                  <VolumeX className="w-4 h-4 text-[#F59E0B]" />
                ) : (
                  <Volume2 className="w-4 h-4 text-[#67E8F9]" />
                )}
              </button>
            </div>

            {/* Typed fallback for voice pipeline testing without mic */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!manualText.trim() || thinking) return;
                const txt = manualText;
                setManualText('');
                void sendVoiceTurn(txt);
              }}
              className="w-full flex gap-2 pt-2 border-t border-slate-800/80"
            >
              <label htmlFor="voice-typed-prompt" className="sr-only">
                Type a prompt to hear NOVA reply
              </label>
              <input
                id="voice-typed-prompt"
                type="text"
                value={manualText}
                onChange={(e) => setManualText(e.target.value)}
                disabled={thinking}
                placeholder="Type any command (e.g. 'Open Calculator', 'Check my CPU', 'Start my morning briefing')..."
                className="flex-1 min-w-0 rounded-xl bg-[#070B14]/85 border border-slate-800 focus:border-[#00D9FF]/60 px-3.5 py-2 text-xs sm:text-sm text-[#E6F1FF] placeholder:text-[#94A3B8]/70"
              />
              <button
                type="submit"
                disabled={!manualText.trim() || thinking}
                className="px-4 py-2 rounded-xl bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-semibold cursor-pointer disabled:opacity-45"
              >
                Execute &amp; Speak
              </button>
            </form>

            {/* One-Click Autonomous Voice Commands */}
            <div className="w-full flex flex-wrap gap-1.5 pt-1">
              {VOICE_AUTONOMOUS_PRESETS.map((cmd) => (
                <button
                  key={cmd}
                  type="button"
                  disabled={thinking}
                  onClick={() => void sendVoiceTurn(cmd)}
                  className="text-[11px] px-2.5 py-1 rounded-lg bg-[#070B14]/75 hover:bg-[#00D9FF]/15 text-[#94A3B8] hover:text-[#67E8F9] border border-slate-800 hover:border-[#00D9FF]/35 transition-colors cursor-pointer disabled:opacity-45"
                >
                  {cmd}
                </button>
              ))}
            </div>
          </div>

          {/* Voice Transcript History with Deletion */}
          <div className="nova-glass rounded-2xl p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-[#E6F1FF]">Session Transcript</h2>
              {voiceConversation && voiceConversation.messages.length > 0 && (
                <button
                  type="button"
                  onClick={() => void handleClearSession()}
                  className="inline-flex items-center gap-1.5 text-xs text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Clear Transcript
                </button>
              )}
            </div>

            {!voiceConversation || voiceConversation.messages.length === 0 ? (
              <p className="text-xs text-[#94A3B8] py-4 text-center">
                No spoken turns in this session yet. Press Push to Talk or Alt+V to speak.
              </p>
            ) : (
              <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
                {voiceConversation.messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`rounded-xl p-3.5 border ${
                      msg.role === 'user'
                        ? 'bg-[#00D9FF]/10 border-[#00D9FF]/25'
                        : 'bg-[#070B14]/75 border-slate-800'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="text-[11px] font-semibold text-[#67E8F9]">
                        {msg.role === 'user' ? preferences.preferred_name : 'NOVA Core'}
                      </span>
                      <div className="flex items-center gap-2">
                        {msg.role === 'assistant' && preferences.voice_enabled && (
                          <button
                            type="button"
                            onClick={() => void onSpeak(msg.content)}
                            aria-label="Replay spoken response"
                            className="text-[#94A3B8] hover:text-[#00D9FF] cursor-pointer"
                          >
                            <Volume2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => void handleDeleteTranscriptMessage(msg.id)}
                          aria-label="Delete transcript entry"
                          className="text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                    {msg.role === 'user' ? (
                      <p className="text-xs sm:text-sm text-[#E6F1FF]">{msg.content}</p>
                    ) : (
                      <MarkdownContent content={msg.content} />
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        {/* Right: Voice Controls, Languages, Wake Word & Privacy */}
        <aside className="lg:col-span-5 space-y-5">
          {/* Language & Voice Controls */}
          <section className="nova-glass rounded-2xl p-5 space-y-4">
            <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider flex items-center gap-2">
              <Sliders className="w-4 h-4" />
              Voice &amp; Language Controls
            </h2>

            <div className="space-y-3">
              <div>
                <label htmlFor="voice-lang" className="block text-xs text-[#94A3B8] mb-1.5 flex items-center gap-1.5">
                  <Globe className="w-3.5 h-3.5 text-[#38BDF8]" />
                  Spoken Language
                </label>
                <select
                  id="voice-lang"
                  value={preferences.voice_language}
                  onChange={(e) => handleLanguageChange(e.target.value)}
                  className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-sm text-[#E6F1FF]"
                >
                  {(voiceConfig?.languages ?? []).map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.label} ({lang.native_label})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="voice-id" className="block text-xs text-[#94A3B8] mb-1.5">
                  Neural Voice Profile
                </label>
                <select
                  id="voice-id"
                  value={preferences.voice_id}
                  onChange={(e) => updatePref({ voice_id: e.target.value })}
                  className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-sm text-[#E6F1FF]"
                >
                  {selectableVoices.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.label} · {v.style}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="voice-speed" className="block text-xs text-[#94A3B8] mb-1">
                  Speaking Speed ({preferences.voice_speed.toFixed(1)}x)
                </label>
                <input
                  id="voice-speed"
                  type="range"
                  min={0.6}
                  max={1.8}
                  step={0.1}
                  value={preferences.voice_speed}
                  onChange={(e) => updatePref({ voice_speed: Number(e.target.value) })}
                  className="w-full accent-[#00D9FF]"
                />
              </div>

              <div>
                <label htmlFor="voice-vol" className="block text-xs text-[#94A3B8] mb-1">
                  Output Volume ({Math.round(preferences.voice_volume * 100)}%)
                </label>
                <input
                  id="voice-vol"
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={preferences.voice_volume}
                  onChange={(e) => updatePref({ voice_volume: Number(e.target.value) })}
                  className="w-full accent-[#00D9FF]"
                />
              </div>

              <div>
                <label htmlFor="voice-silence" className="block text-xs text-[#94A3B8] mb-1">
                  Silence Auto-Stop ({(preferences.voice_silence_timeout_ms / 1000).toFixed(1)}s)
                </label>
                <input
                  id="voice-silence"
                  type="range"
                  min={800}
                  max={4000}
                  step={200}
                  value={preferences.voice_silence_timeout_ms}
                  onChange={(e) => updatePref({ voice_silence_timeout_ms: Number(e.target.value) })}
                  className="w-full accent-[#00D9FF]"
                />
              </div>
            </div>

            <div className="space-y-2.5 pt-2 border-t border-slate-800/80">
              <label className="flex items-start justify-between gap-3 rounded-xl bg-[#070B14]/70 border border-slate-800 p-3 cursor-pointer">
                <div>
                  <div className="text-xs font-medium text-[#E6F1FF]">Auto-Speak Replies</div>
                  <div className="text-[11px] text-[#94A3B8]">Speak NOVA&apos;s answer aloud automatically.</div>
                </div>
                <input
                  type="checkbox"
                  checked={preferences.voice_auto_speak}
                  onChange={(e) => updatePref({ voice_auto_speak: e.target.checked })}
                  className="accent-[#00D9FF] mt-0.5"
                />
              </label>

              <label className="flex items-start justify-between gap-3 rounded-xl bg-[#070B14]/70 border border-slate-800 p-3 cursor-pointer">
                <div>
                  <div className="text-xs font-medium text-[#E6F1FF]">Continuous Conversation Mode</div>
                  <div className="text-[11px] text-[#94A3B8]">
                    Automatically resume listening after NOVA finishes speaking.
                  </div>
                </div>
                <input
                  type="checkbox"
                  checked={preferences.voice_continuous_mode}
                  onChange={(e) => updatePref({ voice_continuous_mode: e.target.checked })}
                  className="accent-[#00D9FF] mt-0.5"
                />
              </label>
            </div>
          </section>

          {/* Optional Local Wake Word & Privacy Controls */}
          <section className="nova-glass rounded-2xl p-5 space-y-4">
            <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider flex items-center gap-2">
              <ShieldCheck className="w-4 h-4" />
              Wake Word &amp; Voice Privacy
            </h2>

            <div className="rounded-xl bg-[#070B14]/75 border border-slate-800 p-3.5 space-y-2.5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="text-xs font-semibold text-[#E6F1FF] flex items-center gap-1.5">
                    <Radio className="w-3.5 h-3.5 text-[#00D9FF]" />
                    Optional Wake Word (&ldquo;Hey NOVA&rdquo;)
                  </div>
                  <p className="text-[11px] text-[#94A3B8] mt-0.5">
                    {browserSttSupported
                      ? 'Listens locally in your browser for "Hey NOVA". Off by default; requires explicit consent.'
                      : 'Web Speech Recognition is unavailable in this browser; use Push to Talk.'}
                  </p>
                </div>

                {preferences.voice_wake_word_enabled ? (
                  <button
                    type="button"
                    onClick={() => updatePref({ voice_wake_word_enabled: false })}
                    className="px-2.5 py-1 rounded-lg bg-[#EF4444]/15 text-[#FCA5A5] border border-[#EF4444]/40 text-xs font-medium cursor-pointer shrink-0"
                  >
                    Disable
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={!preferences.voice_enabled || !browserSttSupported}
                    onClick={() => setShowWakeConsent(true)}
                    className="px-2.5 py-1 rounded-lg bg-[#00D9FF]/15 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-medium cursor-pointer shrink-0 disabled:opacity-45"
                  >
                    Enable...
                  </button>
                )}
              </div>

              {showWakeConsent && !preferences.voice_wake_word_enabled && (
                <div className="rounded-lg bg-[#F59E0B]/10 border border-[#F59E0B]/35 p-3 space-y-2 text-xs">
                  <div className="font-semibold text-[#FDE68A]">Microphone Monitoring Consent</div>
                  <p className="text-[#E6F1FF]/85 leading-relaxed">
                    Enabling &ldquo;Hey NOVA&rdquo; keeps your browser microphone active locally to
                    detect the wake phrase. A persistent red/cyan indicator and instant{' '}
                    <strong>Mic Off</strong> button remain visible in the top bar. Raw audio is
                    never stored.
                  </p>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setShowWakeConsent(false);
                        updatePref({ voice_wake_word_enabled: true });
                      }}
                      className="px-3 py-1.5 rounded-lg bg-[#00D9FF] text-[#070B14] font-semibold cursor-pointer"
                    >
                      I Consent &mdash; Enable Wake Word
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowWakeConsent(false)}
                      className="px-3 py-1.5 rounded-lg bg-slate-800 text-[#E6F1FF] cursor-pointer"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>

            <label className="flex items-start justify-between gap-3 rounded-xl bg-[#070B14]/70 border border-slate-800 p-3.5 cursor-pointer">
              <div>
                <div className="text-xs font-medium text-[#E6F1FF]">Allow Cloud Speech Processing</div>
                <div className="text-[11px] text-[#94A3B8] mt-0.5 leading-relaxed">
                  Uses Edge TTS &amp; Gemini Audio STT in memory with zero audio storage. Disable to
                  stay strictly inside local browser speech APIs.
                </div>
              </div>
              <input
                type="checkbox"
                checked={preferences.voice_cloud_processing_enabled}
                onChange={(e) =>
                  updatePref({ voice_cloud_processing_enabled: e.target.checked })
                }
                className="accent-[#00D9FF] mt-0.5"
              />
            </label>

            <p className="text-[11px] text-[#94A3B8] leading-relaxed">
              {voiceConfig?.privacy_notice ||
                'Raw audio is never retained on disk. Individual transcripts can be deleted anytime.'}
            </p>
          </section>
        </aside>
      </div>
    </div>
  );
}
