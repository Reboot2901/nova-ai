import { CheckCircle2, Clock, Lock, ShieldAlert, ShieldCheck } from 'lucide-react';
import type { SystemReadinessResponse } from '../types/nova';
import { StatusBadge } from '../components/common/StatusBadge';

interface SecurityPageProps {
  readiness: SystemReadinessResponse | null;
}

const PHASE_1_CONTROLS = [
  'Server-side secret isolation: GEMINI_API_KEY is never exposed to the React bundle.',
  'Restricted CORS allowlist, per-IP sliding-window rate limiting & payload size caps.',
  'Pydantic v2 schema validation & safe attachment/audio MIME allowlists.',
  'Prompt-injection delimiters (<untrusted_attachment>) around uploaded file previews.',
  'Secret-redacting log filter stripping Google, Vertex (AQ.*), OpenAI, and Bearer tokens.',
  'Phase 2 Voice privacy: zero raw-audio disk retention, cloud-speech toggle & explicit wake-word consent.',
  'Phase 3 Auth & Memory: Firebase Admin ID token verification, email allowlist, owner-scoped storage, memory secret/poisoning guards & restrictive Firestore/Storage rules.',
];

const UPCOMING_CONTROLS = [
  { phase: 'Phase 4', title: 'Loopback-Only Authenticated Windows Companion & Path Sandboxing' },
  { phase: 'Phase 5', title: 'Least-Privilege Google OAuth & Untrusted Email Isolation' },
  { phase: 'Phase 6', title: 'Deterministic Multi-Agent Permission Engine & RAG Injection Guards' },
  { phase: 'Phase 7', title: 'Human-in-the-Loop Approval Centre & Global Emergency Stop' },
];

export function SecurityPage({ readiness }: SecurityPageProps) {
  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <Lock className="w-6 h-6 text-[#00D9FF]" />
          NOVA Security Centre
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Security-by-design controls enforced in Phase 1 and milestones scheduled for Phases 3–8.
        </p>
      </div>

      {/* Live status cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="nova-glass rounded-2xl p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#E6F1FF]">API Protection</span>
            <StatusBadge status="active" label="Active" />
          </div>
          <p className="text-xs text-[#94A3B8]">
            CORS, rate limiting, payload caps, and defensive HTTP headers enforced by FastAPI middleware.
          </p>
        </div>

        <div className="nova-glass rounded-2xl p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#E6F1FF]">Authentication</span>
            {(() => {
              const authCheck = readiness?.checks.find((c) => c.key === 'authentication');
              return (
                <StatusBadge
                  status={authCheck?.status ?? 'local_dev'}
                  label={authCheck?.display_status ?? 'Local Dev'}
                />
              );
            })()}
          </div>
          <p className="text-xs text-[#94A3B8]">
            {readiness?.checks.find((c) => c.key === 'authentication')?.detail ||
              'Server-side Firebase ID token validation & allowlist ready; local loopback mode active when unconfigured.'}
          </p>
        </div>

        <div className="nova-glass rounded-2xl p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#E6F1FF]">AI Provider Key</span>
            <StatusBadge
              status={readiness?.ai_configured ? 'connected' : 'unconfigured'}
              label={readiness?.ai_configured ? 'Server-Side' : 'Unconfigured'}
            />
          </div>
          <p className="text-xs text-[#94A3B8]">
            Credentials are read strictly from server environment variables and excluded via .gitignore.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <section className="nova-glass rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-[#22C55E]" />
            Active Phase 1 Safeguards
          </h2>
          <ul className="space-y-2.5">
            {PHASE_1_CONTROLS.map((ctrl) => (
              <li key={ctrl} className="flex items-start gap-2.5 text-xs text-[#E6F1FF]/90">
                <CheckCircle2 className="w-4 h-4 text-[#22C55E] shrink-0 mt-0.5" />
                <span>{ctrl}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="nova-glass rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2">
            <Clock className="w-4 h-4 text-[#F59E0B]" />
            Scheduled Security Milestones
          </h2>
          <ul className="space-y-2.5">
            {UPCOMING_CONTROLS.map((item) => (
              <li
                key={item.title}
                className="flex items-center justify-between gap-3 rounded-xl bg-[#070B14]/70 border border-slate-800 px-3.5 py-2.5 text-xs"
              >
                <span className="text-[#E6F1FF]">{item.title}</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-[#94A3B8] shrink-0">
                  {item.phase}
                </span>
              </li>
            ))}
          </ul>

          {readiness?.setup_guidance && readiness.setup_guidance.length > 0 && (
            <div className="mt-4 rounded-xl bg-[#F59E0B]/10 border border-[#F59E0B]/35 p-3.5 space-y-1.5">
              <div className="text-xs font-semibold text-[#FDE68A] flex items-center gap-1.5">
                <ShieldAlert className="w-4 h-4" />
                Configuration Guidance
              </div>
              {readiness.setup_guidance.map((tip) => (
                <p key={tip} className="text-xs text-[#E6F1FF]/85">
                  {tip}
                </p>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
