import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { NovaCore } from '../src/components/core/NovaCore';
import { StartupSequence } from '../src/components/core/StartupSequence';
import { VoiceAssistantPage } from '../src/pages/VoiceAssistantPage';
import App from '../src/App';
import type {
  SystemReadinessResponse,
  UserPreferences,
  VoiceConfigResponse,
} from '../src/types/nova';

const SAMPLE_PREFS: UserPreferences = {
  preferred_name: 'Arya',
  greeting_style: 'professional',
  tone: 'balanced',
  response_length: 'concise',
  preferred_model: 'gemini-3.8-flash',
  ai_routing_mode: 'auto',
  ai_auto_fallback: true,
  ai_fallback_models: ['gemini-3.5-flash-lite', 'gemini-2.5-flash'],
  max_output_tokens: 2048,
  temperature: 0.7,
  timezone: 'UTC',
  animation_intensity: 'standard',
  reduced_motion: true,
  skip_startup_animation: false,
  startup_voice_enabled: false,
  ambient_particles: false,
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

const SAMPLE_VOICE_CONFIG: VoiceConfigResponse = {
  voice_enabled: true,
  cloud_speech_enabled: true,
  edge_tts_available: true,
  cloud_stt_available: true,
  stt_providers: ['gemini-audio-stt', 'browser-speech-recognition'],
  tts_providers: ['edge-tts', 'browser-speech-synthesis'],
  languages: [
    { code: 'en-US', label: 'English (US)', native_label: 'English' },
    { code: 'ta-IN', label: 'Tamil', native_label: 'தமிழ்' },
    { code: 'ml-IN', label: 'Malayalam', native_label: 'മലയാളം' },
    { code: 'te-IN', label: 'Telugu', native_label: 'తెలుగు' },
    { code: 'hi-IN', label: 'Hindi', native_label: 'हिन्दी' },
  ],
  voices: [
    {
      id: 'en-US-AriaNeural',
      label: 'Aria (Calm & Clear)',
      language: 'en-US',
      gender: 'female',
      provider: 'edge-tts',
      style: 'Assistant',
    },
    {
      id: 'ta-IN-PallaviNeural',
      label: 'Pallavi (Tamil)',
      language: 'ta-IN',
      gender: 'female',
      provider: 'edge-tts',
      style: 'Natural',
    },
  ],
  privacy_notice: 'Raw audio is never saved to disk.',
};

const SAMPLE_READINESS: SystemReadinessResponse = {
  overall_status: 'partial',
  ai_configured: false,
  ai_provider: 'Google Gemini (google-genai)',
  default_model: 'gemini-3.6-flash',
  checked_at: new Date().toISOString(),
  checks: [
    {
      key: 'core_intelligence',
      label: 'Core Intelligence',
      status: 'online',
      display_status: 'Online',
      detail: 'FastAPI 1.0.0-phase2 active',
      phase: 1,
    },
    {
      key: 'ai_provider',
      label: 'AI Provider (Gemini)',
      status: 'unconfigured',
      display_status: 'Unconfigured',
      detail: 'Missing GEMINI_API_KEY in backend/.env',
      phase: 1,
    },
    {
      key: 'voice_engine',
      label: 'Voice Engine (Phase 2)',
      status: 'ready',
      display_status: 'Ready (Edge TTS + STT)',
      detail: 'Language: en-US · Zero audio retention',
      phase: 2,
    },
  ],
  setup_guidance: ['Set GEMINI_API_KEY in backend/.env'],
};

describe('NOVACore component', () => {
  it('reflects real operational states and live Web Audio waveform levels', () => {
    const { rerender } = render(
      <NovaCore
        state="listening"
        reducedMotion
        audioLevels={[0.2, 0.5, 0.8, 0.4, 0.9, 0.3, 0.7, 0.6, 0.2, 0.4, 0.5, 0.3]}
      />,
    );
    expect(screen.getByTestId('nova-core')).toHaveAttribute('data-core-state', 'listening');
    expect(screen.getByTestId('nova-core-waveform')).toBeInTheDocument();

    rerender(<NovaCore state="offline" reducedMotion />);
    expect(screen.getByTestId('nova-core')).toHaveAttribute('data-core-state', 'offline');
    expect(screen.getByText(/offline/i)).toBeInTheDocument();
  });
});

describe('StartupSequence component', () => {
  it('displays actual unconfigured readiness status and allows skipping', async () => {
    const onComplete = vi.fn();
    const user = userEvent.setup();

    render(
      <StartupSequence
        readiness={SAMPLE_READINESS}
        loading={false}
        error={null}
        preferences={SAMPLE_PREFS}
        onRetry={vi.fn()}
        onComplete={onComplete}
      />,
    );

    expect(screen.getByText('INITIALISING NOVA CORE')).toBeInTheDocument();
    expect(screen.getByText('Online')).toBeInTheDocument();
    expect(screen.getByText('Unconfigured')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /enter command centre/i }));
    expect(onComplete).toHaveBeenCalledTimes(1);
  });
});

describe('VoiceAssistantPage (Phase 2)', () => {
  it('enforces explicit wake-word consent, handles mic errors, and supports disabling voice', async () => {
    const onSave = vi.fn(async () => {});
    const onStopSpeaking = vi.fn();
    const user = userEvent.setup();

    render(
      <VoiceAssistantPage
        preferences={SAMPLE_PREFS}
        voiceConfig={SAMPLE_VOICE_CONFIG}
        aiConfigured
        voiceStage="speaking"
        interimTranscript=""
        audioLevels={Array.from({ length: 12 }, () => 0.4)}
        micActive={false}
        wakeWordListening={false}
        micError="Microphone access was denied."
        activeTtsProvider="Edge Neural TTS"
        activeSttProvider={null}
        browserSttSupported
        onStartListening={vi.fn(async () => {})}
        onStopListening={vi.fn()}
        onSpeak={vi.fn(async () => {})}
        onStopSpeaking={onStopSpeaking}
        onKillMicrophone={vi.fn()}
        onClearMicError={vi.fn()}
        onSavePreferences={onSave}
        onConversationsChanged={vi.fn(async () => {})}
        onActivityChanged={vi.fn(async () => {})}
        lastVoiceTranscript={null}
      />,
    );

    // Graceful mic denial message displayed
    expect(screen.getByRole('alert')).toHaveTextContent(/Microphone access was denied/i);

    // Multi-language options present (English, Tamil, Malayalam, Telugu, Hindi)
    const langSelect = screen.getByLabelText(/Spoken Language/i);
    expect(langSelect).toHaveTextContent(/Tamil/i);
    expect(langSelect).toHaveTextContent(/Malayalam/i);
    expect(langSelect).toHaveTextContent(/Telugu/i);
    expect(langSelect).toHaveTextContent(/Hindi/i);

    // Audio interruption button works when speaking
    await user.click(screen.getByRole('button', { name: /Interrupt \/ Stop Speaking/i }));
    expect(onStopSpeaking).toHaveBeenCalledTimes(1);

    // Wake word requires explicit consent step before enabling
    await user.click(screen.getByRole('button', { name: /Enable\.\.\./i }));
    expect(screen.getByText(/Microphone Monitoring Consent/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /I Consent/i }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({ voice_wake_word_enabled: true }),
    );
  });
});

describe('NOVA App integration', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('boots from readiness probes, enters Command Centre, and navigates Phase 1 & 2 modules', async () => {
    const mockFetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/v1/system/readiness')) {
        return new Response(JSON.stringify(SAMPLE_READINESS), { status: 200 });
      }
      if (url.includes('/api/v1/preferences')) {
        return new Response(JSON.stringify({ ...SAMPLE_PREFS, skip_startup_animation: true }), {
          status: 200,
        });
      }
      if (url.includes('/api/v1/voice/config')) {
        return new Response(JSON.stringify(SAMPLE_VOICE_CONFIG), { status: 200 });
      }
      if (url.includes('/api/v1/models')) {
        return new Response(
          JSON.stringify({
            default_model: 'gemini-3.6-flash',
            ai_configured: false,
            models: [
              {
                id: 'gemini-3.6-flash',
                label: 'Gemini 3.6 Flash',
                provider: 'gemini',
                tier: 'Fast',
                description: 'Fast model',
                input_token_limit: 1048576,
                output_token_limit: 65536,
                recommended: true,
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.includes('/api/v1/agents')) {
        return new Response(
          JSON.stringify({
            active_count: 1,
            total_count: 12,
            agents: [
              {
                id: 'nova_core',
                name: 'NOVA Core',
                role: 'Central Intelligence',
                description: 'Core agent',
                status: 'active',
                phase: 1,
                permission_tier: 'core',
                allowed_tools: ['gemini_generate'],
                max_steps: 4,
                timeout_seconds: 60,
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.includes('/api/v1/conversations')) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.includes('/api/v1/memory')) {
        return new Response(
          JSON.stringify({
            memory_enabled: true,
            retention_days: 365,
            total: 1,
            items: [
              {
                id: 'mem-1',
                owner_id: 'local_operator',
                content: 'I prefer short technical explanations.',
                category: 'preference',
                source: 'manual_dashboard',
                source_conversation_id: null,
                confidence: 1.0,
                embedding_model: 'local-semantic-v1',
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
                expires_at: null,
                relevance_score: null,
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.includes('/api/v1/activity')) {
        return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
      }
      return new Response('{}', { status: 200 });
    });

    vi.stubGlobal('fetch', mockFetch);

    const user = userEvent.setup();
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Gemini API Key Not Configured/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /^Voice Assistant$/i }));
    expect(screen.getByText(/NOVA Voice Console/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^Memory$/i }));
    await waitFor(() => {
      expect(screen.getByText(/I prefer short technical explanations\./i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /^AI Chat$/i }));
    expect(screen.getByPlaceholderText(/Message NOVA Core/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Temporary/i }));
    expect(screen.getByText(/Temporary Conversation Mode active/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^Security$/i }));
    expect(screen.getByText(/NOVA Security Centre/i)).toBeInTheDocument();
  });

  it('handles offline backend gracefully during startup diagnostics', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new Error('Network error');
      }),
    );

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/Backend Offline/i)).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /Retry Diagnostics/i })).toBeInTheDocument();
  });
});
