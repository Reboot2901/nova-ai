import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { ArrowRight, RefreshCw, ShieldCheck, SkipForward, Volume2 } from 'lucide-react';
import type { SystemReadinessResponse, UserPreferences } from '../../types/nova';
import { NovaCore } from './NovaCore';
import { StatusBadge } from '../common/StatusBadge';
import { getTimeOfDayGreeting } from '../../utils/navigation';

interface StartupSequenceProps {
  readiness: SystemReadinessResponse | null;
  loading: boolean;
  error: string | null;
  preferences: UserPreferences;
  onRetry: () => void;
  onComplete: () => void;
  onEnterWithVoice?: () => void;
  onSpeak?: (text: string) => Promise<void>;
}

export function StartupSequence({
  readiness,
  loading,
  error,
  preferences,
  onRetry,
  onComplete,
  onEnterWithVoice,
  onSpeak,
}: StartupSequenceProps) {
  const [revealedCount, setRevealedCount] = useState(0);
  const totalChecks = readiness?.checks.length ?? 0;

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onComplete();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onComplete]);

  useEffect(() => {
    if (!readiness) {
      setRevealedCount(0);
      return;
    }
    if (preferences.reduced_motion || preferences.animation_intensity === 'off') {
      setRevealedCount(totalChecks);
      return;
    }
    setRevealedCount(0);
    const interval = window.setInterval(() => {
      setRevealedCount((prev) => {
        if (prev >= totalChecks) {
          window.clearInterval(interval);
          return prev;
        }
        return prev + 1;
      });
    }, 170);
    return () => window.clearInterval(interval);
  }, [readiness, totalChecks, preferences.reduced_motion, preferences.animation_intensity]);

  useEffect(() => {
    if (
      !readiness ||
      !preferences.startup_voice_enabled ||
      revealedCount < totalChecks ||
      typeof window === 'undefined' ||
      !('speechSynthesis' in window)
    ) {
      return;
    }
    const greeting = getTimeOfDayGreeting(preferences.preferred_name, 'minimal');
    const summary = readiness.ai_configured
      ? 'Your configured systems are ready. How may I assist you today?'
      : 'Core services are online. Configure your Gemini API key to activate AI responses.';
    const text = `Initialising NOVA. ${greeting}. ${summary}`;
    if (onSpeak) {
      void onSpeak(text);
    } else if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.rate = 1.0;
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(utterance);
    }
  }, [readiness, revealedCount, totalChecks, preferences, onSpeak]);

  const coreState = error
    ? 'offline'
    : loading
      ? 'thinking'
      : readiness?.overall_status === 'ready'
        ? 'success'
        : readiness?.overall_status === 'partial'
          ? 'awaiting_approval'
          : 'error';

  const allRevealed = Boolean(readiness && revealedCount >= totalChecks);

  return (
    <div
      className="min-h-screen w-full bg-[#070B14] nova-grid-bg text-[#E6F1FF] flex flex-col items-center justify-center p-4 sm:p-6 relative overflow-hidden"
      data-testid="startup-sequence"
    >
      <div className="w-full max-w-2xl nova-glass rounded-2xl p-5 sm:p-8 shadow-2xl relative z-10">
        {/* Top bar */}
        <div className="flex items-center justify-between gap-3 mb-6">
          <div className="flex items-center gap-2 text-xs font-mono tracking-widest uppercase text-[#67E8F9]">
            <ShieldCheck className="w-4 h-4 text-[#00D9FF]" />
            <span>INITIALISING NOVA CORE</span>
          </div>
          <button
            type="button"
            onClick={onComplete}
            className="inline-flex items-center gap-1.5 text-xs text-[#94A3B8] hover:text-[#E6F1FF] px-2.5 py-1.5 rounded-lg border border-slate-700/70 hover:border-[#00D9FF]/40 transition-colors cursor-pointer"
          >
            <SkipForward className="w-3.5 h-3.5" />
            Skip
          </button>
        </div>

        {/* Core & Title */}
        <div className="flex flex-col items-center text-center mb-6">
          <NovaCore
            state={coreState}
            size="md"
            intensity={preferences.animation_intensity}
            reducedMotion={preferences.reduced_motion}
            label={
              error
                ? 'Backend Offline'
                : loading
                  ? 'Running System Diagnostics'
                  : readiness?.overall_status === 'ready'
                    ? 'Systems Ready'
                    : 'Partial Readiness'
            }
          />
          <h1 className="mt-4 text-2xl sm:text-3xl font-bold tracking-tight text-[#E6F1FF]">
            NOVA <span className="text-[#00D9FF]">AI</span>
          </h1>
          <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
            Neural Optimised Virtual Assistant &mdash; Your world. Intelligently connected.
          </p>
        </div>

        {/* Live Readiness Checklist */}
        <div className="rounded-xl bg-[#070B14]/75 border border-slate-800/90 p-4 space-y-2.5">
          {loading && (
            <div className="py-6 text-center text-sm text-[#94A3B8]">
              Contacting NOVA Core backend at <code className="text-[#67E8F9]">/api/v1/system/readiness</code>...
            </div>
          )}

          {error && !loading && (
            <div className="space-y-3 py-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-medium text-[#E6F1FF]">Core Intelligence</span>
                <StatusBadge status="offline" label="Offline" />
              </div>
              <p className="text-xs text-[#FCA5A5] leading-relaxed">{error}</p>
              <button
                type="button"
                onClick={onRetry}
                className="inline-flex items-center gap-2 text-xs font-medium px-3 py-1.5 rounded-lg bg-[#00D9FF]/15 text-[#67E8F9] border border-[#00D9FF]/40 hover:bg-[#00D9FF]/25 cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Retry Diagnostics
              </button>
            </div>
          )}

          {readiness &&
            !loading &&
            readiness.checks.slice(0, revealedCount).map((check) => (
              <motion.div
                key={check.key}
                initial={preferences.reduced_motion ? false : { opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.22 }}
                className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1.5 py-1.5 border-b border-slate-800/70 last:border-b-0"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium text-[#E6F1FF]">{check.label}</div>
                  <div className="text-xs text-[#94A3B8] truncate">{check.detail}</div>
                </div>
                <div className="shrink-0">
                  <StatusBadge status={check.status} label={check.display_status} />
                </div>
              </motion.div>
            ))}
        </div>

        {/* Footer action */}
        <div className="mt-6 flex flex-col sm:flex-row items-center justify-between gap-3">
          <p className="text-xs text-[#94A3B8] text-center sm:text-left">
            {allRevealed
              ? getTimeOfDayGreeting(preferences.preferred_name, preferences.greeting_style)
              : error
                ? 'You can still enter the Command Centre in offline diagnostic mode.'
                : 'Verifying real service connectivity...'}
          </p>
          <div className="w-full sm:w-auto flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
            {onEnterWithVoice && preferences.voice_enabled && (
              <button
                type="button"
                onClick={onEnterWithVoice}
                className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/45 font-semibold text-sm transition-colors cursor-pointer"
              >
                <Volume2 className="w-4 h-4" />
                Enter &amp; Speak (Auto-Pilot)
              </button>
            )}
            <button
              type="button"
              onClick={onComplete}
              className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] text-[#070B14] font-semibold text-sm transition-colors cursor-pointer"
            >
              Enter Command Centre
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
