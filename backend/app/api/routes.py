"""Versioned REST & SSE API routes (/api/v1) for NOVA AI Phase 1."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse

from app.agents.registry import NOVA_AGENTS
from app.core.config import ALLOWED_MODEL_IDS, SUPPORTED_GEMINI_MODELS, Settings
from app.models.schemas import (
    ActivityLogResponse,
    AgentsResponse,
    AttachmentContext,
    ChatRequest,
    ChatResponse,
    ConversationDetail,
    ConversationSummary,
    CreateConversationRequest,
    HealthResponse,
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
from app.services.attachments import process_attachment
from app.services.gemini_service import GeminiService, NovaAIError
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


@router.get("/system/readiness", response_model=SystemReadinessResponse)
async def system_readiness(
    settings: Settings = Depends(get_app_settings),
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
) -> SystemReadinessResponse:
    storage_ok = storage.ping()
    ai_ok = gemini.is_configured
    prefs = storage.get_preferences(default_model=settings.nova_default_model)
    active_agents = sum(1 for a in NOVA_AGENTS if a.status == "active")
    total_agents = len(NOVA_AGENTS)

    setup_guidance: list[str] = []
    if not ai_ok:
        setup_guidance.append(
            "Set GEMINI_API_KEY in backend/.env (key from https://aistudio.google.com/apikey) "
            "and restart the backend to enable live AI responses."
        )
    if not settings.firebase_project_id:
        setup_guidance.append(
            "Firebase Auth & Firestore are scheduled for Phase 3; "
            "local SQLite persistence is active for Phase 1."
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
            label="Memory & Storage",
            status="local_dev" if storage_ok else "error",
            display_status="Local SQLite" if storage_ok else "Unavailable",
            detail=(
                "Local SQLite dev storage active (Firestore migration planned for Phase 3)"
                if storage_ok
                else "Unable to access local SQLite database"
            ),
            phase=1,
        ),
        ReadinessCheck(
            key="agent_network",
            label="Agent Network",
            status="ready",
            display_status=f"Phase 1 Ready ({active_agents}/{total_agents})",
            detail="NOVA Core online; 11 specialised agents scheduled across Phases 4–8",
            phase=1,
        ),
        ReadinessCheck(
            key="authentication",
            label="Authentication",
            status="unconfigured",
            display_status="Phase 3 Pending",
            detail="Single-user local loopback mode active; Firebase Auth activates in Phase 3",
            phase=3,
        ),
        ReadinessCheck(
            key="system_companion",
            label="System Companion",
            status="offline",
            display_status="Offline (Phase 4)",
            detail="Windows desktop companion service is scheduled for Phase 4",
            phase=4,
        ),
        ReadinessCheck(
            key="security_layer",
            label="Security Layer",
            status="active",
            display_status="Active",
            detail=(
                f"CORS restricted, rate limit {settings.nova_rate_limit_per_minute}/min, "
                "input validation & secret redaction enabled"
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
) -> UserPreferences:
    return storage.get_preferences(default_model=settings.nova_default_model)


@router.put("/preferences", response_model=UserPreferences)
async def update_preferences(
    prefs: UserPreferences,
    storage: NovaStorage = Depends(get_storage),
    settings: Settings = Depends(get_app_settings),
) -> UserPreferences:
    if prefs.preferred_model not in ALLOWED_MODEL_IDS:
        prefs.preferred_model = settings.nova_default_model
    saved = storage.save_preferences(prefs)
    storage.log_activity(
        action="preferences.updated",
        detail=f"Updated user preferences (model={saved.preferred_model}, tone={saved.tone})",
        status="success",
        metadata={"model": saved.preferred_model, "tone": saved.tone},
    )
    return saved


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    storage: NovaStorage = Depends(get_storage),
) -> list[ConversationSummary]:
    return storage.list_conversations(query=q, limit=limit)


@router.post("/conversations", response_model=ConversationSummary, status_code=201)
async def create_conversation(
    payload: CreateConversationRequest,
    storage: NovaStorage = Depends(get_storage),
    settings: Settings = Depends(get_app_settings),
) -> ConversationSummary:
    prefs = storage.get_preferences(default_model=settings.nova_default_model)
    model = (
        payload.model
        if payload.model in ALLOWED_MODEL_IDS
        else prefs.preferred_model or settings.nova_default_model
    )
    conv = storage.create_conversation(title=payload.title or "New Conversation", model=model)
    storage.log_activity(
        action="conversation.created",
        detail=f"Created conversation '{conv.title}'",
        metadata={"conversation_id": conv.id, "model": conv.model},
    )
    return conv


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: str,
    storage: NovaStorage = Depends(get_storage),
) -> ConversationDetail:
    conv = storage.get_conversation(conversation_id)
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
) -> ConversationSummary:
    if payload.model is not None and payload.model not in ALLOWED_MODEL_IDS:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_MODEL", "message": f"Unsupported model '{payload.model}'."},
        )
    updated = storage.update_conversation(
        conversation_id, title=payload.title, model=payload.model
    )
    if not updated:
        raise HTTPException(
            status_code=404,
            detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
        )
    storage.log_activity(
        action="conversation.updated",
        detail=f"Updated conversation '{updated.title}'",
        metadata={"conversation_id": updated.id},
    )
    return updated


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    storage: NovaStorage = Depends(get_storage),
) -> dict[str, bool | str]:
    deleted = storage.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
        )
    storage.log_activity(
        action="conversation.deleted",
        detail=f"Deleted conversation {conversation_id}",
        metadata={"conversation_id": conversation_id},
    )
    return {"deleted": True, "conversation_id": conversation_id}


@router.delete("/conversations/{conversation_id}/messages/{message_id}")
async def delete_message(
    conversation_id: str,
    message_id: str,
    storage: NovaStorage = Depends(get_storage),
) -> dict[str, bool | str]:
    deleted = storage.delete_message(conversation_id, message_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail={"code": "MESSAGE_NOT_FOUND", "message": "Transcript message not found."},
        )
    storage.log_activity(
        action="message.deleted",
        detail=f"Deleted transcript message {message_id}",
        metadata={"conversation_id": conversation_id, "message_id": message_id},
    )
    return {"deleted": True, "conversation_id": conversation_id, "message_id": message_id}


@router.get("/voice/config", response_model=VoiceConfigResponse)
async def voice_config(
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    voice: VoiceService = Depends(get_voice),
    settings: Settings = Depends(get_app_settings),
) -> VoiceConfigResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model)
    return voice.get_config(ai_configured=gemini.is_configured, prefs=prefs)


@router.post("/voice/transcribe", response_model=TranscribeResponse)
async def voice_transcribe(
    audio: UploadFile = File(...),
    language: str | None = Form(default=None),
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    voice: VoiceService = Depends(get_voice),
    settings: Settings = Depends(get_app_settings),
) -> TranscribeResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model)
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
) -> Response:
    prefs = storage.get_preferences(default_model=settings.nova_default_model)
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
) -> AttachmentContext:
    attachment = await process_attachment(file)
    storage.log_activity(
        action="attachment.previewed",
        detail=f"Processed attachment '{attachment.filename}' ({attachment.processing_status})",
        metadata={
            "filename": attachment.filename,
            "size_bytes": attachment.size_bytes,
            "processing_status": attachment.processing_status,
        },
    )
    return attachment


@router.post("/chat", response_model=ChatResponse)
async def chat_completion(
    payload: ChatRequest,
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    settings: Settings = Depends(get_app_settings),
) -> ChatResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model)
    model = gemini.resolve_model(payload.model, prefs)

    if payload.conversation_id:
        conv = storage.get_conversation(payload.conversation_id)
        if not conv:
            raise HTTPException(
                status_code=404,
                detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
            )
        conv_id = conv.id
        conv_title = conv.title
        if conv.title == "New Conversation" and len(conv.messages) == 0:
            conv_title = _derive_conversation_title(payload.message)
            storage.update_conversation(conv_id, title=conv_title, model=model)
    else:
        conv_title = _derive_conversation_title(payload.message)
        created = storage.create_conversation(title=conv_title, model=model)
        conv_id = created.id

    user_msg = storage.add_message(
        conversation_id=conv_id,
        role="user",
        content=payload.message.strip(),
        model=model,
        attachments=payload.attachments,
    )
    updated_conv = storage.get_conversation(conv_id)
    assert updated_conv is not None

    try:
        result = await gemini.generate_chat(
            history=updated_conv.messages,
            prefs=prefs,
            model=model,
        )
    except NovaAIError as err:
        storage.log_activity(
            action="chat.error",
            detail=f"Chat request failed ({err.code}): {err.message}",
            status="error",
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
        detail=f"Completed response via {result.model} in {result.latency_ms} ms",
        status="success",
        metadata={
            "conversation_id": conv_id,
            "model": result.model,
            "latency_ms": result.latency_ms,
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
    settings: Settings = Depends(get_app_settings),
) -> StreamingResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model)
    model = gemini.resolve_model(payload.model, prefs)

    if payload.conversation_id:
        conv = storage.get_conversation(payload.conversation_id)
        if not conv:
            raise HTTPException(
                status_code=404,
                detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
            )
        conv_id = conv.id
        conv_title = conv.title
        if conv.title == "New Conversation" and len(conv.messages) == 0:
            conv_title = _derive_conversation_title(payload.message)
            storage.update_conversation(conv_id, title=conv_title, model=model)
        elif conv.model != model:
            storage.update_conversation(conv_id, model=model)
    else:
        conv_title = _derive_conversation_title(payload.message)
        created = storage.create_conversation(title=conv_title, model=model)
        conv_id = created.id

    user_msg = storage.add_message(
        conversation_id=conv_id,
        role="user",
        content=payload.message.strip(),
        model=model,
        attachments=payload.attachments,
    )
    conv_detail = storage.get_conversation(conv_id)
    assert conv_detail is not None

    async def event_generator() -> AsyncIterator[str]:
        yield _sse_event(
            "meta",
            {
                "conversation_id": conv_id,
                "conversation_title": conv_title,
                "model": model,
                "user_message": user_msg.model_dump(),
            },
        )
        chunks: list[str] = []
        usage_meta: dict[str, int] | None = None
        start = time.perf_counter()

        try:
            async for delta, usage in gemini.stream_chat(
                history=conv_detail.messages,
                prefs=prefs,
                model=model,
            ):
                if await request.is_disconnected():
                    break
                chunks.append(delta)
                if usage:
                    usage_meta = usage
                yield _sse_event("delta", {"text": delta})
        except NovaAIError as err:
            storage.log_activity(
                action="chat.stream_error",
                detail=f"Streaming failed ({err.code}): {err.message}",
                status="error",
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
                detail=f"Streamed response via {model} in {latency_ms} ms",
                status="success",
                metadata={
                    "conversation_id": conv_id,
                    "model": model,
                    "latency_ms": latency_ms,
                },
            )
            yield _sse_event(
                "done",
                {
                    "conversation_id": conv_id,
                    "conversation_title": conv_title,
                    "assistant_message": assistant_msg.model_dump(),
                },
            )
        else:
            yield _sse_event(
                "done",
                {
                    "conversation_id": conv_id,
                    "conversation_title": conv_title,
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
    settings: Settings = Depends(get_app_settings),
) -> StreamingResponse:
    conv = storage.get_conversation(conversation_id)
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

    storage.delete_last_assistant_message(conversation_id)
    refreshed = storage.get_conversation(conversation_id)
    assert refreshed is not None

    prefs = storage.get_preferences(default_model=settings.nova_default_model)
    resolved_model = gemini.resolve_model(model or refreshed.model, prefs)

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
) -> ActivityLogResponse:
    items, total = storage.list_activity(limit=limit)
    return ActivityLogResponse(items=items, total=total)
