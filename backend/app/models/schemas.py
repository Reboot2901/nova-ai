"""Pydantic v2 request and response schemas for NOVA AI Phase 1."""

from typing import Literal

from pydantic import BaseModel, Field

ReadinessState = Literal[
    "online",
    "connected",
    "active",
    "ready",
    "local_dev",
    "unconfigured",
    "offline",
    "unavailable",
    "error",
    "ai_configured",
    "connecting",
    "ai_operational",
    "processing",
    "retrying",
    "fallback_active",
    "service_degraded",
    "rate_limited",
    "authentication_failed",
    "provider_unavailable",
]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    uptime_seconds: float
    storage_ready: bool
    timestamp: str


class ReadinessCheck(BaseModel):
    key: str
    label: str
    status: ReadinessState
    display_status: str
    detail: str
    phase: int = 1


class SystemReadinessResponse(BaseModel):
    overall_status: Literal["ready", "partial", "degraded"]
    ai_configured: bool
    ai_status: str = "unconfigured"
    ai_status_label: str = "Unconfigured"
    last_ai_success_at: str | None = None
    ai_provider: str
    default_model: str
    checked_at: str
    checks: list[ReadinessCheck]
    setup_guidance: list[str]


class ModelCatalogItem(BaseModel):
    id: str
    label: str
    provider: str
    tier: str
    description: str
    input_token_limit: int
    output_token_limit: int
    recommended: bool = False
    discovered: bool = False
    supports_generation: bool = True
    available_for_routing: bool = True
    availability_status: str = "configured"
    last_error_code: str | None = None
    last_checked_at: str | None = None
    last_latency_ms: int | None = None


class ModelsResponse(BaseModel):
    default_model: str
    ai_configured: bool
    discovery_source: str = "static_fallback"
    discovered_at: str | None = None
    models: list[ModelCatalogItem]


class AgentDefinition(BaseModel):
    id: str
    name: str
    role: str
    description: str
    status: Literal["active", "planned"]
    phase: int
    permission_tier: Literal["core", "read_only", "standard", "sensitive"]
    allowed_tools: list[str]
    max_steps: int
    timeout_seconds: int


class AgentsResponse(BaseModel):
    active_count: int
    total_count: int
    agents: list[AgentDefinition]


class UserPreferences(BaseModel):
    preferred_name: str = Field(default="Operator", min_length=1, max_length=60)
    greeting_style: Literal["professional", "warm", "minimal"] = "professional"
    tone: Literal["formal", "balanced", "casual"] = "balanced"
    response_length: Literal["concise", "balanced", "detailed"] = "concise"
    ai_provider: Literal["gemini", "ollama"] = "gemini"
    preferred_model: str = Field(default="gemini-3.8-flash", min_length=1, max_length=80)
    ai_routing_mode: Literal["auto", "fast", "balanced", "advanced", "local", "manual"] = "auto"
    ai_auto_fallback: bool = True
    ai_fallback_models: list[str] = Field(
        default_factory=lambda: [
            "gemini-3.6-flash",
            "gemini-3.5-flash-lite",
            "gemini-2.5-flash",
            "gemini-3.1-flash-lite",
        ]
    )
    theme: Literal["dark", "light"] = "dark"
    proactive_level: Literal["minimal", "balanced", "proactive"] = "balanced"
    max_output_tokens: int = Field(default=2048, ge=256, le=16384)
    temperature: float = Field(default=0.7, ge=0.0, le=1.5)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    animation_intensity: Literal["off", "subtle", "standard", "enhanced"] = "standard"
    reduced_motion: bool = False
    skip_startup_animation: bool = False
    startup_voice_enabled: bool = False
    ambient_particles: bool = True
    # Phase 2 — NOVA Voice preferences
    voice_enabled: bool = True
    voice_language: str = Field(default="en-US", min_length=2, max_length=16)
    voice_id: str = Field(default="en-US-AriaNeural", min_length=2, max_length=80)
    voice_speed: float = Field(default=1.0, ge=0.6, le=1.8)
    voice_volume: float = Field(default=0.9, ge=0.0, le=1.0)
    voice_muted: bool = False
    voice_auto_speak: bool = True
    voice_continuous_mode: bool = False
    voice_wake_word_enabled: bool = False
    voice_cloud_processing_enabled: bool = True
    voice_silence_timeout_ms: int = Field(default=1800, ge=800, le=5000)
    # Phase 3 — NOVA Memory preferences
    memory_enabled: bool = True
    memory_retention_days: int = Field(default=365, ge=0, le=3650)


MemoryCategory = Literal[
    "preference",
    "personal_fact",
    "decision",
    "learning_goal",
    "project",
    "routine",
    "summary",
]


class AuthStatusResponse(BaseModel):
    auth_mode: Literal["firebase", "local_dev"]
    firebase_configured: bool
    firebase_enforced: bool
    allowlist_configured: bool
    user_uid: str
    user_email: str | None = None
    display_name: str
    mfa_enrolled: bool = False


class MemoryRecord(BaseModel):
    id: str
    owner_id: str
    content: str
    category: MemoryCategory
    source: str
    source_conversation_id: str | None = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    embedding_model: str
    created_at: str
    updated_at: str
    expires_at: str | None = None
    relevance_score: float | None = None


class MemoryCreateRequest(BaseModel):
    content: str = Field(min_length=2, max_length=2000)
    category: MemoryCategory = "personal_fact"
    source: str = Field(default="manual_dashboard", max_length=64)
    source_conversation_id: str | None = Field(default=None, max_length=64)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class MemoryUpdateRequest(BaseModel):
    content: str | None = Field(default=None, min_length=2, max_length=2000)
    category: MemoryCategory | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class MemoryListResponse(BaseModel):
    memory_enabled: bool
    retention_days: int
    total: int
    items: list[MemoryRecord]


class MemoryExportResponse(BaseModel):
    exported_at: str
    owner_id: str
    count: int
    memories: list[MemoryRecord]


class VoiceLanguageOption(BaseModel):
    code: str
    label: str
    native_label: str


class VoiceOption(BaseModel):
    id: str
    label: str
    language: str
    gender: Literal["female", "male", "neutral"]
    provider: str
    style: str


class VoiceConfigResponse(BaseModel):
    voice_enabled: bool
    cloud_speech_enabled: bool
    edge_tts_available: bool
    cloud_stt_available: bool
    stt_providers: list[str]
    tts_providers: list[str]
    languages: list[VoiceLanguageOption]
    voices: list[VoiceOption]
    privacy_notice: str


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    voice_id: str | None = Field(default=None, max_length=80)
    language: str | None = Field(default=None, max_length=16)
    rate: float | None = Field(default=None, ge=0.6, le=1.8)


class TranscribeResponse(BaseModel):
    text: str
    language: str
    provider: str
    processing_location: Literal["local", "external"]
    duration_ms: int
    raw_audio_retained: bool = False


class AttachmentContext(BaseModel):
    filename: str = Field(min_length=1, max_length=160)
    mime_type: str = Field(default="text/plain", max_length=120)
    size_bytes: int = Field(ge=0, le=5_242_880)
    extracted_text: str | None = Field(default=None, max_length=32_000)
    truncated: bool = False
    processing_status: Literal["ready", "phase_6_pending"] = "ready"
    note: str | None = None


class MessageRecord(BaseModel):
    id: str
    conversation_id: str
    role: Literal["user", "assistant", "system"]
    content: str
    model: str | None = None
    attachments: list[AttachmentContext] = Field(default_factory=list)
    token_usage: dict[str, int] | None = None
    latency_ms: int | None = None
    error: str | None = None
    created_at: str


class ConversationSummary(BaseModel):
    id: str
    title: str
    model: str
    message_count: int
    last_message_preview: str | None = None
    created_at: str
    updated_at: str


class ConversationDetail(BaseModel):
    id: str
    title: str
    model: str
    created_at: str
    updated_at: str
    messages: list[MessageRecord]


class CreateConversationRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=80)


class UpdateConversationRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    model: str | None = Field(default=None, max_length=80)


class ChatRequest(BaseModel):
    conversation_id: str | None = Field(default=None, max_length=64)
    message: str = Field(min_length=1, max_length=24_000)
    model: str | None = Field(default=None, max_length=80)
    routing_mode: Literal["auto", "fast", "balanced", "advanced", "local", "manual"] | None = None
    attachments: list[AttachmentContext] = Field(default_factory=list, max_length=5)
    temporary: bool = False
    reuse_last_user_message: bool = False
    autonomous_actions: bool = True
    history: list[dict[str, str]] = Field(default_factory=list, max_length=24)


class ChatResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    user_message: MessageRecord
    assistant_message: MessageRecord
    requested_model: str | None = None
    model_used: str | None = None
    fallback_used: bool = False
    fallback_reason: str | None = None
    retry_count: int = 0


class AITestConnectionRequest(BaseModel):
    model: str | None = Field(default=None, max_length=80)
    allow_fallback: bool = False


class VoiceCommandRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=1000)


class AutonomousExecuteRequest(BaseModel):
    command: str = Field(min_length=1, max_length=4000)
    allow_compound: bool = True


class ActivityLogItem(BaseModel):
    id: str
    timestamp: str
    actor: str
    agent_id: str
    action: str
    status: Literal["success", "error", "blocked", "info"]
    detail: str
    metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class ActivityLogResponse(BaseModel):
    items: list[ActivityLogItem]
    total: int
