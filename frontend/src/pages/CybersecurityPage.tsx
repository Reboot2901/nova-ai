import { useState, type FormEvent } from 'react';
import { Shield, ShieldAlert, ShieldCheck } from 'lucide-react';
import { novaApi } from '../services/api';

export function CybersecurityPage() {
  const [tab, setTab] = useState<'soc' | 'grc'>('soc');
  const [logs, setLogs] = useState(
    '2026-12-07 08:12:10 sshd[4412]: Failed password for invalid user root from 203.0.113.22\n2026-12-07 08:12:41 Security Event 4672: Special privileges assigned to new logon',
  );
  const [logResult, setLogResult] = useState<{
    lines_analyzed: number;
    finding_count: number;
    findings: Array<{
      line: number;
      severity: string;
      title: string;
      mitre_id: string;
      mitre_name: string;
      remediation: string;
    }>;
    extracted_ip_indicators: string[];
    scope_notice: string;
  } | null>(null);

  const [framework, setFramework] = useState('ISO 27001');
  const [policyText, setPolicyText] = useState(
    'All user accounts require MFA and role-based access control. Audit logging is enabled across API servers.',
  );
  const [grcResult, setGrcResult] = useState<{
    framework: string;
    addressed_count: number;
    gap_count: number;
    mappings: Array<{
      control_id: string;
      title: string;
      status: string;
      evidence_required: string;
    }>;
    disclaimer: string;
  } | null>(null);

  const handleAnalyzeLogs = async (e: FormEvent) => {
    e.preventDefault();
    const res = await novaApi.analyzeSecurityLogs(logs);
    setLogResult(res);
  };

  const handleGrcReview = async (e: FormEvent) => {
    e.preventDefault();
    const res = await novaApi.reviewGrcPolicy(policyText, framework);
    setGrcResult(res);
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
            <Shield className="w-6 h-6 text-[#00D9FF]" />
            NOVA Guard — Defensive SOC &amp; GRC
          </h1>
          <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
            Authorised defensive log triage with MITRE ATT&amp;CK mapping and preliminary ISO 27001 /
            SOC 2 / CREST gap reviews.
          </p>
        </div>

        <div className="inline-flex rounded-xl bg-[#0D1525] border border-slate-800 p-1">
          <button
            type="button"
            onClick={() => setTab('soc')}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
              tab === 'soc' ? 'bg-[#00D9FF]/15 text-[#67E8F9]' : 'text-[#94A3B8]'
            }`}
          >
            SOC Log Triage
          </button>
          <button
            type="button"
            onClick={() => setTab('grc')}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
              tab === 'grc' ? 'bg-[#00D9FF]/15 text-[#67E8F9]' : 'text-[#94A3B8]'
            }`}
          >
            GRC Control Mapper
          </button>
        </div>
      </div>

      {tab === 'soc' ? (
        <div className="space-y-4">
          <form onSubmit={handleAnalyzeLogs} className="nova-glass rounded-2xl p-5 space-y-3">
            <label htmlFor="soc-logs" className="block text-xs font-semibold uppercase tracking-wider text-[#67E8F9]">
              Authorised Windows / Linux / Firewall Log Sample
            </label>
            <textarea
              id="soc-logs"
              rows={5}
              value={logs}
              onChange={(e) => setLogs(e.target.value)}
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 p-3 font-mono text-xs text-[#E6F1FF]"
            />
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-[#00D9FF] text-[#070B14] font-semibold text-xs cursor-pointer"
            >
              Run Defensive Triage
            </button>
          </form>

          {logResult && (
            <section className="nova-glass rounded-2xl p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-[#E6F1FF]">
                  {logResult.finding_count} Findings across {logResult.lines_analyzed} Lines
                </span>
                <span className="font-mono text-[#67E8F9]">
                  IPs: {logResult.extracted_ip_indicators.join(', ') || 'None'}
                </span>
              </div>
              {logResult.findings.map((f, idx) => (
                <div key={idx} className="rounded-xl bg-[#070B14]/80 border border-slate-800 p-3.5 space-y-1 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#E6F1FF] flex items-center gap-1.5">
                      <ShieldAlert className="w-4 h-4 text-[#F59E0B]" />
                      Line {f.line}: {f.title}
                    </span>
                    <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-[#00D9FF]/15 text-[#67E8F9]">
                      {f.mitre_id} · {f.mitre_name}
                    </span>
                  </div>
                  <p className="text-[#94A3B8]">Remediation: {f.remediation}</p>
                </div>
              ))}
              <p className="text-[11px] text-[#94A3B8]">{logResult.scope_notice}</p>
            </section>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <form onSubmit={handleGrcReview} className="nova-glass rounded-2xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label htmlFor="grc-policy" className="text-xs font-semibold uppercase tracking-wider text-[#67E8F9]">
                Policy / Control Statement Text
              </label>
              <select
                aria-label="Compliance framework"
                value={framework}
                onChange={(e) => setFramework(e.target.value)}
                className="rounded-lg bg-[#070B14] border border-slate-700 px-3 py-1.5 text-xs text-[#E6F1FF]"
              >
                <option value="ISO 27001">ISO 27001</option>
                <option value="SOC 2">SOC 2</option>
                <option value="CREST">CREST</option>
              </select>
            </div>
            <textarea
              id="grc-policy"
              rows={5}
              value={policyText}
              onChange={(e) => setPolicyText(e.target.value)}
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 p-3 text-xs text-[#E6F1FF]"
            />
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-[#00D9FF] text-[#070B14] font-semibold text-xs cursor-pointer"
            >
              Map Controls &amp; Identify Gaps
            </button>
          </form>

          {grcResult && (
            <section className="nova-glass rounded-2xl p-5 space-y-3">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-[#E6F1FF] flex items-center gap-1.5">
                  <ShieldCheck className="w-4 h-4 text-[#00D9FF]" />
                  {grcResult.framework} Control Review
                </span>
                <span className="text-[#94A3B8]">
                  Addressed: {grcResult.addressed_count} · Gaps: {grcResult.gap_count}
                </span>
              </div>
              <div className="space-y-2">
                {grcResult.mappings.map((m) => (
                  <div key={m.control_id} className="rounded-xl bg-[#070B14]/80 border border-slate-800 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[#E6F1FF]">{m.control_id} — {m.title}</span>
                      <span className="uppercase font-mono text-[10px] text-[#67E8F9]">{m.status}</span>
                    </div>
                    <p className="text-[11px] text-[#94A3B8] mt-1">Evidence: {m.evidence_required}</p>
                  </div>
                ))}
              </div>
              <p className="text-[11px] text-[#FDE68A]">{grcResult.disclaimer}</p>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
