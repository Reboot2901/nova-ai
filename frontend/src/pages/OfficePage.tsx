import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Calendar, Check, Mail, ShieldAlert, ShieldCheck, Unlink, X } from 'lucide-react';
import { novaApi } from '../services/api';
import { StatusBadge } from '../components/common/StatusBadge';

interface OfficePageProps {
  mode: 'calendar' | 'email';
}

interface Proposal {
  id: string;
  kind: string;
  title: string;
  status: string;
  payload: Record<string, unknown>;
}

interface IntegrationItem {
  id: string;
  name: string;
  status: string;
  scopes: string[];
  scope_explanation: string;
  oauth_url: string | null;
}

export function OfficePage({ mode }: OfficePageProps) {
  const [integrations, setIntegrations] = useState<IntegrationItem[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [title, setTitle] = useState('');
  const [startIso, setStartIso] = useState('');
  const [endIso, setEndIso] = useState('');
  const [toEmail, setToEmail] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [intRes, officeRes] = await Promise.all([
      novaApi.getIntegrations(),
      mode === 'calendar' ? novaApi.getOfficeCalendar() : novaApi.getOfficeEmail(),
    ]);
    setIntegrations(intRes.items.filter((i) => i.id.startsWith('google_') || i.id === 'gmail'));
    setProposals(mode === 'calendar' ? officeRes.proposals : officeRes.drafts);
  }, [mode]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleProposeEvent = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !startIso || !endIso) return;
    await novaApi.proposeCalendarEvent({
      title: title.trim(),
      start_iso: new Date(startIso).toISOString(),
      end_iso: new Date(endIso).toISOString(),
    });
    setTitle('');
    setStartIso('');
    setEndIso('');
    setNotice('Event proposal queued for explicit approval.');
    await load();
  };

  const handleCreateDraft = async (e: FormEvent) => {
    e.preventDefault();
    if (!toEmail.trim() || !subject.trim() || !body.trim()) return;
    await novaApi.createEmailDraft({
      to: toEmail.trim(),
      subject: subject.trim(),
      body: body.trim(),
    });
    setToEmail('');
    setSubject('');
    setBody('');
    setNotice('Email draft saved. Sending always requires explicit human approval.');
    await load();
  };

  const handleDecision = async (id: string, decision: 'approved' | 'rejected') => {
    await novaApi.decideOfficeProposal(id, decision);
    await load();
  };

  const handleRevoke = async (providerId: string) => {
    await novaApi.disconnectIntegration(providerId);
    setNotice(`Disconnected ${providerId}.`);
    await load();
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          {mode === 'calendar' ? (
            <Calendar className="w-6 h-6 text-[#00D9FF]" />
          ) : (
            <Mail className="w-6 h-6 text-[#00D9FF]" />
          )}
          {mode === 'calendar' ? 'NOVA Office — Calendar' : 'NOVA Office — Gmail & Drive'}
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Least-privilege Google OAuth architecture. External writes and emails always require
          explicit approval, and inbound email content is isolated as untrusted data.
        </p>
      </div>

      {notice && (
        <div className="rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/35 p-3 text-xs text-[#86EFAC]">
          {notice}
        </div>
      )}

      {/* Google Workspace Integration Status */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {integrations.map((item) => (
          <div key={item.id} className="nova-glass rounded-2xl p-4 space-y-2.5 flex flex-col justify-between">
            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-[#E6F1FF]">{item.name}</span>
                <StatusBadge
                  status={
                    item.status === 'ready_to_authorize'
                      ? 'ready'
                      : item.status === 'revoked'
                        ? 'offline'
                        : 'unconfigured'
                  }
                  label={item.status.replace(/_/g, ' ')}
                />
              </div>
              <p className="text-[11px] text-[#94A3B8] leading-relaxed">{item.scope_explanation}</p>
            </div>
            <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-800">
              {item.oauth_url ? (
                <a
                  href={item.oauth_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs text-[#00D9FF] hover:underline"
                >
                  Authorise OAuth
                </a>
              ) : (
                <span className="text-[10px] text-[#94A3B8]">Set GOOGLE_OAUTH_CLIENT_ID</span>
              )}
              <button
                type="button"
                onClick={() => void handleRevoke(item.id)}
                className="inline-flex items-center gap-1 text-[11px] text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
              >
                <Unlink className="w-3 h-3" />
                Disconnect
              </button>
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <form
          onSubmit={mode === 'calendar' ? handleProposeEvent : handleCreateDraft}
          className="lg:col-span-5 nova-glass rounded-2xl p-5 space-y-3"
        >
          <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider">
            {mode === 'calendar' ? 'Prepare Event Proposal' : 'Prepare Email Reply Draft'}
          </h2>
          {mode === 'calendar' ? (
            <>
              <input
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Meeting title..."
                className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
              />
              <input
                type="datetime-local"
                required
                value={startIso}
                onChange={(e) => setStartIso(e.target.value)}
                className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
              />
              <input
                type="datetime-local"
                required
                value={endIso}
                onChange={(e) => setEndIso(e.target.value)}
                className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
              />
            </>
          ) : (
            <>
              <input
                type="email"
                required
                value={toEmail}
                onChange={(e) => setToEmail(e.target.value)}
                placeholder="Recipient email..."
                className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
              />
              <input
                type="text"
                required
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                placeholder="Subject..."
                className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
              />
              <textarea
                rows={4}
                required
                value={body}
                onChange={(e) => setBody(e.target.value)}
                placeholder="Draft message..."
                className="w-full rounded-xl bg-[#070B14] border border-slate-700 p-3 text-xs text-[#E6F1FF]"
              />
            </>
          )}
          <button
            type="submit"
            className="w-full py-2.5 rounded-xl bg-[#00D9FF] text-[#070B14] font-semibold text-xs cursor-pointer"
          >
            {mode === 'calendar' ? 'Create Approval-Gated Proposal' : 'Save Approval-Gated Draft'}
          </button>
        </form>

        <section className="lg:col-span-7 nova-glass rounded-2xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-[#00D9FF]" />
              {mode === 'calendar' ? 'Event Proposals' : 'Email Drafts'}
            </h2>
            <span className="text-[11px] text-[#94A3B8]">Human approval required</span>
          </div>

          {proposals.length === 0 ? (
            <div className="rounded-xl bg-[#070B14]/60 border border-dashed border-slate-700 p-6 text-center text-xs text-[#94A3B8]">
              No proposals or drafts yet.
            </div>
          ) : (
            <div className="space-y-2.5">
              {proposals.map((p) => (
                <div
                  key={p.id}
                  className="rounded-xl bg-[#070B14]/75 border border-slate-800 p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-[#E6F1FF] truncate">{p.title}</div>
                    <div className="text-[11px] text-[#94A3B8] mt-0.5">
                      Status: <span className="text-[#67E8F9]">{p.status}</span>
                      {Array.isArray(p.payload.conflicts) && p.payload.conflicts.length > 0 && (
                        <span className="ml-2 text-[#F59E0B] inline-flex items-center gap-1">
                          <ShieldAlert className="w-3 h-3" />
                          Conflict detected
                        </span>
                      )}
                    </div>
                  </div>
                  {p.status === 'awaiting_approval' && (
                    <div className="flex gap-1.5 shrink-0">
                      <button
                        type="button"
                        onClick={() => void handleDecision(p.id, 'approved')}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#22C55E]/15 text-[#4ADE80] border border-[#22C55E]/35 text-xs cursor-pointer"
                      >
                        <Check className="w-3.5 h-3.5" />
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDecision(p.id, 'rejected')}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#EF4444]/15 text-[#FCA5A5] border border-[#EF4444]/35 text-xs cursor-pointer"
                      >
                        <X className="w-3.5 h-3.5" />
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
