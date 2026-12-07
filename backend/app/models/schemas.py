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


class ModelsResponse(BaseModel):
    default_model: str
    ai_configured: bool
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
    preferred_model: str = Field(default="gemini-3.8-flash", min_length=1, max_length=80)
    max_output_tokens: int = Field(default=2048, ge=256, le=16384)
    temperature: float = Field(default=0.7, ge=0.0, le=1.5)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    animation_intensity: Literal["off", "subtle", "standard", "enhanced"] = "standard"
    reduced_motion: bool = False
    skip_startup_animation: bool = False
    startup_voice_enabled: bool = False
    ambient_particles: bool = True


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
    attachments: list[AttachmentContext] = Field(default_factory=list, max_length=5)


class ChatResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    user_message: MessageRecord
    assistant_message: MessageRecord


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
