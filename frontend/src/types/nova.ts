export type NovaCoreState =
  | 'standby'
  | 'listening'
  | 'thinking'
  | 'speaking'
  | 'executing'
  | 'retrying'
  | 'fallback_active'
  | 'awaiting_approval'
  | 'synchronising'
  | 'connected_remotely'
  | 'success'
  | 'offline'
  | 'error'
  | 'emergency_stopped';

export type ReadinessState =
  | 'online'
  | 'connected'
  | 'active'
  | 'ready'
  | 'local_dev'
  | 'unconfigured'
  | 'offline'
  | 'unavailable'
  | 'error'
  | 'ai_configured'
  | 'connecting'
  | 'ai_operational'
  | 'processing'
  | 'retrying'
  | 'fallback_active'
  | 'service_degraded'
  | 'rate_limited'
  | 'authentication_failed'
  | 'provider_unavailable'
  | 'backend_offline';

export type RoutingMode = 'auto' | 'fast' | 'balanced' | 'advanced' | 'local' | 'manual';

export type NavModuleId =
  | 'command-centre'
  | 'ai-chat'
  | 'voice-assistant'
  | 'my-day'
  | 'ai-agents'
  | 'tasks-reminders'
  | 'calendar'
  | 'email'
  | 'documents'
  | 'vision'
  | 'research'
  | 'cybersecurity'
  | 'learning'
  | 'system-monitor'
  | 'lifestyle'
  | 'automations'
  | 'connected-devices'
  | 'mobile-access'
  | 'memory'
  | 'approval-centre'
  | 'analytics'
  | 'activity-logs'
  | 'security'
  | 'settings';

export interface HealthResponse {
  status: 'ok' | 'degraded';
  service: string;
  version: string;
  environment: string;
  uptime_seconds: number;
  storage_ready: boolean;
  timestamp: string;
}

export interface ReadinessCheck {
  key: string;
  label: string;
  status: ReadinessState;
  display_status: string;
  detail: string;
  phase: number;
}

export interface SystemReadinessResponse {
  overall_status: 'ready' | 'partial' | 'degraded';
  ai_configured: boolean;
  ai_status?: ReadinessState;
  ai_status_label?: string;
  last_ai_success_at?: string | null;
  ai_provider: string;
  default_model: string;
  checked_at: string;
  checks: ReadinessCheck[];
  setup_guidance: string[];
}

export interface ModelCatalogItem {
  id: string;
  label: string;
  provider: string;
  tier: string;
  description: string;
  input_token_limit: number;
  output_token_limit: number;
  recommended: boolean;
  discovered?: boolean;
  supports_generation?: boolean;
  available_for_routing?: boolean;
  availability_status?:
    | 'operational'
    | 'configured'
    | 'degraded'
    | 'rate_limited'
    | 'unavailable'
    | 'unconfigured';
  last_error_code?: string | null;
  last_checked_at?: string | null;
  last_latency_ms?: number | null;
}

export interface ModelsResponse {
  default_model: string;
  ai_configured: boolean;
  discovery_source?: string;
  discovered_at?: string | null;
  models: ModelCatalogItem[];
}

export interface AIProviderStatusItem {
  id: string;
  name: string;
  kind: 'cloud' | 'local';
  enabled: boolean;
  configured: boolean;
  availability: string;
  requires_billing: boolean;
  notes: string;
}

export interface AIDiagnosticsResponse {
  ai_status: ReadinessState;
  ai_status_label: string;
  configured_provider: string;
  api_configured: boolean;
  backend_connected: boolean;
  selected_model: string;
  actual_model_last_used: string | null;
  routing_mode: RoutingMode;
  auto_fallback_enabled: boolean;
  fallback_models: string[];
  last_successful_request: string | null;
  last_failed_request: string | null;
  response_latency_ms: number | null;
  recent_error_code: string | null;
  recent_error_message: string | null;
  retry_count: number;
  fallback_count: number;
  last_token_usage: Record<string, number> | null;
  models_discovered_count: number;
  operational_models_count: number;
  provider_availability: string;
  discovery: {
    discovery_source: string;
    discovered_at: string | null;
    discovered_count: number;
  };
  providers: AIProviderStatusItem[];
  models: ModelCatalogItem[];
}

export interface AITestConnectionResponse {
  ok: boolean;
  ai_status: ReadinessState;
  ai_status_label: string;
  requested_model: string;
  model_used: string | null;
  fallback_used: boolean;
  attempted_models?: string[];
  latency_ms: number;
  token_usage?: Record<string, number> | null;
  error_code: string | null;
  message: string;
}

export interface AgentDefinition {
  id: string;
  name: string;
  role: string;
  description: string;
  status: 'active' | 'planned';
  phase: number;
  permission_tier: 'core' | 'read_only' | 'standard' | 'sensitive';
  allowed_tools: string[];
  max_steps: number;
  timeout_seconds: number;
}

export interface AgentsResponse {
  active_count: number;
  total_count: number;
  agents: AgentDefinition[];
}

export interface UserPreferences {
  preferred_name: string;
  greeting_style: 'professional' | 'warm' | 'minimal';
  tone: 'formal' | 'balanced' | 'casual';
  response_length: 'concise' | 'balanced' | 'detailed';
  ai_provider?: 'gemini' | 'ollama';
  preferred_model: string;
  ai_routing_mode: RoutingMode;
  ai_auto_fallback: boolean;
  ai_fallback_models: string[];
  theme?: 'dark' | 'light';
  proactive_level?: 'minimal' | 'balanced' | 'proactive';
  max_output_tokens: number;
  temperature: number;
  timezone: string;
  animation_intensity: 'off' | 'subtle' | 'standard' | 'enhanced';
  reduced_motion: boolean;
  skip_startup_animation: boolean;
  startup_voice_enabled: boolean;
  ambient_particles: boolean;
  // Phase 2 — NOVA Voice
  voice_enabled: boolean;
  voice_language: string;
  voice_id: string;
  voice_speed: number;
  voice_volume: number;
  voice_muted: boolean;
  voice_auto_speak: boolean;
  voice_continuous_mode: boolean;
  voice_wake_word_enabled: boolean;
  voice_cloud_processing_enabled: boolean;
  voice_silence_timeout_ms: number;
  // Phase 3 — NOVA Memory
  memory_enabled: boolean;
  memory_retention_days: number;
}

export type MemoryCategory =
  | 'preference'
  | 'personal_fact'
  | 'decision'
  | 'learning_goal'
  | 'project'
  | 'routine'
  | 'summary';

export interface AuthStatusResponse {
  auth_mode: 'firebase' | 'local_dev';
  firebase_configured: boolean;
  firebase_enforced: boolean;
  allowlist_configured: boolean;
  user_uid: string;
  user_email: string | null;
  display_name: string;
  mfa_enrolled: boolean;
}

export interface MemoryRecord {
  id: string;
  owner_id: string;
  content: string;
  category: MemoryCategory;
  source: string;
  source_conversation_id: string | null;
  confidence: number;
  embedding_model: string;
  created_at: string;
  updated_at: string;
  expires_at: string | null;
  relevance_score: number | null;
}

export interface MemoryListResponse {
  memory_enabled: boolean;
  retention_days: number;
  total: number;
  items: MemoryRecord[];
}

export interface MemoryExportResponse {
  exported_at: string;
  owner_id: string;
  count: number;
  memories: MemoryRecord[];
}

export interface RecalledMemoryItem {
  id: string;
  category: MemoryCategory;
  content: string;
  relevance_score: number | null;
}

export interface VoiceLanguageOption {
  code: string;
  label: string;
  native_label: string;
}

export interface VoiceOption {
  id: string;
  label: string;
  language: string;
  gender: 'female' | 'male' | 'neutral';
  provider: string;
  style: string;
}

export interface VoiceConfigResponse {
  voice_enabled: boolean;
  cloud_speech_enabled: boolean;
  edge_tts_available: boolean;
  cloud_stt_available: boolean;
  stt_providers: string[];
  tts_providers: string[];
  languages: VoiceLanguageOption[];
  voices: VoiceOption[];
  privacy_notice: string;
}

export interface TranscribeResponse {
  text: string;
  language: string;
  provider: string;
  processing_location: 'local' | 'external';
  duration_ms: number;
  raw_audio_retained: boolean;
}

export interface AttachmentContext {
  filename: string;
  mime_type: string;
  size_bytes: number;
  extracted_text: string | null;
  truncated: boolean;
  processing_status: 'ready' | 'phase_6_pending';
  note: string | null;
}

export interface MessageRecord {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  model: string | null;
  attachments: AttachmentContext[];
  token_usage: Record<string, number> | null;
  latency_ms: number | null;
  error: string | null;
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  model: string;
  message_count: number;
  last_message_preview: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail {
  id: string;
  title: string;
  model: string;
  created_at: string;
  updated_at: string;
  messages: MessageRecord[];
}

export interface ActivityLogItem {
  id: string;
  timestamp: string;
  actor: string;
  agent_id: string;
  action: string;
  status: 'success' | 'error' | 'blocked' | 'info';
  detail: string;
  metadata: Record<string, string | number | boolean | null>;
}

export interface ActivityLogResponse {
  items: ActivityLogItem[];
  total: number;
}

export interface AutonomousActionItem {
  tool: string;
  label: string;
  status: 'success' | 'queued_approval' | 'blocked' | 'offline' | 'info' | 'error';
  detail: string;
  approval_id?: string | null;
  data?: Record<string, unknown> | null;
}

export interface StreamActionEvent {
  intent: string;
  actions: AutonomousActionItem[];
  navigate_to?: NavModuleId | null;
  client_command?: string | null;
  spoken_reply?: string | null;
}

export interface AutonomousExecuteResponse {
  handled: boolean;
  action: string;
  intent: string;
  spoken_reply: string | null;
  full_reply: string | null;
  navigate_to: NavModuleId | null;
  client_command: string | null;
  actions: AutonomousActionItem[];
  data?: Record<string, unknown> | null;
}
