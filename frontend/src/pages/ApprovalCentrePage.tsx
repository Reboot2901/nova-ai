import { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  OctagonAlert,
  RotateCcw,
  ShieldCheck,
  ShieldX,
  XCircle,
} from 'lucide-react';
import { novaApi } from '../services/api';
import { formatRelativeTime } from '../utils/navigation';

interface ApprovalItem {
  id: string;
  risk_tier: 'read_only' | 'low_impact' | 'sensitive';
  action: string;
  target: string;
  arguments: Record<string, unknown>;
  args_hash: string;
  expected_impact: string;
  agent_id: string;
  status: string;
  expires_at: string;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string;
}

interface EmergencyStopState {
  active: boolean;
  reason: string;
  triggered_by: string;
  triggered_at: string | null;
  cancelled_runs: number;
}

interface ApprovalCentrePageProps {
  emergencyStop: EmergencyStopState | null;
  onEmergencyStopChanged: () => void;
}

export function ApprovalCentrePage({
  emergencyStop,
  onEmergencyStopChanged,
}: ApprovalCentrePageProps) {
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [reason, setReason] = useState('Operator initiated emergency halt');
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await novaApi.listApprovals();
      setApprovals(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to fetch approval requests.');
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleDecision = async (item: ApprovalItem, decision: 'approved' | 'rejected') => {
    setBusyId(item.id);
    setError(null);
    try {
      await novaApi.decideApproval({
        approval_id: item.id,
        decision,
        expected_args_hash: item.args_hash,
      });
      await load();
      onEmergencyStopChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approval decision failed.');
    } finally {
      setBusyId(null);
    }
  };

  const handleTriggerStop = async () => {
    setError(null);
    try {
      await novaApi.activateEmergencyStop(reason);
      await load();
      onEmergencyStopChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to activate Emergency Stop.');
    }
  };

  const handleResumeStop = async () => {
    setError(null);
    try {
      await novaApi.resumeEmergencyStop();
      await load();
      onEmergencyStopChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to resume from Emergency Stop.');
    }
  };

  const pending = approvals.filter((a) => a.status === 'pending');
  const history = approvals.filter((a) => a.status !== 'pending');

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <ShieldCheck className="w-6 h-6 text-[#00D9FF]" />
          NOVA Approval Centre &amp; Global Emergency Stop
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Human-in-the-loop governance for sensitive actions with SHA-256 exact-argument binding,
          single-use replay protection, and instant global kill-switch controls.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3 text-xs text-[#FCA5A5]"
        >
          {error}
        </div>
      )}

      {/* Global Emergency Stop Governance Card */}
      <section
        className={`rounded-2xl p-5 border ${
          emergencyStop?.active
            ? 'bg-[#EF4444]/12 border-[#EF4444]/60'
            : 'nova-glass border-[#EF4444]/25'
        } space-y-3`}
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-1">
            <h2 className="text-sm font-bold text-[#E6F1FF] flex items-center gap-2">
              <OctagonAlert className="w-5 h-5 text-[#EF4444]" />
              Global Emergency Stop:{' '}
              <span className={emergencyStop?.active ? 'text-[#FCA5A5]' : 'text-[#4ADE80]'}>
                {emergencyStop?.active ? 'ACTIVE — AUTOMATION SUSPENDED' : 'STANDBY (OPERATIONAL)'}
              </span>
            </h2>
            <p className="text-xs text-[#94A3B8]">
              Immediately cancels running workflows, pauses active schedules, and blocks new agent
              orchestrations and system launches until manually resumed.
            </p>
          </div>

          {emergencyStop?.active ? (
            <button
              type="button"
              onClick={() => void handleResumeStop()}
              className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-[#22C55E] hover:bg-[#16A34A] text-[#070B14] font-bold text-xs cursor-pointer shrink-0"
            >
              <RotateCcw className="w-4 h-4" />
              Resume Operations Manually
            </button>
          ) : (
            <div className="flex flex-col sm:flex-row gap-2 shrink-0">
              <input
                type="text"
                aria-label="Emergency stop reason"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className="rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
              />
              <button
                type="button"
                onClick={() => void handleTriggerStop()}
                className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-[#EF4444] hover:bg-[#DC2626] text-white font-bold text-xs cursor-pointer shrink-0"
              >
                <ShieldX className="w-4 h-4" />
                Activate Emergency Stop
              </button>
            </div>
          )}
        </div>
        {emergencyStop?.active && (
          <div className="text-[11px] font-mono text-[#FCA5A5]">
            Triggered by {emergencyStop.triggered_by} · Reason: {emergencyStop.reason} · Cancelled
            runs: {emergencyStop.cancelled_runs}
          </div>
        )}
      </section>

      {/* Pending Approvals */}
      <section className="nova-glass rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[#FBBF24] uppercase tracking-wider">
            Pending Human Decisions ({pending.length})
          </h2>
          <span className="text-[11px] text-[#94A3B8]">Agents cannot self-approve</span>
        </div>

        {pending.length === 0 ? (
          <p className="text-xs text-[#94A3B8] py-6 text-center">
            No pending approval requests. Sensitive actions from NOVA Auto or agents appear here.
          </p>
        ) : (
          <div className="space-y-3">
            {pending.map((item) => (
              <div
                key={item.id}
                className="rounded-xl bg-[#070B14]/85 border border-[#F59E0B]/40 p-4 space-y-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-xs font-semibold text-[#E6F1FF]">
                    {item.action} &rarr; <span className="text-[#67E8F9]">{item.target}</span>
                  </div>
                  <div className="flex items-center gap-2 text-[10px] font-mono">
                    <span className="px-2 py-0.5 rounded bg-[#F59E0B]/20 text-[#FDE68A] uppercase">
                      {item.risk_tier.replace('_', ' ')}
                    </span>
                    <span className="text-[#94A3B8]">Agent: {item.agent_id}</span>
                  </div>
                </div>
                <p className="text-xs text-[#94A3B8]">Expected impact: {item.expected_impact}</p>
                <pre className="rounded-lg bg-[#0D1525] border border-slate-800 p-2.5 text-[11px] font-mono text-[#67E8F9] overflow-x-auto">
                  {JSON.stringify(item.arguments, null, 2)}
                </pre>
                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <span className="text-[10px] font-mono text-[#94A3B8]">
                    SHA-256 Binding: {item.args_hash.slice(0, 16)}… · Expires{' '}
                    {new Date(item.expires_at).toLocaleTimeString()}
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={busyId === item.id || Boolean(emergencyStop?.active)}
                      onClick={() => void handleDecision(item, 'approved')}
                      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#22C55E] text-[#070B14] font-semibold text-xs cursor-pointer disabled:opacity-45"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Approve Exact Action
                    </button>
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() => void handleDecision(item, 'rejected')}
                      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#EF4444]/15 text-[#FCA5A5] border border-[#EF4444]/40 font-semibold text-xs cursor-pointer disabled:opacity-45"
                    >
                      <XCircle className="w-3.5 h-3.5" />
                      Reject
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Finalised Approval History */}
      <section className="nova-glass rounded-2xl p-5 space-y-3">
        <h2 className="text-sm font-semibold text-[#E6F1FF]">
          Decision Audit Trail ({history.length})
        </h2>
        {history.length === 0 ? (
          <p className="text-xs text-[#94A3B8]">No completed approval decisions yet.</p>
        ) : (
          <div className="space-y-2">
            {history.slice(0, 15).map((item) => (
              <div
                key={item.id}
                className="rounded-xl bg-[#070B14]/70 border border-slate-800 p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
              >
                <div>
                  <span className="font-semibold text-[#E6F1FF]">{item.action}</span>{' '}
                  <span className="text-[#94A3B8]">&middot; {item.target}</span>
                </div>
                <div className="font-mono text-[10px] text-[#94A3B8]">
                  <span className="uppercase text-[#67E8F9]">{item.status}</span> ·{' '}
                  {item.decided_by || 'system'} · {formatRelativeTime(item.created_at)}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
