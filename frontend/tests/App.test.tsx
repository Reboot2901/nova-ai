import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { NovaCore } from '../src/components/core/NovaCore';
import { StartupSequence } from '../src/components/core/StartupSequence';
import App from '../src/App';
import type { SystemReadinessResponse, UserPreferences } from '../src/types/nova';

const SAMPLE_PREFS: UserPreferences = {
  preferred_name: 'Arya',
  greeting_style: 'professional',
  tone: 'balanced',
  response_length: 'concise',
  preferred_model: 'gemini-3.8-flash',
  max_output_tokens: 2048,
  temperature: 0.7,
  timezone: 'UTC',
  animation_intensity: 'standard',
  reduced_motion: true,
  skip_startup_animation: false,
  startup_voice_enabled: false,
  ambient_particles: false,
};

const SAMPLE_READINESS: SystemReadinessResponse = {
  overall_status: 'partial',
  ai_configured: false,
  ai_provider: 'Google Gemini (google-genai)',
  default_model: 'gemini-3.8-flash',
  checked_at: new Date().toISOString(),
  checks: [
    {
      key: 'core_intelligence',
      label: 'Core Intelligence',
      status: 'online',
      display_status: 'Online',
      detail: 'FastAPI 1.0.0-phase1 active',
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
  ],
  setup_guidance: ['Set GEMINI_API_KEY in backend/.env'],
};

describe('NOVACore component', () => {
  it('reflects real operational states accurately', () => {
    const { rerender } = render(<NovaCore state="thinking" reducedMotion />);
    expect(screen.getByTestId('nova-core')).toHaveAttribute('data-core-state', 'thinking');
    expect(screen.getByText(/thinking/i)).toBeInTheDocument();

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

describe('NOVA App integration', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('boots from readiness probes, enters Command Centre, and navigates modules', async () => {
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
      if (url.includes('/api/v1/models')) {
        return new Response(
          JSON.stringify({
            default_model: 'gemini-3.8-flash',
            ai_configured: false,
            models: [
              {
                id: 'gemini-3.8-flash',
                label: 'Gemini 3.8 Flash',
                provider: 'gemini',
                tier: 'Balanced',
                description: 'Default model',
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

    await user.click(screen.getByRole('button', { name: /^AI Chat$/i }));
    expect(screen.getByPlaceholderText(/Message NOVA Core/i)).toBeInTheDocument();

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
