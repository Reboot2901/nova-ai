import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Clock, Pause, Play, Plus, ShieldAlert, Sparkles, Trash2, Workflow } from 'lucide-react';
import { novaApi } from '../services/api';
import { formatRelativeTime } from '../utils/navigation';

interface WorkflowItem {
  id: string;
  name: string;
  description: string;
  trigger_type: 'manual' | 'interval' | 'daily_time' | 'event';
  schedule_value: string;
  prompt_template: string;
  assigned_agents: string[];
  approved_tools: string[];
  approval_required: boolean;
  quiet_hours_start: string | null;
  quiet_hours_end: string | null;
  timezone: string;
  status: 'active' | 'paused';
  last_run_at: string | null;
  next_run_at: string | null;
}

interface WorkflowTemplate {
  id: string;
  name: string;
  description: string;
  trigger_type: 'manual' | 'interval' | 'daily_time' | 'event';
  schedule_value: string;
  prompt_template: string;
  assigned_agents: string[];
  approved_tools: string[];
  required_permissions: string[];
  approval_required: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
}

interface WorkflowRunItem {
  id: string;
  workflow_id: string;
  workflow_name: string | null;
  trigger_source: string;
  status: string;
  result_summary: string;
  error_message: string;
  started_at: string;
}

interface AutomationsPageProps {
  timezone: string;
  emergencyStopped: boolean;
  onGovernanceChanged: () => void;
}

export function AutomationsPage({
  timezone,
  emergencyStopped,
  onGovernanceChanged,
}: AutomationsPageProps) {
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [templates, setTemplates] = useState<WorkflowTemplate[]>([]);
  const [runs, setRuns] = useState<WorkflowRunItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [runningId, setRunningId] = useState<string | null>(null);

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [triggerType, setTriggerType] = useState<'manual' | 'interval' | 'daily_time' | 'event'>(
    'daily_time',
  );
  const [scheduleValue, setScheduleValue] = useState('08:00');
  const [promptTemplate, setPromptTemplate] = useState('');
  const [approvalRequired, setApprovalRequired] = useState(false);
  const [quietStart, setQuietStart] = useState('22:00');
  const [quietEnd, setQuietEnd] = useState('07:00');
  const [nlPrompt, setNlPrompt] = useState('');
  const [nlNote, setNlNote] = useState<string | null>(null);
  const [dryRunResult, setDryRunResult] = useState<{
    workflow_name: string;
    planned_steps: string[];
    next_scheduled_run: string | null;
  } | null>(null);

  const load = useCallback(async () => {
    try {
      const [wfRes, tplRes, runRes] = await Promise.all([
        novaApi.listWorkflows(),
        novaApi.listWorkflowTemplates(),
        novaApi.listWorkflowRuns(20),
      ]);
      setWorkflows(wfRes.items);
      setTemplates(tplRes.items);
      setRuns(runRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load workflows.');
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !promptTemplate.trim()) return;
    setError(null);
    try {
      await novaApi.createWorkflow({
        name: name.trim(),
        description: description.trim(),
        trigger_type: triggerType,
        schedule_value: scheduleValue.trim(),
        prompt_template: promptTemplate.trim(),
        assigned_agents: ['nova_auto', 'nova_personal'],
        approved_tools: ['tasks_crud', 'briefing_builder'],
        required_permissions: ['read_tasks'],
        approval_required: approvalRequired,
        quiet_hours_start: quietStart || null,
        quiet_hours_end: quietEnd || null,
        timezone,
      });
      setName('');
      setDescription('');
      setPromptTemplate('');
      await load();
      onGovernanceChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create workflow.');
    }
  };

  const handleInstallTemplate = async (tpl: WorkflowTemplate) => {
    setError(null);
    try {
      await novaApi.createWorkflow({
        name: tpl.name,
        description: tpl.description,
        trigger_type: tpl.trigger_type,
        schedule_value: tpl.schedule_value,
        prompt_template: tpl.prompt_template,
        assigned_agents: tpl.assigned_agents,
        approved_tools: tpl.approved_tools,
        required_permissions: tpl.required_permissions,
        approval_required: tpl.approval_required,
        quiet_hours_start: tpl.quiet_hours_start,
        quiet_hours_end: tpl.quiet_hours_end,
        timezone,
      });
      await load();
      onGovernanceChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to install template.');
    }
  };

  const handleNlTranslate = async () => {
    if (!nlPrompt.trim()) return;
    setError(null);
    setNlNote(null);
    try {
      const prop = await novaApi.parseNaturalLanguageWorkflow(nlPrompt.trim(), timezone);
      setName(prop.name);
      setDescription(prop.description);
      setTriggerType(prop.trigger_type);
      setScheduleValue(prop.schedule_value);
      setPromptTemplate(prop.prompt_template);
      setApprovalRequired(prop.approval_required);
      setQuietStart(prop.quiet_hours_start || '22:00');
      setQuietEnd(prop.quiet_hours_end || '07:00');
      setNlNote(prop.validation_note);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to parse automation description.');
    }
  };

  const handleDryRun = async () => {
    if (!name.trim() || !promptTemplate.trim()) return;
    setError(null);
    try {
      const res = await novaApi.dryRunWorkflow({
        name: name.trim(),
        description: description.trim(),
        trigger_type: triggerType,
        schedule_value: scheduleValue.trim(),
        prompt_template: promptTemplate.trim(),
        assigned_agents: ['nova_auto', 'nova_personal'],
        approved_tools: ['tasks_crud', 'briefing_builder'],
        required_permissions: ['read_tasks'],
        approval_required: approvalRequired,
        quiet_hours_start: quietStart || null,
        quiet_hours_end: quietEnd || null,
        timezone,
      });
      setDryRunResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Dry-run preview failed.');
    }
  };

  const handleRunNow = async (wfId: string) => {
    setRunningId(wfId);
    setError(null);
    try {
      await novaApi.runWorkflowNow(wfId, false);
      await load();
      onGovernanceChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Workflow execution blocked or failed.');
    } finally {
      setRunningId(null);
    }
  };

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <Workflow className="w-6 h-6 text-[#00D9FF]" />
          NOVA Automation Studio — Persistent &amp; Natural-Language Workflows
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Describe automations in natural language, preview with Dry-Run mode, enforce quiet hours,
          HMAC-verified webhooks, and mandatory Approval Centre gates.
        </p>
      </div>

      {/* Natural-Language Automation Creator (Section 32) */}
      <section className="nova-glass rounded-2xl p-4 space-y-2.5">
        <div className="text-xs font-semibold uppercase tracking-wider text-[#67E8F9]">
          Natural-Language Automation Creator
        </div>
        <div className="flex flex-col sm:flex-row gap-2">
          <input
            type="text"
            value={nlPrompt}
            onChange={(e) => setNlPrompt(e.target.value)}
            placeholder='e.g., "Every weekday at 8 AM, check my calendar, list important tasks and prepare a daily briefing"'
            className="flex-1 rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-xs text-[#E6F1FF]"
          />
          <button
            type="button"
            onClick={() => void handleNlTranslate()}
            className="px-4 py-2 rounded-xl bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-semibold cursor-pointer shrink-0"
          >
            Draft Workflow
          </button>
        </div>
        {nlNote && <p className="text-[11px] text-[#86EFAC]">{nlNote}</p>}
      </section>

      {emergencyStopped && (
        <div
          role="alert"
          className="rounded-xl bg-[#EF4444]/15 border border-[#EF4444]/50 p-3.5 text-xs text-[#FCA5A5] flex items-center gap-2.5"
        >
          <ShieldAlert className="w-4 h-4 shrink-0 text-[#EF4444]" />
          Global Emergency Stop is active. All scheduled and manual workflow executions are blocked
          until manually resumed in the Approval Centre or top bar.
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3 text-xs text-[#FCA5A5]"
        >
          {error}
        </div>
      )}

      {/* Proactive Templates */}
      <section className="nova-glass rounded-2xl p-5 space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#67E8F9]">
          <Sparkles className="w-4 h-4" />
          One-Click Proactive Templates
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {templates.map((tpl) => (
            <div
              key={tpl.id}
              className="rounded-xl bg-[#070B14]/80 border border-slate-800 p-3.5 flex flex-col justify-between gap-3"
            >
              <div className="space-y-1">
                <div className="text-xs font-semibold text-[#E6F1FF]">{tpl.name}</div>
                <p className="text-[11px] text-[#94A3B8] leading-relaxed">{tpl.description}</p>
                <div className="text-[10px] font-mono text-[#67E8F9]">
                  {tpl.trigger_type} · {tpl.schedule_value} ·{' '}
                  {tpl.approval_required ? 'Approval Required' : 'Auto Read-Only'}
                </div>
              </div>
              <button
                type="button"
                onClick={() => void handleInstallTemplate(tpl)}
                className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-medium cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                Add Workflow
              </button>
            </div>
          ))}
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Form-based Workflow Builder */}
        <form
          onSubmit={handleCreate}
          className="lg:col-span-5 nova-glass rounded-2xl p-5 space-y-3"
        >
          <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider">
            Workflow Builder
          </h2>
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Workflow name (e.g., Daily Security & Task Briefing)"
            className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
          />
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Short description..."
            className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
          />
          <div className="grid grid-cols-2 gap-2.5">
            <select
              aria-label="Trigger type"
              value={triggerType}
              onChange={(e) =>
                setTriggerType(e.target.value as 'manual' | 'interval' | 'daily_time' | 'event')
              }
              className="rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
            >
              <option value="daily_time">Daily Time (HH:MM)</option>
              <option value="interval">Interval (minutes)</option>
              <option value="manual">Manual Trigger</option>
              <option value="event">Event Hook</option>
            </select>
            <input
              type="text"
              value={scheduleValue}
              onChange={(e) => setScheduleValue(e.target.value)}
              placeholder={triggerType === 'interval' ? '60' : '08:00'}
              className="rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
            />
          </div>
          <textarea
            rows={3}
            required
            value={promptTemplate}
            onChange={(e) => setPromptTemplate(e.target.value)}
            placeholder="Workflow prompt / agent task instructions..."
            className="w-full rounded-xl bg-[#070B14] border border-slate-700 p-2.5 text-xs text-[#E6F1FF]"
          />
          <div className="grid grid-cols-2 gap-2.5">
            <label className="text-[11px] text-[#94A3B8] space-y-1">
              <span>Quiet Hours Start</span>
              <input
                type="time"
                value={quietStart}
                onChange={(e) => setQuietStart(e.target.value)}
                className="w-full rounded-lg bg-[#070B14] border border-slate-700 px-2.5 py-1.5 text-xs text-[#E6F1FF]"
              />
            </label>
            <label className="text-[11px] text-[#94A3B8] space-y-1">
              <span>Quiet Hours End</span>
              <input
                type="time"
                value={quietEnd}
                onChange={(e) => setQuietEnd(e.target.value)}
                className="w-full rounded-lg bg-[#070B14] border border-slate-700 px-2.5 py-1.5 text-xs text-[#E6F1FF]"
              />
            </label>
          </div>
          <label className="flex items-center gap-2 text-xs text-[#E6F1FF] cursor-pointer">
            <input
              type="checkbox"
              checked={approvalRequired}
              onChange={(e) => setApprovalRequired(e.target.checked)}
              className="accent-[#00D9FF]"
            />
            Require human approval in Approval Centre before executing
          </label>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => void handleDryRun()}
              className="py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-[#E6F1FF] font-semibold text-xs cursor-pointer"
            >
              Dry-Run Preview
            </button>
            <button
              type="submit"
              className="py-2.5 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] text-[#070B14] font-semibold text-xs cursor-pointer"
            >
              Save Workflow
            </button>
          </div>
          {dryRunResult && (
            <div className="rounded-xl bg-[#070B14]/85 border border-[#00D9FF]/35 p-3 space-y-1 text-[11px]">
              <div className="font-semibold text-[#67E8F9]">
                Dry-Run Plan ({dryRunResult.workflow_name}) — Zero external changes made
              </div>
              {dryRunResult.planned_steps.map((s) => (
                <div key={s} className="text-[#94A3B8]">
                  {s}
                </div>
              ))}
            </div>
          )}
        </form>

        {/* Active Workflows & Run History */}
        <div className="lg:col-span-7 space-y-4">
          <section className="nova-glass rounded-2xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-[#E6F1FF]">
              Configured Workflows ({workflows.length})
            </h2>
            {workflows.length === 0 ? (
              <p className="text-xs text-[#94A3B8] py-4 text-center">
                No workflows saved yet. Create one or install a proactive template above.
              </p>
            ) : (
              <div className="space-y-2.5">
                {workflows.map((wf) => (
                  <div
                    key={wf.id}
                    className="rounded-xl bg-[#070B14]/80 border border-slate-800 p-3.5 space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-[#E6F1FF] flex items-center gap-2">
                          <span className="truncate">{wf.name}</span>
                          <span
                            className={`text-[10px] font-mono px-2 py-0.5 rounded-full ${
                              wf.status === 'active'
                                ? 'bg-[#22C55E]/15 text-[#4ADE80]'
                                : 'bg-slate-800 text-[#94A3B8]'
                            }`}
                          >
                            {wf.status.toUpperCase()}
                          </span>
                        </div>
                        <div className="text-[11px] text-[#94A3B8] mt-0.5 flex flex-wrap gap-2">
                          <span>
                            {wf.trigger_type}
                            {wf.schedule_value ? ` (${wf.schedule_value})` : ''}
                          </span>
                          {wf.quiet_hours_start && (
                            <span className="inline-flex items-center gap-1">
                              <Clock className="w-3 h-3" />
                              Quiet {wf.quiet_hours_start}–{wf.quiet_hours_end}
                            </span>
                          )}
                          {wf.approval_required && (
                            <span className="text-[#FBBF24]">Approval Gate</span>
                          )}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          disabled={emergencyStopped || runningId === wf.id}
                          onClick={() => void handleRunNow(wf.id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#00D9FF]/15 text-[#67E8F9] border border-[#00D9FF]/35 text-[11px] font-medium cursor-pointer disabled:opacity-45"
                        >
                          <Play className="w-3 h-3" />
                          {runningId === wf.id ? 'Running...' : 'Run'}
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            void novaApi
                              .updateWorkflowStatus(
                                wf.id,
                                wf.status === 'active' ? 'paused' : 'active',
                              )
                              .then(load)
                          }
                          aria-label={wf.status === 'active' ? 'Pause workflow' : 'Resume workflow'}
                          className="p-1.5 rounded-lg bg-slate-800 text-[#94A3B8] hover:text-[#E6F1FF] cursor-pointer"
                        >
                          {wf.status === 'active' ? (
                            <Pause className="w-3.5 h-3.5" />
                          ) : (
                            <Play className="w-3.5 h-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => void novaApi.deleteWorkflow(wf.id).then(load)}
                          aria-label={`Delete ${wf.name}`}
                          className="p-1.5 text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="nova-glass rounded-2xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-[#E6F1FF]">
              Execution Audit History ({runs.length})
            </h2>
            {runs.length === 0 ? (
              <p className="text-xs text-[#94A3B8]">No workflow executions recorded yet.</p>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                {runs.map((r) => (
                  <div
                    key={r.id}
                    className="rounded-xl bg-[#070B14]/75 border border-slate-800 p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[#E6F1FF] truncate">
                        {r.workflow_name || r.workflow_id.slice(0, 8)}
                      </span>
                      <span className="font-mono text-[10px] text-[#67E8F9] shrink-0">
                        {r.status} · {formatRelativeTime(r.started_at)}
                      </span>
                    </div>
                    {r.result_summary && (
                      <p className="text-[11px] text-[#94A3B8] line-clamp-2">{r.result_summary}</p>
                    )}
                    {r.error_message && (
                      <p className="text-[11px] text-[#FCA5A5]">{r.error_message}</p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
