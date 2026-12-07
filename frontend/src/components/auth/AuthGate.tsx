import { useState, type FormEvent } from 'react';
import { AlertCircle, CheckCircle2, Lock, Mail, ShieldCheck } from 'lucide-react';
import {
  registerWithEmail,
  sendFirebasePasswordReset,
  signInWithEmail,
  signInWithGooglePopup,
} from '../../services/firebase';
import { NovaCore } from '../core/NovaCore';

interface AuthGateProps {
  externalError?: string | null;
}

export function AuthGate({ externalError }: AuthGateProps) {
  const [mode, setMode] = useState<'signin' | 'signup' | 'reset'>('signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      if (mode === 'reset') {
        await sendFirebasePasswordReset(email.trim());
        setNotice('Password reset instructions have been sent to your email.');
      } else if (mode === 'signup') {
        await registerWithEmail(email.trim(), password);
      } else {
        await signInWithEmail(email.trim(), password);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleGoogle = async () => {
    setError(null);
    setBusy(true);
    try {
      await signInWithGooglePopup();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Google sign-in failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen w-full bg-[#070B14] nova-grid-bg text-[#E6F1FF] flex items-center justify-center p-4">
      <div className="w-full max-w-md nova-glass rounded-2xl p-6 sm:p-8 space-y-6 shadow-2xl">
        <div className="flex flex-col items-center text-center">
          <NovaCore state={busy ? 'thinking' : 'standby'} size="sm" label="Protected Access" />
          <h1 className="mt-3 text-2xl font-bold tracking-tight">
            NOVA <span className="text-[#00D9FF]">AI</span>
          </h1>
          <p className="text-xs text-[#94A3B8] mt-1">
            Private single-user intelligence platform. Authorised accounts only.
          </p>
        </div>

        {(error || externalError) && (
          <div
            role="alert"
            className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3 text-xs text-[#FCA5A5] flex items-start gap-2"
          >
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error || externalError}</span>
          </div>
        )}

        {notice && (
          <div className="rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/40 p-3 text-xs text-[#86EFAC] flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{notice}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="auth-email" className="block text-xs text-[#94A3B8] mb-1.5">
              Authorised Email
            </label>
            <div className="relative">
              <Mail className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                id="auth-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-xl bg-[#070B14] border border-slate-700 focus:border-[#00D9FF] pl-9 pr-3 py-2.5 text-sm text-[#E6F1FF]"
              />
            </div>
          </div>

          {mode !== 'reset' && (
            <div>
              <label htmlFor="auth-password" className="block text-xs text-[#94A3B8] mb-1.5">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  id="auth-password"
                  type="password"
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-xl bg-[#070B14] border border-slate-700 focus:border-[#00D9FF] pl-9 pr-3 py-2.5 text-sm text-[#E6F1FF]"
                />
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={busy}
            className="w-full py-2.5 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] disabled:opacity-50 text-[#070B14] font-semibold text-sm cursor-pointer"
          >
            {busy
              ? 'Verifying...'
              : mode === 'reset'
                ? 'Send Password Reset Email'
                : mode === 'signup'
                  ? 'Create Authorised Account'
                  : 'Sign In to NOVA'}
          </button>
        </form>

        {mode !== 'reset' && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleGoogle()}
            className="w-full py-2.5 rounded-xl bg-[#111C2E] hover:bg-slate-800 border border-slate-700 text-xs sm:text-sm font-medium text-[#E6F1FF] cursor-pointer"
          >
            Continue with Google Sign-In
          </button>
        )}

        <div className="flex items-center justify-between text-xs text-[#94A3B8] pt-2 border-t border-slate-800">
          {mode === 'signin' ? (
            <>
              <button
                type="button"
                onClick={() => setMode('reset')}
                className="hover:text-[#67E8F9] cursor-pointer"
              >
                Forgot password?
              </button>
              <button
                type="button"
                onClick={() => setMode('signup')}
                className="hover:text-[#67E8F9] cursor-pointer"
              >
                Register account
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => setMode('signin')}
              className="hover:text-[#67E8F9] cursor-pointer"
            >
              Back to Sign In
            </button>
          )}
        </div>

        <p className="text-[11px] text-[#94A3B8] flex items-center justify-center gap-1.5">
          <ShieldCheck className="w-3.5 h-3.5 text-[#00D9FF]" />
          Server-side Firebase ID token validation enforced
        </p>
      </div>
    </div>
  );
}
