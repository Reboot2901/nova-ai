import type {
  ActivityLogResponse,
  AgentsResponse,
  AIDiagnosticsResponse,
  AITestConnectionResponse,
  AttachmentContext,
  AuthStatusResponse,
  AutonomousActionItem,
  AutonomousExecuteResponse,
  ConversationDetail,
  ConversationSummary,
  HealthResponse,
  MemoryCategory,
  MemoryExportResponse,
  MemoryListResponse,
  MemoryRecord,
  MessageRecord,
  ModelsResponse,
  NavModuleId,
  RecalledMemoryItem,
  RoutingMode,
  StreamActionEvent,
  SystemReadinessResponse,
  TranscribeResponse,
  UserPreferences,
  VoiceConfigResponse,
} from '../types/nova';

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, '') || '';

let tokenProvider: (() => Promise<string | null>) | null = null;

export function setApiTokenProvider(fn: (() => Promise<string | null>) | null): void {
  tokenProvider = fn;
}

async function getAuthHeaders(): Promise<Record<string, string>> {
  if (!tokenProvider) return {};
  try {
    const token = await tokenProvider();
    return token ? { Authorization: `Bearer ${token}` } : {};
  } catch {
    return {};
  }
}

export class NovaApiError extends Error {
  code: string;
  status: number;
  setupHint?: string;
  retryable?: boolean;
  partialContentReceived?: boolean;
  attemptedModels?: string[];

  constructor(
    message: string,
    code = 'API_ERROR',
    status = 500,
    setupHint?: string,
    extra?: { retryable?: boolean; partialContentReceived?: boolean; attemptedModels?: string[] },
  ) {
    super(message);
    this.name = 'NovaApiError';
    this.code = code;
    this.status = status;
    this.setupHint = setupHint;
    this.retryable = extra?.retryable;
    this.partialContentReceived = extra?.partialContentReceived;
    this.attemptedModels = extra?.attemptedModels;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const authHeaders = await getAuthHeaders();
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
        ...authHeaders,
        ...init?.headers,
      },
    });
  } catch {
    throw new NovaApiError(
      'Unable to reach NOVA backend. Verify FastAPI is running on http://127.0.0.1:8000.',
      'BACKEND_UNREACHABLE',
      0,
    );
  }

  if (!response.ok) {
    let code = `HTTP_${response.status}`;
    let message = `Request failed (${response.status})`;
    let setupHint: string | undefined;
    try {
      const body = await response.json();
      if (body?.error) {
        code = body.error.code || code;
        message = body.error.message || message;
        setupHint = body.error.setup_hint;
      }
    } catch {
      // Ignore JSON parse failure on non-JSON responses
    }
    throw new NovaApiError(message, code, response.status, setupHint);
  }

  return (await response.json()) as T;
}

export const novaApi = {
  getHealth: () => requestJson<HealthResponse>('/api/v1/health'),
  getAuthStatus: () => requestJson<AuthStatusResponse>('/api/v1/auth/status'),
  getReadiness: () => requestJson<SystemReadinessResponse>('/api/v1/system/readiness'),
  getModels: (refresh = false) =>
    requestJson<ModelsResponse>(`/api/v1/models${refresh ? '?refresh=true' : ''}`),
  getAiDiagnostics: () => requestJson<AIDiagnosticsResponse>('/api/v1/ai/diagnostics'),
  testAiConnection: (payload: { model?: string; allow_fallback?: boolean } = {}) =>
    requestJson<AITestConnectionResponse>('/api/v1/ai/test-connection', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getAgents: () => requestJson<AgentsResponse>('/api/v1/agents'),
  getPreferences: () => requestJson<UserPreferences>('/api/v1/preferences'),
  savePreferences: (prefs: UserPreferences) =>
    requestJson<UserPreferences>('/api/v1/preferences', {
      method: 'PUT',
      body: JSON.stringify(prefs),
    }),
  listConversations: (query?: string) => {
    const qs = query?.trim() ? `?q=${encodeURIComponent(query.trim())}` : '';
    return requestJson<ConversationSummary[]>(`/api/v1/conversations${qs}`);
  },
  createConversation: (payload: { title?: string; model?: string } = {}) =>
    requestJson<ConversationSummary>('/api/v1/conversations', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getConversation: (id: string) => requestJson<ConversationDetail>(`/api/v1/conversations/${id}`),
  updateConversation: (id: string, payload: { title?: string; model?: string }) =>
    requestJson<ConversationSummary>(`/api/v1/conversations/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteConversation: (id: string) =>
    requestJson<{ deleted: boolean; conversation_id: string }>(`/api/v1/conversations/${id}`, {
      method: 'DELETE',
    }),
  clearConversations: () =>
    requestJson<{ cleared: boolean; deleted_count: number }>('/api/v1/conversations', {
      method: 'DELETE',
    }),
  listMemories: (query?: string, category?: string) => {
    const params = new URLSearchParams();
    if (query?.trim()) params.set('q', query.trim());
    if (category) params.set('category', category);
    const qs = params.toString() ? `?${params.toString()}` : '';
    return requestJson<MemoryListResponse>(`/api/v1/memory${qs}`);
  },
  createMemory: (payload: {
    content: string;
    category: MemoryCategory;
    source?: string;
    source_conversation_id?: string | null;
  }) =>
    requestJson<MemoryRecord>('/api/v1/memory', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateMemory: (id: string, payload: { content?: string; category?: MemoryCategory }) =>
    requestJson<MemoryRecord>(`/api/v1/memory/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteMemory: (id: string) =>
    requestJson<{ deleted: boolean; memory_id: string }>(`/api/v1/memory/${id}`, {
      method: 'DELETE',
    }),
  clearMemories: () =>
    requestJson<{ cleared: boolean; deleted_count: number }>('/api/v1/memory', {
      method: 'DELETE',
    }),
  exportMemories: () => requestJson<MemoryExportResponse>('/api/v1/memory/export'),
  getSystemStatus: () => requestJson<unknown>('/api/v1/system/status'),
  disconnectCompanion: () =>
    requestJson<{ connected: boolean; disconnected_by_user: boolean }>(
      '/api/v1/system/companion/disconnect',
      { method: 'POST' },
    ),
  connectCompanion: () =>
    requestJson<{ connected: boolean; disconnected_by_user: boolean }>(
      '/api/v1/system/companion/connect',
      { method: 'POST' },
    ),
  launchSystemApp: (appId: string, dryRun = false) =>
    requestJson<{ launched: boolean; app_id: string; label: string }>('/api/v1/system/apps/launch', {
      method: 'POST',
      body: JSON.stringify({ app_id: appId, dry_run: dryRun }),
    }),
  searchSystemFiles: (query: string, rootPath?: string) =>
    requestJson<{
      query: string;
      scanned: number;
      matches: Array<{ name: string; path: string; is_dir: boolean; size_bytes: number }>;
    }>('/api/v1/system/files/search', {
      method: 'POST',
      body: JSON.stringify({ query, root_path: rootPath }),
    }),
  detectSystemDuplicates: (path: string) =>
    requestJson<{
      folder: string;
      scanned_files: number;
      duplicate_groups: Array<{ sha256: string; size_bytes: number; files: string[] }>;
    }>('/api/v1/system/files/duplicates', {
      method: 'POST',
      body: JSON.stringify({ path }),
    }),
  runSystemDiagnostics: () =>
    requestJson<{
      findings: Array<{
        severity: string;
        category: string;
        summary: string;
        recommendation: string;
      }>;
    }>('/api/v1/system/diagnostics'),
  // Phase 5 — Personal & Office
  listTasks: (q?: string, status?: string) => {
    const p = new URLSearchParams();
    if (q) p.set('q', q);
    if (status) p.set('status', status);
    return requestJson<{
      total: number;
      items: Array<{
        id: string;
        title: string;
        description: string;
        priority: 'low' | 'medium' | 'high' | 'critical';
        category: string;
        due_at: string | null;
        recurrence: string;
        completed: boolean;
        is_overdue: boolean;
      }>;
    }>(`/api/v1/tasks${p.toString() ? `?${p.toString()}` : ''}`);
  },
  parseAndCreateTask: (text: string) =>
    requestJson('/api/v1/tasks/parse', { method: 'POST', body: JSON.stringify({ text }) }),
  updateTask: (id: string, patch: Record<string, unknown>) =>
    requestJson(`/api/v1/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  deleteTask: (id: string) => requestJson(`/api/v1/tasks/${id}`, { method: 'DELETE' }),
  listReminders: () =>
    requestJson<{
      total: number;
      items: Array<{ id: string; title: string; remind_at: string; timezone: string; status: string }>;
    }>('/api/v1/reminders'),
  createReminder: (payload: { title: string; remind_at: string; timezone: string }) =>
    requestJson('/api/v1/reminders', { method: 'POST', body: JSON.stringify(payload) }),
  deleteReminder: (id: string) => requestJson(`/api/v1/reminders/${id}`, { method: 'DELETE' }),
  getMyDayBriefing: () => requestJson('/api/v1/my-day/briefing'),
  saveReflection: (payload: { wins: string; blockers: string; tomorrow_focus: string }) =>
    requestJson('/api/v1/my-day/reflection', { method: 'PUT', body: JSON.stringify(payload) }),
  getIntegrations: () =>
    requestJson<{
      items: Array<{
        id: string;
        name: string;
        status: string;
        scopes: string[];
        scope_explanation: string;
        oauth_url: string | null;
      }>;
    }>('/api/v1/integrations'),
  disconnectIntegration: (providerId: string) =>
    requestJson(`/api/v1/integrations/${providerId}/disconnect`, { method: 'POST' }),
  getOfficeCalendar: () =>
    requestJson<{ proposals: Array<{ id: string; kind: string; title: string; status: string; payload: Record<string, unknown> }>; drafts: never[] }>(
      '/api/v1/office/calendar',
    ),
  getOfficeEmail: () =>
    requestJson<{ drafts: Array<{ id: string; kind: string; title: string; status: string; payload: Record<string, unknown> }>; proposals: never[] }>(
      '/api/v1/office/email',
    ),
  proposeCalendarEvent: (payload: { title: string; start_iso: string; end_iso: string }) =>
    requestJson('/api/v1/office/calendar/propose', { method: 'POST', body: JSON.stringify(payload) }),
  createEmailDraft: (payload: { to: string; subject: string; body: string }) =>
    requestJson('/api/v1/office/email/draft', { method: 'POST', body: JSON.stringify(payload) }),
  decideOfficeProposal: (id: string, decision: 'approved' | 'rejected') =>
    requestJson(`/api/v1/office/proposals/${id}/decision?decision=${decision}`, { method: 'POST' }),
  // Phase 6 — Multi-Agent Orchestrator, Docs RAG, Guard, Research, Scholar, Life
  runMultiAgent: (prompt: string, documentId?: string, maxSteps = 6) =>
    requestJson<{
      id: string;
      prompt: string;
      assigned_agents: string[];
      tools_invoked: string[];
      status: string;
      elapsed_ms: number;
      result_summary: string;
      steps_taken: number;
    }>('/api/v1/agents/run', {
      method: 'POST',
      body: JSON.stringify({ prompt, document_id: documentId ?? null, max_steps: maxSteps }),
    }),
  listAgentRuns: (limit = 25) =>
    requestJson<{
      total: number;
      items: Array<{
        id: string;
        prompt: string;
        assigned_agents: string[];
        tools_invoked: string[];
        status: string;
        elapsed_ms: number;
        result_summary: string;
      }>;
    }>(`/api/v1/agents/runs?limit=${limit}`),
  toggleAgent: (agentId: string, enabled: boolean) =>
    requestJson<{ agent_id: string; enabled: boolean }>(`/api/v1/agents/${agentId}`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled }),
    }),
  listDocuments: () =>
    requestJson<{
      total: number;
      items: Array<{
        id: string;
        filename: string;
        ext: string;
        size_bytes: number;
        chunk_count: number;
        injection_flagged: boolean;
        external_ai_consented: boolean;
        summary: string;
        created_at: string;
      }>;
    }>('/api/v1/documents'),
  uploadDocument: (file: File, externalAiConsented: boolean) => {
    const form = new FormData();
    form.append('file', file);
    form.append('external_ai_consented', String(externalAiConsented));
    return requestJson('/api/v1/documents/upload', { method: 'POST', body: form });
  },
  deleteDocument: (docId: string) =>
    requestJson<{ deleted: boolean; document_id: string }>(`/api/v1/documents/${docId}`, {
      method: 'DELETE',
    }),
  queryDocuments: (question: string, documentId?: string) =>
    requestJson<{
      question: string;
      match_count: number;
      citations: Array<{
        chunk_id: string;
        filename: string;
        section_ref: string;
        content: string;
        score: number;
        injection_flagged: boolean;
      }>;
      note: string;
    }>('/api/v1/documents/query', {
      method: 'POST',
      body: JSON.stringify({ question, document_id: documentId ?? null }),
    }),
  analyzeSecurityLogs: (logs: string) =>
    requestJson<{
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
    }>('/api/v1/guard/analyze-logs', {
      method: 'POST',
      body: JSON.stringify({ logs }),
    }),
  reviewGrcPolicy: (policyText: string, framework: string) =>
    requestJson<{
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
    }>('/api/v1/guard/grc-review', {
      method: 'POST',
      body: JSON.stringify({ policy_text: policyText, framework }),
    }),
  runResearch: (topic: string) =>
    requestJson<{
      topic: string;
      provider_status: { external_search_configured: boolean; provider: string; note: string };
      retrieved_sources: unknown[];
      evidence_separation: { retrieved_evidence: string; analysis_guidance: string };
    }>('/api/v1/research/query', {
      method: 'POST',
      body: JSON.stringify({ topic }),
    }),
  getScholarTracks: () =>
    requestJson<{
      tracks: Array<{ id: string; name: string; modules: string[] }>;
      flashcards: Array<{
        id: string;
        track_id: string;
        front: string;
        back: string;
        mastery_level: number;
        review_count: number;
      }>;
    }>('/api/v1/scholar/tracks'),
  createFlashcard: (payload: { track_id: string; front: string; back: string }) =>
    requestJson('/api/v1/scholar/flashcards', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  reviewFlashcard: (cardId: string, remembered: boolean) =>
    requestJson(`/api/v1/scholar/flashcards/${cardId}?remembered=${remembered}`, {
      method: 'PATCH',
    }),
  listHabits: () =>
    requestJson<{
      items: Array<{
        id: string;
        name: string;
        category: string;
        frequency: string;
        streak: number;
        last_completed_date: string | null;
      }>;
      disclaimer: string;
    }>('/api/v1/life/habits'),
  createHabit: (payload: { name: string; category: string; frequency: string }) =>
    requestJson('/api/v1/life/habits', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  checkInHabit: (habitId: string) =>
    requestJson(`/api/v1/life/habits/${habitId}/check-in`, { method: 'POST' }),
  deleteHabit: (habitId: string) =>
    requestJson(`/api/v1/life/habits/${habitId}`, { method: 'DELETE' }),
  // Phase 7 — NOVA Auto, Approval Centre & Global Emergency Stop
  listWorkflowTemplates: () =>
    requestJson<{
      items: Array<{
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
      }>;
    }>('/api/v1/workflows/templates'),
  listWorkflows: () =>
    requestJson<{
      total: number;
      items: Array<{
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
      }>;
    }>('/api/v1/workflows'),
  createWorkflow: (payload: Record<string, unknown>) =>
    requestJson('/api/v1/workflows', { method: 'POST', body: JSON.stringify(payload) }),
  updateWorkflowStatus: (workflowId: string, status: 'active' | 'paused') =>
    requestJson(`/api/v1/workflows/${workflowId}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),
  deleteWorkflow: (workflowId: string) =>
    requestJson(`/api/v1/workflows/${workflowId}`, { method: 'DELETE' }),
  runWorkflowNow: (workflowId: string, respectQuietHours = false) =>
    requestJson(`/api/v1/workflows/${workflowId}/run`, {
      method: 'POST',
      body: JSON.stringify({ respect_quiet_hours: respectQuietHours }),
    }),
  listWorkflowRuns: (limit = 25) =>
    requestJson<{
      total: number;
      items: Array<{
        id: string;
        workflow_id: string;
        workflow_name: string | null;
        trigger_source: string;
        status: string;
        result_summary: string;
        error_message: string;
        started_at: string;
      }>;
    }>(`/api/v1/workflows/runs?limit=${limit}`),
  listApprovals: () =>
    requestJson<{
      total: number;
      pending_count: number;
      items: Array<{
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
      }>;
    }>('/api/v1/approvals'),
  decideApproval: (payload: {
    approval_id: string;
    decision: 'approved' | 'rejected';
    expected_args_hash?: string;
  }) =>
    requestJson('/api/v1/approvals/decision', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getEmergencyStop: () =>
    requestJson<{
      active: boolean;
      reason: string;
      triggered_by: string;
      triggered_at: string | null;
      cancelled_runs: number;
    }>('/api/v1/emergency-stop'),
  activateEmergencyStop: (reason: string) =>
    requestJson('/api/v1/emergency-stop', {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
  resumeEmergencyStop: () =>
    requestJson('/api/v1/emergency-stop/resume', { method: 'POST' }),
  // Phase 8 — NOVA Vision, Local AI (Ollama) & Real Analytics
  analyzeVisionImage: (
    imageFile: File | Blob,
    prompt: string,
    mode: 'general' | 'ocr' | 'ui_troubleshoot',
    consentConfirmed: boolean,
  ) => {
    const form = new FormData();
    const filename = imageFile instanceof File ? imageFile.name : 'webcam-snapshot.png';
    form.append('image', imageFile, filename);
    form.append('prompt', prompt);
    form.append('mode', mode);
    form.append('consent_confirmed', String(consentConfirmed));
    return requestJson<{
      analysis: string;
      model: string;
      mode: string;
      filename: string;
      size_bytes: number;
      image_retained_on_disk: boolean;
      latency_ms: number;
    }>('/api/v1/vision/analyze', { method: 'POST', body: form });
  },
  getLocalAiStatus: () =>
    requestJson<{
      available: boolean;
      status_label: string;
      base_url: string;
      models: string[];
      processing_location: 'local';
      hardware_note: string;
    }>('/api/v1/local-ai/status'),
  chatLocalAi: (prompt: string, model: string) =>
    requestJson<{
      reply: string;
      model: string;
      processing_location: 'local';
      latency_ms: number;
    }>('/api/v1/local-ai/chat', {
      method: 'POST',
      body: JSON.stringify({ prompt, model }),
    }),
  getAnalyticsSummary: () =>
    requestJson<{
      productivity: {
        tasks_total: number;
        tasks_completed: number;
        habits_count: number;
        flashcards_count: number;
        reminders_count: number;
      };
      ai_usage: {
        conversations_count: number;
        messages_count: number;
        measured_prompt_tokens: number;
        measured_completion_tokens: number;
        measured_total_tokens: number;
        estimated_cost_usd: number;
        cost_is_estimate: boolean;
        cost_note: string;
      };
      intelligence: {
        agent_runs_total: number;
        agent_runs_success: number;
        agent_success_rate_pct: number | null;
        workflows_total: number;
        workflow_runs_total: number;
        approvals_total: number;
        approvals_pending: number;
        documents_indexed: number;
        memories_stored: number;
      };
      security: {
        security_events_count: number;
        blocked_or_error_events_count: number;
        emergency_stop_active: boolean;
      };
      daily_activity: Array<{ date: string; events: number }>;
    }>('/api/v1/analytics/summary'),
  // V2.0 — Automation Studio, Mobility, Pairing, Sync, Notifications & Voice Commands
  dispatchVoiceCommand: (transcript: string) =>
    requestJson<{
      handled: boolean;
      action: string;
      navigate_to?: string;
      spoken_reply: string | null;
      data?: unknown;
    }>('/api/v1/voice/command', { method: 'POST', body: JSON.stringify({ transcript }) }),
  dryRunWorkflow: (payload: Record<string, unknown>) =>
    requestJson<{
      dry_run: boolean;
      workflow_name: string;
      would_be_blocked_by_emergency_stop: boolean;
      currently_in_quiet_hours: boolean;
      next_scheduled_run: string | null;
      planned_steps: string[];
      external_changes_made: boolean;
    }>('/api/v1/workflows/test', { method: 'POST', body: JSON.stringify(payload) }),
  parseNaturalLanguageWorkflow: (description: string, timezone: string) =>
    requestJson<{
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
      validation_note: string;
    }>('/api/v1/workflows/from-nl', {
      method: 'POST',
      body: JSON.stringify({ description, timezone }),
    }),
  listDevices: () =>
    requestJson<{
      total: number;
      active_count: number;
      items: Array<{
        id: string;
        name: string;
        device_type: string;
        permissions: string[];
        status: string;
        last_active_at: string;
        created_at: string;
        revoked_at: string | null;
      }>;
    }>('/api/v1/devices'),
  getDevicesStatus: () =>
    requestJson<{
      desktop_companion: { status: string; disconnected_by_user: boolean; note: string };
      emergency_stop_active: boolean;
      paired_devices_active: number;
      paired_devices_total: number;
    }>('/api/v1/devices/status'),
  createDevicePairing: (payload: { device_name: string; device_type: string }) =>
    requestJson<{
      pairing_code: string;
      device_name: string;
      device_type: string;
      permissions: string[];
      expires_at: string;
      single_use: boolean;
      qr_payload: string;
      security_note: string;
    }>('/api/v1/devices/pair', { method: 'POST', body: JSON.stringify(payload) }),
  verifyDevicePairing: (pairingCode: string) =>
    requestJson<{ id: string; name: string; device_type: string }>('/api/v1/devices/verify', {
      method: 'POST',
      body: JSON.stringify({ pairing_code: pairingCode }),
    }),
  revokeDevice: (deviceId: string) =>
    requestJson('/api/v1/devices/revoke', {
      method: 'POST',
      body: JSON.stringify({ device_id: deviceId }),
    }),
  getSyncStatus: () =>
    requestJson<{
      sync_ready: boolean;
      active_devices: number;
      synced_events_count: number;
      last_synced_at: string | null;
      conflict_count: number;
      sensitive_replay_blocked: boolean;
      note: string;
    }>('/api/v1/sync/status'),
  pushSyncEvents: (deviceId: string, events: Array<Record<string, unknown>>) =>
    requestJson<{
      synced_at: string;
      applied: number;
      duplicates_ignored: number;
      conflicts: unknown[];
      blocked_sensitive: unknown[];
    }>('/api/v1/sync/push', {
      method: 'POST',
      body: JSON.stringify({ device_id: deviceId, events }),
    }),
  listNotifications: () =>
    requestJson<{
      total: number;
      unread_count: number;
      items: Array<{
        id: string;
        category: string;
        priority: string;
        title: string;
        body: string;
        privacy_safe_preview: string;
        action_module: string;
        is_read: boolean;
        created_at: string;
      }>;
    }>('/api/v1/notifications'),
  createNotification: (payload: {
    category: string;
    priority: string;
    title: string;
    body: string;
    action_module: string;
  }) => requestJson('/api/v1/notifications', { method: 'POST', body: JSON.stringify(payload) }),
  markNotificationRead: (id: string) =>
    requestJson(`/api/v1/notifications/${id}/read`, { method: 'POST' }),
  deleteNotification: (id: string) =>
    requestJson(`/api/v1/notifications/${id}`, { method: 'DELETE' }),
  getSecurityEvents: () =>
    requestJson<{ total: number; items: Array<Record<string, unknown>> }>('/api/v1/security/events'),
  deleteMessage: (conversationId: string, messageId: string) =>
    requestJson<{ deleted: boolean; conversation_id: string; message_id: string }>(
      `/api/v1/conversations/${conversationId}/messages/${messageId}`,
      { method: 'DELETE' },
    ),
  getVoiceConfig: () => requestJson<VoiceConfigResponse>('/api/v1/voice/config'),
  transcribeAudio: (audioBlob: Blob, language: string) => {
    const form = new FormData();
    const ext = audioBlob.type.includes('ogg')
      ? 'ogg'
      : audioBlob.type.includes('wav')
        ? 'wav'
        : 'webm';
    form.append('audio', audioBlob, `recording.${ext}`);
    form.append('language', language);
    return requestJson<TranscribeResponse>('/api/v1/voice/transcribe', {
      method: 'POST',
      body: form,
    });
  },
  speakText: async (
    payload: { text: string; voice_id?: string; language?: string; rate?: number },
    signal?: AbortSignal,
  ): Promise<{ blob: Blob; provider: string; voiceId: string }> => {
    const authHeaders = await getAuthHeaders();
    let response: Response;
    try {
      response = await fetch(`${API_BASE}/api/v1/voice/speak`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'audio/mpeg', ...authHeaders },
        body: JSON.stringify(payload),
        signal,
      });
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        throw err;
      }
      throw new NovaApiError('Unable to reach NOVA voice synthesis endpoint.', 'BACKEND_UNREACHABLE', 0);
    }
    if (!response.ok) {
      let code = `HTTP_${response.status}`;
      let message = `Speech synthesis failed (${response.status})`;
      try {
        const body = await response.json();
        if (body?.error) {
          code = body.error.code || code;
          message = body.error.message || message;
        }
      } catch {
        // Ignore parse error
      }
      throw new NovaApiError(message, code, response.status);
    }
    const blob = await response.blob();
    return {
      blob,
      provider: response.headers.get('X-Voice-Provider') || 'edge-tts',
      voiceId: response.headers.get('X-Voice-Id') || payload.voice_id || 'en-US-AriaNeural',
    };
  },
  previewAttachment: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return requestJson<AttachmentContext>('/api/v1/attachments/preview', {
      method: 'POST',
      body: form,
    });
  },
  getActivity: (limit = 50) => requestJson<ActivityLogResponse>(`/api/v1/activity?limit=${limit}`),
  executeAutonomousCommand: (command: string, allowCompound = true) =>
    requestJson<AutonomousExecuteResponse>('/api/v1/autonomous/execute', {
      method: 'POST',
      body: JSON.stringify({ command, allow_compound: allowCompound }),
    }),
  activateAutonomousRoutines: () =>
    requestJson<{
      activated: Array<{ id: string; name: string; schedule_value: string }>;
      already_active: string[];
      message: string;
    }>('/api/v1/autonomous/activate-routines', { method: 'POST' }),
};

export interface StreamStatusEvent {
  state: 'retrying' | 'fallback' | 'connecting';
  model?: string;
  attempt?: number;
  max_attempts?: number;
  delay_ms?: number;
  from_model?: string;
  to_model?: string;
  reason?: string;
}

export interface StreamHandlers {
  onMeta?: (meta: {
    conversation_id: string;
    conversation_title: string;
    model: string;
    requested_model?: string;
    routing_mode?: RoutingMode;
    temporary?: boolean;
    user_message?: MessageRecord;
    recalled_memories?: RecalledMemoryItem[];
    remember_suggestion?: string | null;
  }) => void;
  onStatus?: (status: StreamStatusEvent) => void;
  onAction?: (actionEvent: StreamActionEvent) => void;
  onDelta: (text: string, model?: string) => void;
  onDone: (payload: {
    conversation_id: string;
    conversation_title: string;
    temporary?: boolean;
    requested_model?: string;
    model_used?: string;
    fallback_used?: boolean;
    fallback_reason?: string | null;
    retry_count?: number;
    spoken_reply?: string | null;
    navigate_to?: NavModuleId | null;
    client_command?: string | null;
    actions?: AutonomousActionItem[];
    assistant_message: MessageRecord | null;
    stopped?: boolean;
  }) => void;
  onError: (err: NovaApiError) => void;
}

async function consumeSseStream(
  url: string,
  init: RequestInit,
  handlers: StreamHandlers,
): Promise<void> {
  const authHeaders = await getAuthHeaders();
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${url}`, {
      ...init,
      headers: {
        ...authHeaders,
        ...init.headers,
      },
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      return;
    }
    handlers.onError(
      new NovaApiError(
        'Cannot connect to NOVA backend for streaming. Ensure FastAPI is running.',
        'BACKEND_UNREACHABLE',
        0,
      ),
    );
    return;
  }

  if (!response.ok || !response.body) {
    let message = `Streaming request failed (${response.status})`;
    let code = `HTTP_${response.status}`;
    let setupHint: string | undefined;
    try {
      const body = await response.json();
      if (body?.error) {
        message = body.error.message || message;
        code = body.error.code || code;
        setupHint = body.error.setup_hint;
      }
    } catch {
      // Ignore parse failure
    }
    handlers.onError(new NovaApiError(message, code, response.status, setupHint));
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const dispatchEventBlock = (block: string) => {
    const lines = block.split(/\r?\n/);
    let eventName = 'message';
    const dataLines: string[] = [];
    for (const line of lines) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (!dataLines.length) return;
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(dataLines.join('\n')) as Record<string, unknown>;
    } catch {
      return;
    }

    if (eventName === 'meta') {
      handlers.onMeta?.(
        parsed as {
          conversation_id: string;
          conversation_title: string;
          model: string;
          requested_model?: string;
          routing_mode?: RoutingMode;
          user_message?: MessageRecord;
        },
      );
    } else if (eventName === 'status') {
      handlers.onStatus?.(parsed as unknown as StreamStatusEvent);
    } else if (eventName === 'action') {
      handlers.onAction?.(parsed as unknown as StreamActionEvent);
    } else if (eventName === 'delta') {
      if (typeof parsed.text === 'string') {
        handlers.onDelta(parsed.text, typeof parsed.model === 'string' ? parsed.model : undefined);
      }
    } else if (eventName === 'done') {
      handlers.onDone(
        parsed as {
          conversation_id: string;
          conversation_title: string;
          requested_model?: string;
          model_used?: string;
          fallback_used?: boolean;
          fallback_reason?: string | null;
          retry_count?: number;
          assistant_message: MessageRecord | null;
          stopped?: boolean;
        },
      );
    } else if (eventName === 'error') {
      handlers.onError(
        new NovaApiError(
          String(parsed.message || 'Streaming error occurred'),
          String(parsed.code || 'STREAM_ERROR'),
          500,
          typeof parsed.setup_hint === 'string' ? parsed.setup_hint : undefined,
          {
            retryable: typeof parsed.retryable === 'boolean' ? parsed.retryable : true,
            partialContentReceived: Boolean(parsed.partial_content_received),
            attemptedModels: Array.isArray(parsed.attempted_models)
              ? (parsed.attempted_models as string[])
              : undefined,
          },
        ),
      );
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() ?? '';
      for (const block of parts) {
        if (block.trim()) dispatchEventBlock(block);
      }
    }
    if (buffer.trim()) {
      dispatchEventBlock(buffer);
    }
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      return;
    }
    handlers.onError(
      new NovaApiError('Connection interrupted during streaming.', 'STREAM_INTERRUPTED', 0),
    );
  } finally {
    reader.releaseLock();
  }
}

export async function streamChat(
  payload: {
    conversation_id?: string | null;
    message: string;
    model?: string;
    routing_mode?: RoutingMode;
    attachments?: AttachmentContext[];
    temporary?: boolean;
    reuse_last_user_message?: boolean;
    autonomous_actions?: boolean;
    history?: Array<{ role: string; content: string }>;
  },
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  await consumeSseStream(
    '/api/v1/chat/stream',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(payload),
      signal,
    },
    handlers,
  );
}

export async function streamRegenerate(
  conversationId: string,
  model: string | undefined,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const qs = model ? `?model=${encodeURIComponent(model)}` : '';
  await consumeSseStream(
    `/api/v1/conversations/${conversationId}/regenerate${qs}`,
    {
      method: 'POST',
      headers: { Accept: 'text/event-stream' },
      signal,
    },
    handlers,
  );
}
