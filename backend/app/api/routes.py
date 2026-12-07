"""Versioned REST & SSE API routes (/api/v1) for NOVA AI (Phases 1–3)."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse

from app.agents.registry import NOVA_AGENTS
from app.core.config import ALLOWED_MODEL_IDS, SUPPORTED_GEMINI_MODELS, Settings
from app.models.schemas import (
    ActivityLogResponse,
    AgentsResponse,
    AttachmentContext,
    AuthStatusResponse,
    ChatRequest,
    ChatResponse,
    ConversationDetail,
    ConversationSummary,
    CreateConversationRequest,
    HealthResponse,
    MemoryCreateRequest,
    MemoryExportResponse,
    MemoryListResponse,
    MemoryRecord,
    MemoryUpdateRequest,
    MessageRecord,
    ModelCatalogItem,
    ModelsResponse,
    ReadinessCheck,
    SpeakRequest,
    SystemReadinessResponse,
    TranscribeResponse,
    UpdateConversationRequest,
    UserPreferences,
    VoiceConfigResponse,
)
from app.security.auth import AuthenticatedUser, AuthService, get_auth_service, get_current_user
from app.services.attachments import process_attachment
from app.services.gemini_service import GeminiService, NovaAIError
from app.services.memory_service import (
    MemoryService,
    compute_expiry_iso,
    extract_remember_suggestion,
    validate_memory_safety,
)
from app.services.storage import NovaStorage, utc_now_iso
from app.services.voice_service import MAX_AUDIO_BYTES, VoiceService

router = APIRouter(prefix="/api/v1", tags=["NOVA API v1"])


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_storage(request: Request) -> NovaStorage:
    return request.app.state.storage


def get_gemini(request: Request) -> GeminiService:
    return request.app.state.gemini


def get_voice(request: Request) -> VoiceService:
    return request.app.state.voice


def get_memory(request: Request) -> MemoryService:
    return request.app.state.memory


def _derive_conversation_title(message: str) -> str:
    cleaned = " ".join(message.strip().split())
    if len(cleaned) <= 52:
        return cleaned or "New Conversation"
    return cleaned[:49].rstrip() + "..."


def _sse_event(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


@router.get("/health", response_model=HealthResponse)
async def health_check(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    storage: NovaStorage = Depends(get_storage),
) -> HealthResponse:
    storage_ok = storage.ping()
    uptime = round(time.monotonic() - request.app.state.started_at, 2)
    return HealthResponse(
        status="ok" if storage_ok else "degraded",
        service=settings.nova_app_name,
        version=settings.nova_version,
        environment=settings.nova_env,
        uptime_seconds=uptime,
        storage_ready=storage_ok,
        timestamp=utc_now_iso(),
    )


@router.get("/auth/status", response_model=AuthStatusResponse)
async def auth_status(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    auth: AuthService = Depends(get_auth_service),
) -> AuthStatusResponse:
    if auth.is_firebase_enforced:
        user = auth.authenticate_request(request)
    else:
        user = AuthenticatedUser(
            uid="local_operator",
            email="local@nova.dev",
            display_name="Local Operator",
            auth_mode="local_dev",
        )
    return AuthStatusResponse(
        auth_mode=user.auth_mode,  # type: ignore[arg-type]
        firebase_configured=auth.is_firebase_ready,
        firebase_enforced=auth.is_firebase_enforced,
        allowlist_configured=bool(settings.allowed_user_emails_set),
        user_uid=user.uid,
        user_email=user.email,
        display_name=user.display_name,
        mfa_enrolled=user.mfa_enrolled,
    )


@router.get("/system/readiness", response_model=SystemReadinessResponse)
async def system_readiness(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    auth: AuthService = Depends(get_auth_service),
) -> SystemReadinessResponse:
    storage_ok = storage.ping()
    ai_ok = gemini.is_configured
    prefs = storage.get_preferences(default_model=settings.nova_default_model)
    mem_count = storage.count_memories() if storage_ok else 0
    companion = request.app.state.companion
    companion_ok = await companion.ping()
    active_agents = sum(1 for a in NOVA_AGENTS if a.status == "active")
    total_agents = len(NOVA_AGENTS)

    setup_guidance: list[str] = []
    if not ai_ok:
        setup_guidance.append(
            "Set GEMINI_API_KEY in backend/.env (key from https://aistudio.google.com/apikey) "
            "and restart the backend to enable live AI responses."
        )
    if not auth.is_firebase_ready:
        setup_guidance.append(
            "Firebase Auth & Firestore are unconfigured; running in single-user local dev mode "
            "with owner-scoped SQLite storage. Set FIREBASE_PROJECT_ID and credentials (or "
            "Firebase Emulator Suite) to enforce Firebase ID token auth."
        )

    checks = [
        ReadinessCheck(
            key="core_intelligence",
            label="Core Intelligence",
            status="online",
            display_status="Online",
            detail=(
                f"FastAPI {settings.nova_version} active on "
                f"{settings.nova_host}:{settings.nova_port}"
            ),
            phase=1,
        ),
        ReadinessCheck(
            key="ai_provider",
            label="AI Provider (Gemini)",
            status="connected" if ai_ok else "unconfigured",
            display_status="Configured" if ai_ok else "Unconfigured",
            detail=(
                f"Gemini SDK ready via {settings.gemini_key_source} "
                f"(default: {settings.nova_default_model})"
                if ai_ok
                else "Missing GEMINI_API_KEY in backend/.env"
            ),
            phase=1,
        ),
        ReadinessCheck(
            key="voice_engine",
            label="Voice Engine (Phase 2)",
            status="ready" if prefs.voice_enabled else "offline",
            display_status=(
                "Ready (Edge TTS + STT)"
                if (prefs.voice_enabled and prefs.voice_cloud_processing_enabled)
                else "Browser Only"
                if prefs.voice_enabled
                else "Disabled"
            ),
            detail=(
                f"Language: {prefs.voice_language} · Voice: {prefs.voice_id} · Zero audio retention"
                if prefs.voice_enabled
                else "Voice features disabled by user in Settings"
            ),
            phase=2,
        ),
        ReadinessCheck(
            key="memory",
            label="NOVA Memory (Phase 3)",
            status=(
                "error"
                if not storage_ok
                else "active"
                if prefs.memory_enabled
                else "offline"
            ),
            display_status=(
                "Unavailable"
                if not storage_ok
                else f"Active ({mem_count} saved)"
                if prefs.memory_enabled
                else "Disabled"
            ),
            detail=(
                "Semantic + long-term memory active (owner-scoped SQLite; Firestore rules ready)"
                if (storage_ok and prefs.memory_enabled)
                else "Memory retrieval disabled by user privacy settings"
                if storage_ok
                else "Unable to access local SQLite database"
            ),
            phase=3,
        ),
        ReadinessCheck(
            key="authentication",
            label="Authentication (Phase 3)",
            status="active" if auth.is_firebase_ready else "local_dev",
            display_status=(
                "Firebase Auth Active"
                if auth.is_firebase_ready
                else "Local Dev (Unconfigured)"
            ),
            detail=(
                f"Firebase Admin verifying ID tokens for {settings.firebase_project_id}"
                if auth.is_firebase_ready
                else "Firebase credentials not configured; local loopback single-user mode active"
            ),
            phase=3,
        ),
        ReadinessCheck(
            key="agent_network",
            label="Agent Network",
            status="ready",
            display_status=f"Active ({active_agents}/{total_agents})",
            detail="NOVA Core online; 11 specialised agents scheduled across Phases 4–8",
            phase=1,
        ),
        ReadinessCheck(
            key="system_companion",
            label="System Companion (Phase 4)",
            status="connected" if companion_ok else "offline",
            display_status=(
                "Connected"
                if companion_ok
                else "Disconnected"
                if companion.is_disconnected
                else "Offline"
            ),
            detail=(
                f"Loopback Windows companion active on {companion.base_url}"
                if companion_ok
                else "Disconnected by user in System Monitor"
                if companion.is_disconnected
                else "Start scripts/start-companion.ps1 for live Windows telemetry"
            ),
            phase=4,
        ),
        ReadinessCheck(
            key="security_layer",
            label="Security Layer",
            status="active",
            display_status="Active",
            detail=(
                f"CORS restricted, rate limit {settings.nova_rate_limit_per_minute}/min, "
                "memory secret/poisoning guards & secret redaction enabled"
            ),
            phase=1,
        ),
    ]

    overall: str = "ready"
    if not storage_ok:
        overall = "degraded"
    elif not ai_ok:
        overall = "partial"

    return SystemReadinessResponse(
        overall_status=overall,  # type: ignore[arg-type]
        ai_configured=ai_ok,
        ai_provider="Google Gemini (google-genai)",
        default_model=settings.nova_default_model,
        checked_at=utc_now_iso(),
        checks=checks,
        setup_guidance=setup_guidance,
    )


@router.get("/models", response_model=ModelsResponse)
async def list_models(
    settings: Settings = Depends(get_app_settings),
    gemini: GeminiService = Depends(get_gemini),
) -> ModelsResponse:
    return ModelsResponse(
        default_model=settings.nova_default_model,
        ai_configured=gemini.is_configured,
        models=[ModelCatalogItem(**m.to_dict()) for m in SUPPORTED_GEMINI_MODELS],
    )


@router.get("/agents", response_model=AgentsResponse)
async def list_agents() -> AgentsResponse:
    active_count = sum(1 for a in NOVA_AGENTS if a.status == "active")
    return AgentsResponse(
        active_count=active_count,
        total_count=len(NOVA_AGENTS),
        agents=list(NOVA_AGENTS),
    )


@router.get("/preferences", response_model=UserPreferences)
async def get_preferences(
    storage: NovaStorage = Depends(get_storage),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> UserPreferences:
    return storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)


@router.put("/preferences", response_model=UserPreferences)
async def update_preferences(
    prefs: UserPreferences,
    storage: NovaStorage = Depends(get_storage),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> UserPreferences:
    if prefs.preferred_model not in ALLOWED_MODEL_IDS:
        prefs.preferred_model = settings.nova_default_model
    saved = storage.save_preferences(prefs, owner_id=user.uid)
    storage.log_activity(
        action="preferences.updated",
        detail=(
            f"Updated preferences (model={saved.preferred_model}, "
            f"memory_enabled={saved.memory_enabled}, voice_enabled={saved.voice_enabled})"
        ),
        status="success",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"model": saved.preferred_model, "memory_enabled": saved.memory_enabled},
    )
    return saved


# --- NOVA Memory Endpoints (Phase 3) ---


@router.get("/memory", response_model=MemoryListResponse)
async def list_or_search_memories(
    q: str | None = Query(default=None, max_length=240),
    category: str | None = Query(default=None, max_length=32),
    storage: NovaStorage = Depends(get_storage),
    memory_svc: MemoryService = Depends(get_memory),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> MemoryListResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    candidates = storage.list_memories_with_vectors(owner_id=user.uid, category=category)

    if q and q.strip():
        # Combine semantic ranking with substring matches for intuitive dashboard search
        ranked = await memory_svc.rank_memories(
            query=q.strip(),
            candidates=candidates,
            prefs=prefs.model_copy(update={"memory_enabled": True}),
            top_k=50,
            min_score=0.14,
        )
        ranked_ids = {m.id for m in ranked}
        needle = q.strip().lower()
        for rec, _ in candidates:
            if rec.id not in ranked_ids and needle in rec.content.lower():
                ranked.append(rec.model_copy(update={"relevance_score": 0.5}))
        items = ranked
    else:
        items = [rec for rec, _ in candidates]

    return MemoryListResponse(
        memory_enabled=prefs.memory_enabled,
        retention_days=prefs.memory_retention_days,
        total=len(items),
        items=items,
    )


@router.post("/memory", response_model=MemoryRecord, status_code=201)
async def create_memory(
    payload: MemoryCreateRequest,
    storage: NovaStorage = Depends(get_storage),
    memory_svc: MemoryService = Depends(get_memory),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> MemoryRecord:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    if not prefs.memory_enabled:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "MEMORY_DISABLED",
                "message": "NOVA Memory is currently disabled in Settings.",
            },
        )
    try:
        validate_memory_safety(payload.content)
    except NovaAIError as err:
        storage.log_activity(
            action="memory.blocked",
            detail=f"Rejected unsafe memory ({err.code})",
            status="blocked",
            actor=user.email or user.uid,
            owner_id=user.uid,
            metadata={"error_code": err.code},
        )
        raise HTTPException(
            status_code=err.status_code,
            detail={"code": err.code, "message": err.message},
        ) from err

    embedding, emb_model = await memory_svc.generate_embedding(payload.content)
    expires_at = compute_expiry_iso(prefs.memory_retention_days)
    record = storage.create_memory(
        owner_id=user.uid,
        content=payload.content,
        category=payload.category,
        source=payload.source,
        source_conversation_id=payload.source_conversation_id,
        confidence=payload.confidence,
        embedding_model=emb_model,
        embedding=embedding,
        expires_at=expires_at,
    )
    storage.log_activity(
        action="memory.created",
        detail=f"Saved approved memory [{record.category}] ({emb_model})",
        status="success",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"memory_id": record.id, "category": record.category},
    )
    return record


@router.get("/memory/export", response_model=MemoryExportResponse)
async def export_memories(
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> MemoryExportResponse:
    rows = storage.list_memories_with_vectors(owner_id=user.uid)
    items = [rec for rec, _ in rows]
    storage.log_activity(
        action="memory.exported",
        detail=f"Exported {len(items)} memories",
        status="info",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"count": len(items)},
    )
    return MemoryExportResponse(
        exported_at=utc_now_iso(),
        owner_id=user.uid,
        count=len(items),
        memories=items,
    )


@router.patch("/memory/{memory_id}", response_model=MemoryRecord)
async def update_memory(
    memory_id: str,
    payload: MemoryUpdateRequest,
    storage: NovaStorage = Depends(get_storage),
    memory_svc: MemoryService = Depends(get_memory),
    user: AuthenticatedUser = Depends(get_current_user),
) -> MemoryRecord:
    embedding: list[float] | None = None
    emb_model: str | None = None
    if payload.content is not None:
        try:
            validate_memory_safety(payload.content)
        except NovaAIError as err:
            raise HTTPException(
                status_code=err.status_code,
                detail={"code": err.code, "message": err.message},
            ) from err
        embedding, emb_model = await memory_svc.generate_embedding(payload.content)

    updated = storage.update_memory(
        memory_id,
        owner_id=user.uid,
        content=payload.content,
        category=payload.category,
        confidence=payload.confidence,
        embedding_model=emb_model,
        embedding=embedding,
    )
    if not updated:
        raise HTTPException(
            status_code=404,
            detail={"code": "MEMORY_NOT_FOUND", "message": "Memory not found."},
        )
    storage.log_activity(
        action="memory.updated",
        detail=f"Updated memory {memory_id}",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"memory_id": memory_id},
    )
    return updated


@router.delete("/memory/{memory_id}")
async def delete_memory(
    memory_id: str,
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, bool | str]:
    deleted = storage.delete_memory(memory_id, owner_id=user.uid)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail={"code": "MEMORY_NOT_FOUND", "message": "Memory not found."},
        )
    storage.log_activity(
        action="memory.deleted",
        detail=f"Permanently deleted memory {memory_id} and its embedding vector",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"memory_id": memory_id},
    )
    return {"deleted": True, "memory_id": memory_id}


@router.delete("/memory")
async def clear_all_memories(
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, int | bool]:
    count = storage.delete_all_memories(owner_id=user.uid)
    storage.log_activity(
        action="memory.cleared",
        detail=f"Cleared {count} memories and vectors",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"deleted_count": count},
    )
    return {"cleared": True, "deleted_count": count}


# --- Conversations & Messages ---


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[ConversationSummary]:
    return storage.list_conversations(query=q, limit=limit, owner_id=user.uid)


@router.post("/conversations", response_model=ConversationSummary, status_code=201)
async def create_conversation(
    payload: CreateConversationRequest,
    storage: NovaStorage = Depends(get_storage),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ConversationSummary:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    model = (
        payload.model
        if payload.model in ALLOWED_MODEL_IDS
        else prefs.preferred_model or settings.nova_default_model
    )
    conv = storage.create_conversation(
        title=payload.title or "New Conversation", model=model, owner_id=user.uid
    )
    storage.log_activity(
        action="conversation.created",
        detail=f"Created conversation '{conv.title}'",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"conversation_id": conv.id, "model": conv.model},
    )
    return conv


@router.delete("/conversations")
async def clear_all_conversations(
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, int | bool]:
    count = storage.delete_all_conversations(owner_id=user.uid)
    storage.log_activity(
        action="conversations.cleared",
        detail=f"Cleared {count} conversations from history",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"deleted_count": count},
    )
    return {"cleared": True, "deleted_count": count}


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: str,
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ConversationDetail:
    conv = storage.get_conversation(conversation_id, owner_id=user.uid)
    if not conv:
        raise HTTPException(
            status_code=404,
            detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
        )
    return conv


@router.patch("/conversations/{conversation_id}", response_model=ConversationSummary)
async def update_conversation(
    conversation_id: str,
    payload: UpdateConversationRequest,
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ConversationSummary:
    if payload.model is not None and payload.model not in ALLOWED_MODEL_IDS:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_MODEL", "message": f"Unsupported model '{payload.model}'."},
        )
    updated = storage.update_conversation(
        conversation_id, title=payload.title, model=payload.model, owner_id=user.uid
    )
    if not updated:
        raise HTTPException(
            status_code=404,
            detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
        )
    storage.log_activity(
        action="conversation.updated",
        detail=f"Updated conversation '{updated.title}'",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"conversation_id": updated.id},
    )
    return updated


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, bool | str]:
    deleted = storage.delete_conversation(conversation_id, owner_id=user.uid)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
        )
    storage.log_activity(
        action="conversation.deleted",
        detail=f"Deleted conversation {conversation_id}",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"conversation_id": conversation_id},
    )
    return {"deleted": True, "conversation_id": conversation_id}


@router.delete("/conversations/{conversation_id}/messages/{message_id}")
async def delete_message(
    conversation_id: str,
    message_id: str,
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, bool | str]:
    deleted = storage.delete_message(conversation_id, message_id, owner_id=user.uid)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail={"code": "MESSAGE_NOT_FOUND", "message": "Transcript message not found."},
        )
    storage.log_activity(
        action="message.deleted",
        detail=f"Deleted transcript message {message_id}",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"conversation_id": conversation_id, "message_id": message_id},
    )
    return {"deleted": True, "conversation_id": conversation_id, "message_id": message_id}


# --- Voice Endpoints (Phase 2) ---


@router.get("/voice/config", response_model=VoiceConfigResponse)
async def voice_config(
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    voice: VoiceService = Depends(get_voice),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> VoiceConfigResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    return voice.get_config(ai_configured=gemini.is_configured, prefs=prefs)


@router.post("/voice/transcribe", response_model=TranscribeResponse)
async def voice_transcribe(
    audio: UploadFile = File(...),
    language: str | None = Form(default=None),
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    voice: VoiceService = Depends(get_voice),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> TranscribeResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    audio_bytes = await audio.read(MAX_AUDIO_BYTES + 1)
    try:
        result = await voice.transcribe_audio(
            audio_bytes=audio_bytes,
            mime_type=audio.content_type or "audio/webm",
            language=language,
            prefs=prefs,
            gemini=gemini,
        )
    except NovaAIError as err:
        storage.log_activity(
            action="voice.transcribe_error",
            detail=f"Voice transcription failed ({err.code})",
            status="blocked" if err.status_code == 403 else "error",
            actor=user.email or user.uid,
            owner_id=user.uid,
            metadata={"error_code": err.code, "raw_audio_retained": False},
        )
        raise HTTPException(
            status_code=err.status_code,
            detail={"code": err.code, "message": err.message, "setup_hint": err.setup_hint},
        ) from err

    storage.log_activity(
        action="voice.transcribed",
        detail=f"Transcribed audio in {result.language} via {result.provider} (no audio retained)",
        status="success",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={
            "language": result.language,
            "duration_ms": result.duration_ms,
            "raw_audio_retained": False,
        },
    )
    return result


@router.post("/voice/speak")
async def voice_speak(
    payload: SpeakRequest,
    storage: NovaStorage = Depends(get_storage),
    voice: VoiceService = Depends(get_voice),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> Response:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    try:
        audio_bytes, selected_voice = await voice.synthesize_speech(
            text=payload.text,
            prefs=prefs,
            voice_id=payload.voice_id,
            language=payload.language,
            rate=payload.rate,
        )
    except NovaAIError as err:
        storage.log_activity(
            action="voice.speak_error",
            detail=f"Voice synthesis failed ({err.code})",
            status="blocked" if err.status_code == 403 else "error",
            actor=user.email or user.uid,
            owner_id=user.uid,
            metadata={"error_code": err.code},
        )
        raise HTTPException(
            status_code=err.status_code,
            detail={"code": err.code, "message": err.message},
        ) from err

    storage.log_activity(
        action="voice.synthesized",
        detail=f"Synthesised speech via Edge TTS ({selected_voice})",
        status="success",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"voice_id": selected_voice, "bytes": len(audio_bytes)},
    )
    return Response(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={
            "Cache-Control": "no-store",
            "X-Voice-Provider": "edge-tts",
            "X-Voice-Id": selected_voice,
            "X-Voice-Processing": "external",
            "X-Raw-Audio-Retained": "false",
        },
    )


@router.post("/attachments/preview", response_model=AttachmentContext)
async def preview_attachment(
    file: UploadFile = File(...),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> AttachmentContext:
    attachment = await process_attachment(file)
    storage.log_activity(
        action="attachment.previewed",
        detail=f"Processed attachment '{attachment.filename}' ({attachment.processing_status})",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={
            "filename": attachment.filename,
            "size_bytes": attachment.size_bytes,
            "processing_status": attachment.processing_status,
        },
    )
    return attachment


async def _retrieve_relevant_memories(
    *,
    prompt: str,
    prefs: UserPreferences,
    temporary: bool,
    owner_id: str,
    storage: NovaStorage,
    memory_svc: MemoryService,
) -> list[MemoryRecord]:
    if temporary or not prefs.memory_enabled:
        return []
    candidates = storage.list_memories_with_vectors(owner_id=owner_id)
    return await memory_svc.rank_memories(
        query=prompt,
        candidates=candidates,
        prefs=prefs,
        top_k=5,
    )


def _build_temp_history(payload: ChatRequest, model: str) -> list[MessageRecord]:
    now = utc_now_iso()
    messages: list[MessageRecord] = []
    for idx, turn in enumerate(payload.history[-20:]):
        role = turn.get("role", "user")
        content = str(turn.get("content", "")).strip()
        if role in ("user", "assistant") and content:
            messages.append(
                MessageRecord(
                    id=f"tmp-{idx}",
                    conversation_id="temporary",
                    role=role,  # type: ignore[arg-type]
                    content=content,
                    model=model,
                    created_at=now,
                )
            )
    messages.append(
        MessageRecord(
            id=f"tmp-u-{uuid.uuid4().hex[:8]}",
            conversation_id="temporary",
            role="user",
            content=payload.message.strip(),
            model=model,
            attachments=payload.attachments,
            created_at=now,
        )
    )
    return messages


@router.post("/chat", response_model=ChatResponse)
async def chat_completion(
    payload: ChatRequest,
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    memory_svc: MemoryService = Depends(get_memory),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ChatResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    model = gemini.resolve_model(payload.model, prefs)
    recalled = await _retrieve_relevant_memories(
        prompt=payload.message,
        prefs=prefs,
        temporary=payload.temporary,
        owner_id=user.uid,
        storage=storage,
        memory_svc=memory_svc,
    )

    if payload.temporary:
        temp_history = _build_temp_history(payload, model)
        user_msg = temp_history[-1]
        try:
            result = await gemini.generate_chat(
                history=temp_history,
                prefs=prefs,
                model=model,
                recalled_memories=[],
            )
        except NovaAIError as err:
            raise HTTPException(
                status_code=err.status_code,
                detail={"code": err.code, "message": err.message, "setup_hint": err.setup_hint},
            ) from err
        assistant_msg = MessageRecord(
            id=f"tmp-a-{uuid.uuid4().hex[:8]}",
            conversation_id="temporary",
            role="assistant",
            content=result.text,
            model=result.model,
            token_usage=result.token_usage,
            latency_ms=result.latency_ms,
            created_at=utc_now_iso(),
        )
        return ChatResponse(
            conversation_id="temporary",
            conversation_title="Temporary Session (Not Saved)",
            user_message=user_msg,
            assistant_message=assistant_msg,
        )

    if payload.conversation_id:
        conv = storage.get_conversation(payload.conversation_id, owner_id=user.uid)
        if not conv:
            raise HTTPException(
                status_code=404,
                detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
            )
        conv_id = conv.id
        conv_title = conv.title
        if conv.title == "New Conversation" and len(conv.messages) == 0:
            conv_title = _derive_conversation_title(payload.message)
            storage.update_conversation(conv_id, title=conv_title, model=model, owner_id=user.uid)
    else:
        conv_title = _derive_conversation_title(payload.message)
        created = storage.create_conversation(title=conv_title, model=model, owner_id=user.uid)
        conv_id = created.id

    user_msg = storage.add_message(
        conversation_id=conv_id,
        role="user",
        content=payload.message.strip(),
        model=model,
        attachments=payload.attachments,
    )
    updated_conv = storage.get_conversation(conv_id, owner_id=user.uid)
    assert updated_conv is not None

    try:
        result = await gemini.generate_chat(
            history=updated_conv.messages,
            prefs=prefs,
            model=model,
            recalled_memories=recalled,
        )
    except NovaAIError as err:
        storage.log_activity(
            action="chat.error",
            detail=f"Chat request failed ({err.code}): {err.message}",
            status="error",
            actor=user.email or user.uid,
            owner_id=user.uid,
            metadata={"conversation_id": conv_id, "model": model, "error_code": err.code},
        )
        raise HTTPException(
            status_code=err.status_code,
            detail={
                "code": err.code,
                "message": err.message,
                "setup_hint": err.setup_hint,
                "conversation_id": conv_id,
            },
        ) from err

    assistant_msg = storage.add_message(
        conversation_id=conv_id,
        role="assistant",
        content=result.text,
        model=result.model,
        token_usage=result.token_usage,
        latency_ms=result.latency_ms,
    )
    storage.log_activity(
        action="chat.completed",
        detail=f"Completed response via {result.model} ({len(recalled)} memories recalled)",
        status="success",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={
            "conversation_id": conv_id,
            "model": result.model,
            "latency_ms": result.latency_ms,
            "recalled_memories": len(recalled),
        },
    )

    return ChatResponse(
        conversation_id=conv_id,
        conversation_title=conv_title,
        user_message=user_msg,
        assistant_message=assistant_msg,
    )


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    memory_svc: MemoryService = Depends(get_memory),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> StreamingResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    model = gemini.resolve_model(payload.model, prefs)
    recalled = await _retrieve_relevant_memories(
        prompt=payload.message,
        prefs=prefs,
        temporary=payload.temporary,
        owner_id=user.uid,
        storage=storage,
        memory_svc=memory_svc,
    )
    remember_suggestion = (
        None
        if (payload.temporary or not prefs.memory_enabled)
        else extract_remember_suggestion(payload.message)
    )

    if payload.temporary:
        history = _build_temp_history(payload, model)
        user_msg = history[-1]
        conv_id = "temporary"
        conv_title = "Temporary Session (Not Saved)"
    else:
        if payload.conversation_id:
            conv = storage.get_conversation(payload.conversation_id, owner_id=user.uid)
            if not conv:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
                )
            conv_id = conv.id
            conv_title = conv.title
            if conv.title == "New Conversation" and len(conv.messages) == 0:
                conv_title = _derive_conversation_title(payload.message)
                storage.update_conversation(
                    conv_id, title=conv_title, model=model, owner_id=user.uid
                )
            elif conv.model != model:
                storage.update_conversation(conv_id, model=model, owner_id=user.uid)
        else:
            conv_title = _derive_conversation_title(payload.message)
            created = storage.create_conversation(title=conv_title, model=model, owner_id=user.uid)
            conv_id = created.id

        user_msg = storage.add_message(
            conversation_id=conv_id,
            role="user",
            content=payload.message.strip(),
            model=model,
            attachments=payload.attachments,
        )
        conv_detail = storage.get_conversation(conv_id, owner_id=user.uid)
        assert conv_detail is not None
        history = conv_detail.messages

    async def event_generator() -> AsyncIterator[str]:
        yield _sse_event(
            "meta",
            {
                "conversation_id": conv_id,
                "conversation_title": conv_title,
                "model": model,
                "temporary": payload.temporary,
                "user_message": user_msg.model_dump(),
                "recalled_memories": [
                    {
                        "id": m.id,
                        "category": m.category,
                        "content": m.content,
                        "relevance_score": m.relevance_score,
                    }
                    for m in recalled
                ],
                "remember_suggestion": remember_suggestion,
            },
        )
        chunks: list[str] = []
        usage_meta: dict[str, int] | None = None
        start = time.perf_counter()

        try:
            async for delta, usage in gemini.stream_chat(
                history=history,
                prefs=prefs,
                model=model,
                recalled_memories=recalled,
            ):
                if await request.is_disconnected():
                    break
                chunks.append(delta)
                if usage:
                    usage_meta = usage
                yield _sse_event("delta", {"text": delta})
        except NovaAIError as err:
            if not payload.temporary:
                storage.log_activity(
                    action="chat.stream_error",
                    detail=f"Streaming failed ({err.code}): {err.message}",
                    status="error",
                    actor=user.email or user.uid,
                    owner_id=user.uid,
                    metadata={"conversation_id": conv_id, "model": model, "error_code": err.code},
                )
            yield _sse_event(
                "error",
                {
                    "code": err.code,
                    "message": err.message,
                    "setup_hint": err.setup_hint,
                    "conversation_id": conv_id,
                },
            )
            return

        full_text = "".join(chunks).strip()
        latency_ms = int((time.perf_counter() - start) * 1000)

        if full_text:
            if payload.temporary:
                assistant_msg = MessageRecord(
                    id=f"tmp-a-{uuid.uuid4().hex[:8]}",
                    conversation_id="temporary",
                    role="assistant",
                    content=full_text,
                    model=model,
                    token_usage=usage_meta,
                    latency_ms=latency_ms,
                    created_at=utc_now_iso(),
                )
            else:
                assistant_msg = storage.add_message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=full_text,
                    model=model,
                    token_usage=usage_meta,
                    latency_ms=latency_ms,
                )
                storage.log_activity(
                    action="chat.stream_completed",
                    detail=(
                        f"Streamed response via {model} in {latency_ms} ms "
                        f"({len(recalled)} memories recalled)"
                    ),
                    status="success",
                    actor=user.email or user.uid,
                    owner_id=user.uid,
                    metadata={
                        "conversation_id": conv_id,
                        "model": model,
                        "latency_ms": latency_ms,
                        "recalled_memories": len(recalled),
                    },
                )
            yield _sse_event(
                "done",
                {
                    "conversation_id": conv_id,
                    "conversation_title": conv_title,
                    "temporary": payload.temporary,
                    "assistant_message": assistant_msg.model_dump(),
                },
            )
        else:
            yield _sse_event(
                "done",
                {
                    "conversation_id": conv_id,
                    "conversation_title": conv_title,
                    "temporary": payload.temporary,
                    "assistant_message": None,
                    "stopped": True,
                },
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/conversations/{conversation_id}/regenerate")
async def regenerate_last_response(
    conversation_id: str,
    request: Request,
    model: str | None = Query(default=None, max_length=80),
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    memory_svc: MemoryService = Depends(get_memory),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> StreamingResponse:
    conv = storage.get_conversation(conversation_id, owner_id=user.uid)
    if not conv:
        raise HTTPException(
            status_code=404,
            detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
        )
    if not any(m.role == "user" for m in conv.messages):
        raise HTTPException(
            status_code=400,
            detail={
                "code": "NO_USER_PROMPT",
                "message": "Cannot regenerate without a user message in the conversation.",
            },
        )

    storage.delete_last_assistant_message(conversation_id, owner_id=user.uid)
    refreshed = storage.get_conversation(conversation_id, owner_id=user.uid)
    assert refreshed is not None

    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    resolved_model = gemini.resolve_model(model or refreshed.model, prefs)
    last_user_prompt = next(
        (m.content for m in reversed(refreshed.messages) if m.role == "user"), ""
    )
    recalled = await _retrieve_relevant_memories(
        prompt=last_user_prompt,
        prefs=prefs,
        temporary=False,
        owner_id=user.uid,
        storage=storage,
        memory_svc=memory_svc,
    )

    async def event_generator() -> AsyncIterator[str]:
        yield _sse_event(
            "meta",
            {
                "conversation_id": conversation_id,
                "conversation_title": refreshed.title,
                "model": resolved_model,
                "regenerated": True,
            },
        )
        chunks: list[str] = []
        usage_meta: dict[str, int] | None = None
        start = time.perf_counter()

        try:
            async for delta, usage in gemini.stream_chat(
                history=refreshed.messages,
                prefs=prefs,
                model=resolved_model,
                recalled_memories=recalled,
            ):
                if await request.is_disconnected():
                    break
                chunks.append(delta)
                if usage:
                    usage_meta = usage
                yield _sse_event("delta", {"text": delta})
        except NovaAIError as err:
            storage.log_activity(
                action="chat.regenerate_error",
                detail=f"Regenerate failed ({err.code}): {err.message}",
                status="error",
                actor=user.email or user.uid,
                owner_id=user.uid,
                metadata={"conversation_id": conversation_id, "error_code": err.code},
            )
            yield _sse_event(
                "error",
                {
                    "code": err.code,
                    "message": err.message,
                    "setup_hint": err.setup_hint,
                    "conversation_id": conversation_id,
                },
            )
            return

        full_text = "".join(chunks).strip()
        latency_ms = int((time.perf_counter() - start) * 1000)

        if full_text:
            assistant_msg = storage.add_message(
                conversation_id=conversation_id,
                role="assistant",
                content=full_text,
                model=resolved_model,
                token_usage=usage_meta,
                latency_ms=latency_ms,
            )
            storage.log_activity(
                action="chat.regenerated",
                detail=f"Regenerated response via {resolved_model} in {latency_ms} ms",
                status="success",
                actor=user.email or user.uid,
                owner_id=user.uid,
                metadata={"conversation_id": conversation_id, "model": resolved_model},
            )
            yield _sse_event(
                "done",
                {
                    "conversation_id": conversation_id,
                    "conversation_title": refreshed.title,
                    "assistant_message": assistant_msg.model_dump(),
                },
            )
        else:
            yield _sse_event(
                "done",
                {
                    "conversation_id": conversation_id,
                    "conversation_title": refreshed.title,
                    "assistant_message": None,
                    "stopped": True,
                },
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/activity", response_model=ActivityLogResponse)
async def list_activity(
    limit: int = Query(default=50, ge=1, le=200),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ActivityLogResponse:
    items, total = storage.list_activity(limit=limit, owner_id=user.uid)
    return ActivityLogResponse(items=items, total=total)
