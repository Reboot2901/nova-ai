"""Versioned REST & SSE API routes (/api/v1) for NOVA AI (Phases 1–3)."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse

from app.agents.registry import NOVA_AGENTS
from app.core.config import ALLOWED_MODEL_IDS, Settings
from app.models.schemas import (
    ActivityLogResponse,
    AgentsResponse,
    AITestConnectionRequest,
    AttachmentContext,
    AuthStatusResponse,
    AutonomousExecuteRequest,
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
    VoiceCommandRequest,
    VoiceConfigResponse,
)
from app.security.auth import AuthenticatedUser, AuthService, get_auth_service, get_current_user
from app.services.ai_providers import ProviderRegistry
from app.services.attachments import process_attachment
from app.services.autonomous_executor import AutonomousActionExecutor
from app.services.gemini_service import GeminiService, NovaAIError, StreamEvent
from app.services.live_context import LiveContextService
from app.services.memory_service import (
    MemoryService,
    compute_expiry_iso,
    extract_remember_suggestion,
    validate_memory_safety,
)
from app.services.ollama_service import OllamaService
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


def get_providers(request: Request) -> ProviderRegistry:
    return request.app.state.providers


def get_autonomous(request: Request) -> AutonomousActionExecutor:
    return request.app.state.autonomous_executor


def get_live_context(request: Request) -> LiveContextService:
    return request.app.state.live_context


def get_ollama(request: Request) -> OllamaService:
    return request.app.state.ollama


async def _get_ollama_catalog(ollama: OllamaService, settings: Settings) -> list[dict]:
    """Discover local Ollama models without hitting loopback during standard unit tests."""
    is_mocked = type(ollama).get_status is not OllamaService.get_status
    if settings.nova_env == "test" and not is_mocked:
        return []
    return await ollama.list_model_catalog()


def _should_use_ollama(
    *,
    prefs: UserPreferences,
    requested_model: str | None,
    routing_mode: str | None,
    ollama_model_ids: set[str],
) -> bool:
    if routing_mode == "local":
        return True
    if requested_model and requested_model in ollama_model_ids:
        return True
    if prefs.ai_provider == "ollama":
        if requested_model and requested_model.startswith("gemini-"):
            return False
        return True
    return False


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
    ollama: OllamaService = Depends(get_ollama),
    auth: AuthService = Depends(get_auth_service),
) -> SystemReadinessResponse:
    storage_ok = storage.ping()
    prefs = storage.get_preferences(default_model=settings.nova_default_model)
    using_ollama = prefs.ai_provider == "ollama" or prefs.ai_routing_mode == "local"

    ai_ok = gemini.is_configured
    gemini.diagnostics.sync_configuration(
        is_configured=ai_ok, default_model=prefs.preferred_model or settings.nova_default_model
    )
    diag_snap = gemini.diagnostics.snapshot(
        is_configured=ai_ok,
        discovered_count=gemini.router.discovery_metadata["discovered_count"],
        operational_count=sum(
            1
            for m in gemini.router.get_catalog(is_configured=ai_ok)
            if m.availability_status == "operational"
        ),
        routing_mode=prefs.ai_routing_mode,
        auto_fallback_enabled=prefs.ai_auto_fallback,
        fallback_models=prefs.ai_fallback_models,
    )
    ai_status = diag_snap["ai_status"]
    ai_status_label = diag_snap["ai_status_label"]
    ai_provider_name = "Google Gemini (google-genai)"
    ai_check_label = "AI Provider (Gemini)"
    default_model_out = settings.nova_default_model
    last_ai_success = diag_snap["last_successful_request"]

    ollama_status: dict | None = None
    if using_ollama:
        ollama_status = await ollama.get_status()
        installed = ollama_status.get("models") or []
        ai_ok = bool(ollama_status.get("available") and installed)
        ai_provider_name = "Ollama (Local On-Device)"
        ai_check_label = "AI Provider (Ollama Local)"
        default_model_out = OllamaService.resolve_model(prefs.preferred_model, installed)
        last_ai_success = ollama.last_successful_request
        if ai_ok:
            ai_status = "ai_operational"
            ai_status_label = f"Ollama Local ({default_model_out})"
        else:
            ai_status = "provider_unavailable"
            ai_status_label = "Ollama Offline"

    mem_count = storage.count_memories() if storage_ok else 0
    companion = request.app.state.companion
    companion_ok = await companion.ping()
    active_agents = sum(1 for a in NOVA_AGENTS if a.status == "active")
    total_agents = len(NOVA_AGENTS)

    setup_guidance: list[str] = []
    if using_ollama:
        if not ai_ok:
            setup_guidance.append(
                f"Local Ollama is offline at {ollama.base_url} or has no pulled models. "
                "Start Ollama and pull a model (e.g., `ollama pull gemma3:4b`)."
            )
    elif not ai_ok:
        setup_guidance.append(
            "Set GEMINI_API_KEY in backend/.env (key from https://aistudio.google.com/apikey) "
            "and restart the backend to enable live AI responses."
        )
    elif ai_status in ("service_degraded", "rate_limited", "provider_unavailable"):
        setup_guidance.append(
            f"AI Provider is currently '{ai_status_label}' "
            f"({diag_snap['recent_error_code'] or 'upstream issue'}). "
            "Use Auto Routing with Automatic Fallback or run Test AI Connection in Settings."
        )
    elif ai_status == "authentication_failed":
        setup_guidance.append(
            "Gemini API rejected the configured GEMINI_API_KEY. Verify the key in Google AI Studio."
        )
    if not auth.is_firebase_ready:
        setup_guidance.append(
            "Firebase Auth & Firestore are unconfigured; running in single-user local dev mode "
            "with owner-scoped SQLite storage. Set FIREBASE_PROJECT_ID and credentials (or "
            "Firebase Emulator Suite) to enforce Firebase ID token auth."
        )

    if using_ollama and ollama_status is not None:
        installed_list = ollama_status.get("models") or []
        ai_detail = (
            f"Running locally on {ollama.base_url} · Active: {default_model_out} · "
            f"{len(installed_list)} local model(s) installed (zero cloud quota)"
            if ai_ok
            else f"Ollama offline or no models installed at {ollama.base_url}"
        )
    else:
        ai_detail = (
            "Missing GEMINI_API_KEY in backend/.env"
            if not ai_ok
            else (
                f"Last verified via {diag_snap['actual_model_last_used']} "
                f"({diag_snap['response_latency_ms']} ms) · Routing: {prefs.ai_routing_mode}"
                if diag_snap["actual_model_last_used"]
                and ai_status in ("ai_operational", "fallback_active")
                else f"{diag_snap['recent_error_message']}"
                if diag_snap["recent_error_message"]
                and ai_status
                in (
                    "service_degraded",
                    "rate_limited",
                    "authentication_failed",
                    "provider_unavailable",
                )
                else (
                    f"API key configured via {settings.gemini_key_source} "
                    f"(selected: {prefs.preferred_model}); run chat or Test AI Connection."
                )
            )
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
            label=ai_check_label,
            status=ai_status,  # type: ignore[arg-type]
            display_status=ai_status_label,
            detail=ai_detail,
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
            status=("error" if not storage_ok else "active" if prefs.memory_enabled else "offline"),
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
                "Firebase Auth Active" if auth.is_firebase_ready else "Local Dev (Unconfigured)"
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
            detail=(
                f"{active_agents} of {total_agents} specialised NOVA agents active "
                "with bounded tool isolation"
            ),
            phase=1,
        ),
        ReadinessCheck(
            key="automation_engine",
            label="Automation Engine (Phase 7)",
            status=(
                "error"
                if (
                    getattr(request.app.state, "auto_engine", None)
                    and request.app.state.auto_engine.is_emergency_stopped
                )
                else "active"
            ),
            display_status=(
                "Emergency Stopped"
                if (
                    getattr(request.app.state, "auto_engine", None)
                    and request.app.state.auto_engine.is_emergency_stopped
                )
                else "Active"
            ),
            detail="Persistent SQLite workflow scheduler, quiet hours & Approval Centre active",
            phase=7,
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
        ReadinessCheck(
            key="mobile_sync",
            label="Mobile & Cross-Device Sync (V2.0)",
            status="ready",
            display_status="Available",
            detail="Installable PWA, short-lived device pairing & owner-scoped state sync ready",
            phase=8,
        ),
    ]

    overall: str = "ready"
    if not storage_ok or ai_status in ("authentication_failed", "provider_unavailable"):
        overall = "degraded"
    elif not ai_ok or ai_status in ("service_degraded", "rate_limited"):
        overall = "partial"

    return SystemReadinessResponse(
        overall_status=overall,  # type: ignore[arg-type]
        ai_configured=ai_ok,
        ai_status=ai_status,
        ai_status_label=ai_status_label,
        last_ai_success_at=last_ai_success,
        ai_provider=ai_provider_name,
        default_model=default_model_out,
        checked_at=utc_now_iso(),
        checks=checks,
        setup_guidance=setup_guidance,
    )


@router.get("/models", response_model=ModelsResponse)
async def list_models(
    refresh: bool = Query(default=False),
    settings: Settings = Depends(get_app_settings),
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    ollama: OllamaService = Depends(get_ollama),
) -> ModelsResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model)
    discovered_gemini = await gemini.discover_models(force=refresh)
    ollama_dicts = await _get_ollama_catalog(ollama, settings)
    ollama_items = [ModelCatalogItem(**d) for d in ollama_dicts]
    gemini_items = [ModelCatalogItem(**m.to_dict()) for m in discovered_gemini]
    meta = gemini.router.discovery_metadata

    using_ollama = prefs.ai_provider == "ollama" or prefs.ai_routing_mode == "local"
    if using_ollama and ollama_items:
        combined = ollama_items + gemini_items
        ollama_ids = [m.id for m in ollama_items]
        default_m = OllamaService.resolve_model(prefs.preferred_model, ollama_ids)
        return ModelsResponse(
            default_model=default_m,
            ai_configured=True,
            discovery_source="ollama_local_api",
            discovered_at=utc_now_iso(),
            models=combined,
        )

    combined = gemini_items + ollama_items
    return ModelsResponse(
        default_model=settings.nova_default_model,
        ai_configured=gemini.is_configured or bool(ollama_items),
        discovery_source=meta["discovery_source"],
        discovered_at=meta["discovered_at"],
        models=combined,
    )


@router.get("/providers")
async def list_ai_providers(
    providers: ProviderRegistry = Depends(get_providers),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    items = await providers.list_providers()
    return {"total": len(items), "items": items}


@router.get("/ai/diagnostics")
async def get_ai_diagnostics(
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    ollama: OllamaService = Depends(get_ollama),
    providers: ProviderRegistry = Depends(get_providers),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    catalog = await gemini.discover_models(force=False)
    ollama_catalog = await _get_ollama_catalog(ollama, settings)
    gemini.diagnostics.sync_configuration(
        is_configured=gemini.is_configured,
        default_model=prefs.preferred_model or settings.nova_default_model,
    )
    operational_count = sum(1 for m in catalog if m.availability_status == "operational")
    diag = gemini.diagnostics.snapshot(
        is_configured=gemini.is_configured,
        discovered_count=len(catalog) + len(ollama_catalog),
        operational_count=operational_count + len(ollama_catalog),
        routing_mode=prefs.ai_routing_mode,
        auto_fallback_enabled=prefs.ai_auto_fallback,
        fallback_models=prefs.ai_fallback_models,
    )
    if prefs.ai_provider == "ollama" or prefs.ai_routing_mode == "local":
        ollama_ids = [m["id"] for m in ollama_catalog]
        ollama_online = bool(ollama_ids)
        diag["configured_provider"] = "Ollama (Local On-Device)"
        diag["selected_model"] = OllamaService.resolve_model(prefs.preferred_model, ollama_ids)
        diag["actual_model_last_used"] = ollama.last_model_used or diag["selected_model"]
        diag["api_configured"] = ollama_online
        diag["ai_status"] = "ai_operational" if ollama_online else "provider_unavailable"
        diag["ai_status_label"] = (
            f"Ollama Local ({diag['selected_model']})" if ollama_online else "Ollama Offline"
        )
        diag["provider_availability"] = "available" if ollama_online else "unavailable"
        diag["last_successful_request"] = ollama.last_successful_request
        diag["last_failed_request"] = ollama.last_failed_request
        diag["response_latency_ms"] = ollama.last_latency_ms
        diag["recent_error_code"] = ollama.recent_error_code
        diag["recent_error_message"] = ollama.recent_error_message
        diag["last_token_usage"] = ollama.last_token_usage
        diag["estimated_last_cost_usd"] = 0.0
    else:
        usage = diag.get("last_token_usage") or {}
        in_tok = int(usage.get("prompt_tokens") or 0)
        out_tok = int(usage.get("output_tokens") or 0)
        diag["estimated_last_cost_usd"] = round(
            (in_tok / 1_000_000) * 0.15 + (out_tok / 1_000_000) * 0.60, 6
        )
    diag["discovery"] = gemini.router.discovery_metadata
    diag["providers"] = await providers.list_providers()
    diag["models"] = ollama_catalog + [m.to_dict() for m in catalog]
    return diag


@router.post("/diagnostics/ai")
async def run_ai_diagnostics_probe(
    payload: AITestConnectionRequest | None = None,
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    ollama: OllamaService = Depends(get_ollama),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """V2.0 Section 57 endpoint alias performing a real small AI connection test."""
    return await test_ai_connection(
        payload=payload,
        storage=storage,
        gemini=gemini,
        ollama=ollama,
        settings=settings,
        user=user,
    )


@router.post("/ai/test-connection")
async def test_ai_connection(
    payload: AITestConnectionRequest | None = None,
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    ollama: OllamaService = Depends(get_ollama),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    req_model = payload.model if payload and payload.model else prefs.preferred_model
    allow_fb = payload.allow_fallback if payload else False
    ollama_catalog = await _get_ollama_catalog(ollama, settings)
    ollama_ids = {m["id"] for m in ollama_catalog}

    if _should_use_ollama(
        prefs=prefs,
        requested_model=req_model,
        routing_mode=prefs.ai_routing_mode,
        ollama_model_ids=ollama_ids,
    ):
        result = await ollama.test_connection(model=req_model)
    else:
        result = await gemini.test_connection(
            model=req_model,
            prefs=prefs,
            allow_fallback=allow_fb,
        )
    storage.log_activity(
        action="ai.connection_tested",
        detail=(
            f"Connection test {'succeeded' if result['ok'] else 'failed'} "
            f"(requested={result['requested_model']}, used={result['model_used']}, "
            f"status={result['ai_status_label']})"
        ),
        status="success" if result["ok"] else "error",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={
            "requested_model": result["requested_model"],
            "model_used": result["model_used"],
            "latency_ms": result["latency_ms"],
            "error_code": result["error_code"],
        },
    )
    return result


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
    gemini: GeminiService = Depends(get_gemini),
    ollama: OllamaService = Depends(get_ollama),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> UserPreferences:
    known = gemini.router.known_model_ids(is_configured=gemini.is_configured)
    ollama_catalog = await _get_ollama_catalog(ollama, settings)
    ollama_ids = {m["id"] for m in ollama_catalog}
    valid_ids = ALLOWED_MODEL_IDS | known | ollama_ids
    if prefs.ai_provider == "ollama" and ollama_ids and prefs.preferred_model not in ollama_ids:
        prefs.preferred_model = OllamaService.resolve_model(prefs.preferred_model, list(ollama_ids))
    elif prefs.preferred_model not in valid_ids:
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
    gemini: GeminiService = Depends(get_gemini),
    ollama: OllamaService = Depends(get_ollama),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ConversationSummary:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    known = gemini.router.known_model_ids(is_configured=gemini.is_configured)
    ollama_ids = {m["id"] for m in await _get_ollama_catalog(ollama, settings)}
    valid_ids = ALLOWED_MODEL_IDS | known | ollama_ids
    model = (
        payload.model
        if payload.model in valid_ids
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
    gemini: GeminiService = Depends(get_gemini),
    ollama: OllamaService = Depends(get_ollama),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ConversationSummary:
    known = gemini.router.known_model_ids(is_configured=gemini.is_configured)
    ollama_ids = {m["id"] for m in await _get_ollama_catalog(ollama, settings)}
    valid_ids = ALLOWED_MODEL_IDS | known | ollama_ids
    if payload.model is not None and payload.model not in valid_ids:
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


@router.post("/voice/command")
async def dispatch_voice_command(
    payload: VoiceCommandRequest,
    storage: NovaStorage = Depends(get_storage),
    autonomous: AutonomousActionExecutor = Depends(get_autonomous),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Route structured NOVA voice commands through the Autonomous Action Executor."""
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    result = await autonomous.execute(
        payload.transcript,
        owner_id=user.uid,
        actor=user.email or user.uid,
        timezone=prefs.timezone,
    )
    out = result.to_dict()
    if not result.handled:
        out["transcript"] = payload.transcript.strip()
    return out


@router.post("/autonomous/execute")
async def execute_autonomous_command(
    payload: AutonomousExecuteRequest,
    storage: NovaStorage = Depends(get_storage),
    autonomous: AutonomousActionExecutor = Depends(get_autonomous),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Autonomously plan and execute authorised NOVA tools from natural language."""
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    result = await autonomous.execute(
        payload.command,
        owner_id=user.uid,
        actor=user.email or user.uid,
        timezone=prefs.timezone,
        allow_compound=payload.allow_compound,
    )
    return result.to_dict()


@router.post("/autonomous/activate-routines")
async def activate_autonomous_routines(
    storage: NovaStorage = Depends(get_storage),
    autonomous: AutonomousActionExecutor = Depends(get_autonomous),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Install and activate safe read-only morning/evening autonomous workflows."""
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    return await autonomous.activate_safe_routines(
        owner_id=user.uid,
        actor=user.email or user.uid,
        timezone=prefs.timezone,
    )


@router.get("/system/present-data")
async def get_present_data(
    include_news: bool = Query(default=False),
    city: str | None = Query(default=None, max_length=60),
    storage: NovaStorage = Depends(get_storage),
    live_ctx: LiveContextService = Depends(get_live_context),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Return real-time local date/time, workspace state, PC telemetry, and optional live web."""
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    snap_coro = live_ctx.build_workspace_snapshot(owner_id=user.uid, timezone_name=prefs.timezone)
    news_coro = (
        live_ctx.fetch_live_news(None, limit=5)
        if (include_news and settings.nova_env != "test")
        else asyncio.sleep(0, result=None)
    )
    wx_coro = (
        live_ctx.fetch_weather(city)
        if (city and settings.nova_env != "test")
        else asyncio.sleep(0, result=None)
    )
    snapshot, headlines, weather = await asyncio.gather(snap_coro, news_coro, wx_coro)
    out: dict = {"snapshot": snapshot}
    if headlines is not None:
        out["headlines"] = headlines
    if weather is not None:
        out["weather"] = weather
    return out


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


async def _iter_stream_events(
    *,
    gemini: GeminiService,
    history: list[MessageRecord],
    prefs: UserPreferences,
    model: str,
    recalled_memories: list[MemoryRecord],
    routing_mode: str | None = None,
    cancel_event: asyncio.Event | None = None,
    live_context: str | None = None,
    ollama: OllamaService | None = None,
    use_ollama: bool = False,
) -> AsyncIterator[StreamEvent]:
    """Iterate rich StreamEvents across Ollama local or Gemini cloud providers."""
    if use_ollama and ollama is not None:
        async for ev in ollama.stream_chat_events(
            history=history,
            prefs=prefs,
            model=model,
            recalled_memories=recalled_memories,
            cancel_event=cancel_event,
            live_context=live_context,
        ):
            yield ev
        return

    if type(gemini).stream_chat is not GeminiService.stream_chat:
        last_usage: dict[str, int] | None = None
        async for delta, usage in gemini.stream_chat(
            history=history,
            prefs=prefs,
            model=model,
            recalled_memories=recalled_memories,
        ):
            if usage:
                last_usage = usage
            yield StreamEvent(kind="delta", text=delta, model=model, token_usage=usage)
        yield StreamEvent(
            kind="done",
            model=model,
            token_usage=last_usage,
            meta={
                "requested_model": model,
                "model_used": model,
                "fallback_used": False,
                "fallback_reason": None,
                "retry_count": 0,
            },
        )
        return

    async for ev in gemini.stream_chat_events(
        history=history,
        prefs=prefs,
        model=model,
        recalled_memories=recalled_memories,
        routing_mode=routing_mode,  # type: ignore[arg-type]
        cancel_event=cancel_event,
        live_context=live_context,
    ):
        yield ev


@router.post("/chat", response_model=ChatResponse)
async def chat_completion(
    payload: ChatRequest,
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    ollama: OllamaService = Depends(get_ollama),
    memory_svc: MemoryService = Depends(get_memory),
    live_ctx: LiveContextService = Depends(get_live_context),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ChatResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    ollama_ids = {m["id"] for m in await _get_ollama_catalog(ollama, settings)}
    effective_mode = payload.routing_mode or prefs.ai_routing_mode
    use_ollama = _should_use_ollama(
        prefs=prefs,
        requested_model=payload.model,
        routing_mode=effective_mode,
        ollama_model_ids=ollama_ids,
    )
    model = (
        OllamaService.resolve_model(payload.model or prefs.preferred_model, list(ollama_ids))
        if use_ollama
        else gemini.resolve_model(payload.model, prefs)
    )
    live_ctx_block, _ = await live_ctx.build_prompt_context(
        prompt=payload.message,
        owner_id=user.uid,
        timezone_name=prefs.timezone,
        enable_live_web=True,
    )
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
            if use_ollama:
                result = await ollama.chat(
                    history=temp_history,
                    prefs=prefs,
                    model=model,
                    recalled_memories=[],
                    live_context=live_ctx_block,
                )
            else:
                result = await gemini.generate_chat(
                    history=temp_history,
                    prefs=prefs,
                    model=model,
                    recalled_memories=[],
                )
        except NovaAIError as err:
            raise HTTPException(
                status_code=err.status_code,
                detail={
                    "code": err.code,
                    "message": err.message,
                    "setup_hint": err.setup_hint,
                    "retryable": err.retryable,
                    "attempted_models": err.attempted_models,
                },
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
            requested_model=result.requested_model or model,
            model_used=result.model,
            fallback_used=result.fallback_used,
            fallback_reason=result.fallback_reason,
            retry_count=result.retry_count,
        )

    existing_conv: ConversationDetail | None = None
    if payload.conversation_id:
        existing_conv = storage.get_conversation(payload.conversation_id, owner_id=user.uid)
        if not existing_conv:
            raise HTTPException(
                status_code=404,
                detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
            )
        conv_id = existing_conv.id
        conv_title = existing_conv.title
        if existing_conv.title == "New Conversation" and len(existing_conv.messages) == 0:
            conv_title = _derive_conversation_title(payload.message)
            storage.update_conversation(conv_id, title=conv_title, model=model, owner_id=user.uid)
    else:
        conv_title = _derive_conversation_title(payload.message)
        created = storage.create_conversation(title=conv_title, model=model, owner_id=user.uid)
        conv_id = created.id

    # Duplicate-user-message guard when retrying a failed response
    reused_user: MessageRecord | None = None
    if (
        payload.reuse_last_user_message
        and existing_conv is not None
        and existing_conv.messages
        and existing_conv.messages[-1].role == "user"
        and existing_conv.messages[-1].content.strip() == payload.message.strip()
    ):
        reused_user = existing_conv.messages[-1]

    if reused_user is not None:
        user_msg = reused_user
    else:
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
        if use_ollama:
            result = await ollama.chat(
                history=updated_conv.messages,
                prefs=prefs,
                model=model,
                recalled_memories=recalled,
                live_context=live_ctx_block,
            )
        else:
            gen_kwargs: dict = {
                "history": updated_conv.messages,
                "prefs": prefs,
                "model": model,
                "recalled_memories": recalled,
            }
            if type(gemini).generate_chat is GeminiService.generate_chat:
                gen_kwargs["routing_mode"] = payload.routing_mode
                gen_kwargs["live_context"] = live_ctx_block
            result = await gemini.generate_chat(**gen_kwargs)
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
                "retryable": err.retryable,
                "attempted_models": err.attempted_models,
                "conversation_id": conv_id,
                "user_message_id": user_msg.id,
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
        detail=(
            f"Completed response via {result.model}"
            + (f" (fallback from {model})" if result.fallback_used else "")
            + f" ({len(recalled)} memories recalled)"
        ),
        status="success",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={
            "conversation_id": conv_id,
            "model": result.model,
            "requested_model": model,
            "fallback_used": result.fallback_used,
            "retry_count": result.retry_count,
            "latency_ms": result.latency_ms,
            "recalled_memories": len(recalled),
        },
    )

    return ChatResponse(
        conversation_id=conv_id,
        conversation_title=conv_title,
        user_message=user_msg,
        assistant_message=assistant_msg,
        requested_model=result.requested_model or model,
        model_used=result.model,
        fallback_used=result.fallback_used,
        fallback_reason=result.fallback_reason,
        retry_count=result.retry_count,
    )


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    storage: NovaStorage = Depends(get_storage),
    gemini: GeminiService = Depends(get_gemini),
    ollama: OllamaService = Depends(get_ollama),
    memory_svc: MemoryService = Depends(get_memory),
    autonomous: AutonomousActionExecutor = Depends(get_autonomous),
    live_ctx: LiveContextService = Depends(get_live_context),
    settings: Settings = Depends(get_app_settings),
    user: AuthenticatedUser = Depends(get_current_user),
) -> StreamingResponse:
    prefs = storage.get_preferences(default_model=settings.nova_default_model, owner_id=user.uid)
    effective_mode = payload.routing_mode or prefs.ai_routing_mode
    ollama_ids = {m["id"] for m in await _get_ollama_catalog(ollama, settings)}
    use_ollama = _should_use_ollama(
        prefs=prefs,
        requested_model=payload.model,
        routing_mode=effective_mode,
        ollama_model_ids=ollama_ids,
    )
    model = (
        OllamaService.resolve_model(payload.model or prefs.preferred_model, list(ollama_ids))
        if use_ollama
        else gemini.resolve_model(payload.model, prefs)
    )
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
        existing_conv: ConversationDetail | None = None
        if payload.conversation_id:
            existing_conv = storage.get_conversation(payload.conversation_id, owner_id=user.uid)
            if not existing_conv:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
                )
            conv_id = existing_conv.id
            conv_title = existing_conv.title
            if existing_conv.title == "New Conversation" and len(existing_conv.messages) == 0:
                conv_title = _derive_conversation_title(payload.message)
                storage.update_conversation(
                    conv_id, title=conv_title, model=model, owner_id=user.uid
                )
            elif existing_conv.model != model:
                storage.update_conversation(conv_id, model=model, owner_id=user.uid)
        else:
            conv_title = _derive_conversation_title(payload.message)
            created = storage.create_conversation(title=conv_title, model=model, owner_id=user.uid)
            conv_id = created.id

        # Prevent duplicate user messages when retrying after a failed/interrupted attempt
        if (
            payload.reuse_last_user_message
            and existing_conv is not None
            and existing_conv.messages
            and existing_conv.messages[-1].role == "user"
            and existing_conv.messages[-1].content.strip() == payload.message.strip()
        ):
            user_msg = existing_conv.messages[-1]
        else:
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
                "requested_model": model,
                "routing_mode": effective_mode,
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
        actual_model = model
        fallback_used = False
        fallback_reason: str | None = None
        retry_count = 0
        start = time.perf_counter()
        cancel_ev = asyncio.Event()

        # Autonomous tool dispatch: execute authorised actions automatically before LLM fallback
        if payload.autonomous_actions:
            auto_result = await autonomous.execute(
                payload.message,
                owner_id=user.uid,
                actor=user.email or user.uid,
                timezone=prefs.timezone,
            )
            if auto_result.handled:
                yield _sse_event(
                    "action",
                    {
                        "intent": auto_result.intent,
                        "actions": [a.to_dict() for a in auto_result.actions],
                        "navigate_to": auto_result.navigate_to,
                        "client_command": auto_result.client_command,
                        "spoken_reply": auto_result.spoken_reply,
                    },
                )
                reply_text = (auto_result.full_reply or auto_result.spoken_reply or "").strip()
                actual_model = "nova-autonomous-executor"
                latency_ms = int((time.perf_counter() - start) * 1000)
                if reply_text:
                    yield _sse_event("delta", {"text": reply_text, "model": actual_model})
                    if payload.temporary:
                        assistant_msg = MessageRecord(
                            id=f"tmp-a-{uuid.uuid4().hex[:8]}",
                            conversation_id="temporary",
                            role="assistant",
                            content=reply_text,
                            model=actual_model,
                            latency_ms=latency_ms,
                            created_at=utc_now_iso(),
                        )
                    else:
                        assistant_msg = storage.add_message(
                            conversation_id=conv_id,
                            role="assistant",
                            content=reply_text,
                            model=actual_model,
                            latency_ms=latency_ms,
                        )
                    yield _sse_event(
                        "done",
                        {
                            "conversation_id": conv_id,
                            "conversation_title": conv_title,
                            "temporary": payload.temporary,
                            "requested_model": model,
                            "model_used": actual_model,
                            "fallback_used": False,
                            "fallback_reason": None,
                            "retry_count": 0,
                            "spoken_reply": auto_result.spoken_reply,
                            "navigate_to": auto_result.navigate_to,
                            "client_command": auto_result.client_command,
                            "actions": [a.to_dict() for a in auto_result.actions],
                            "assistant_message": assistant_msg.model_dump(),
                        },
                    )
                    return

        live_ctx_block, live_badges = await live_ctx.build_prompt_context(
            prompt=payload.message,
            owner_id=user.uid,
            timezone_name=prefs.timezone,
            enable_live_web=True,
        )
        if live_badges:
            yield _sse_event(
                "action",
                {
                    "intent": "live_web_grounded",
                    "actions": live_badges,
                    "navigate_to": None,
                    "client_command": None,
                    "spoken_reply": None,
                },
            )

        try:
            async for ev in _iter_stream_events(
                gemini=gemini,
                history=history,
                prefs=prefs,
                model=model,
                recalled_memories=recalled,
                routing_mode=effective_mode,
                cancel_event=cancel_ev,
                live_context=live_ctx_block,
                ollama=ollama,
                use_ollama=use_ollama,
            ):
                if await request.is_disconnected():
                    cancel_ev.set()
                    break
                if ev.kind == "status" and ev.meta:
                    yield _sse_event("status", ev.meta)
                elif ev.kind == "delta":
                    actual_model = ev.model or actual_model
                    chunks.append(ev.text)
                    if ev.token_usage:
                        usage_meta = ev.token_usage
                    yield _sse_event("delta", {"text": ev.text, "model": actual_model})
                elif ev.kind == "done":
                    if ev.model:
                        actual_model = ev.model
                    if ev.token_usage:
                        usage_meta = ev.token_usage
                    if ev.meta:
                        fallback_used = bool(ev.meta.get("fallback_used", False))
                        fallback_reason = ev.meta.get("fallback_reason")
                        retry_count = int(ev.meta.get("retry_count", 0))
        except NovaAIError as err:
            if not payload.temporary:
                storage.log_activity(
                    action="chat.stream_error",
                    detail=f"Streaming failed ({err.code}): {err.message}",
                    status="error",
                    actor=user.email or user.uid,
                    owner_id=user.uid,
                    metadata={
                        "conversation_id": conv_id,
                        "model": actual_model,
                        "requested_model": model,
                        "error_code": err.code,
                    },
                )
            yield _sse_event(
                "error",
                {
                    "code": err.code,
                    "message": err.message,
                    "setup_hint": err.setup_hint,
                    "retryable": err.retryable,
                    "partial_content_received": err.partial_content_received or bool(chunks),
                    "attempted_models": err.attempted_models,
                    "conversation_id": conv_id,
                    "user_message_id": user_msg.id,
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
                    model=actual_model,
                    token_usage=usage_meta,
                    latency_ms=latency_ms,
                    created_at=utc_now_iso(),
                )
            else:
                assistant_msg = storage.add_message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=full_text,
                    model=actual_model,
                    token_usage=usage_meta,
                    latency_ms=latency_ms,
                )
                storage.log_activity(
                    action="chat.stream_completed",
                    detail=(
                        f"Streamed response via {actual_model} in {latency_ms} ms"
                        + (f" (fallback from {model})" if fallback_used else "")
                        + f" ({len(recalled)} memories recalled)"
                    ),
                    status="success",
                    actor=user.email or user.uid,
                    owner_id=user.uid,
                    metadata={
                        "conversation_id": conv_id,
                        "model": actual_model,
                        "requested_model": model,
                        "fallback_used": fallback_used,
                        "retry_count": retry_count,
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
                    "requested_model": model,
                    "model_used": actual_model,
                    "fallback_used": fallback_used,
                    "fallback_reason": fallback_reason,
                    "retry_count": retry_count,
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
    ollama: OllamaService = Depends(get_ollama),
    memory_svc: MemoryService = Depends(get_memory),
    live_ctx: LiveContextService = Depends(get_live_context),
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
    ollama_ids = {m["id"] for m in await _get_ollama_catalog(ollama, settings)}
    use_ollama = _should_use_ollama(
        prefs=prefs,
        requested_model=model or refreshed.model,
        routing_mode=prefs.ai_routing_mode,
        ollama_model_ids=ollama_ids,
    )
    resolved_model = (
        OllamaService.resolve_model(model or refreshed.model, list(ollama_ids))
        if use_ollama
        else gemini.resolve_model(model or refreshed.model, prefs)
    )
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
    live_ctx_block, _ = await live_ctx.build_prompt_context(
        prompt=last_user_prompt,
        owner_id=user.uid,
        timezone_name=prefs.timezone,
        enable_live_web=True,
    )

    async def event_generator() -> AsyncIterator[str]:
        yield _sse_event(
            "meta",
            {
                "conversation_id": conversation_id,
                "conversation_title": refreshed.title,
                "model": resolved_model,
                "requested_model": resolved_model,
                "regenerated": True,
            },
        )
        chunks: list[str] = []
        usage_meta: dict[str, int] | None = None
        actual_model = resolved_model
        fallback_used = False
        fallback_reason: str | None = None
        retry_count = 0
        start = time.perf_counter()
        cancel_ev = asyncio.Event()

        try:
            async for ev in _iter_stream_events(
                gemini=gemini,
                history=refreshed.messages,
                prefs=prefs,
                model=resolved_model,
                recalled_memories=recalled,
                routing_mode=prefs.ai_routing_mode,
                cancel_event=cancel_ev,
                live_context=live_ctx_block,
                ollama=ollama,
                use_ollama=use_ollama,
            ):
                if await request.is_disconnected():
                    cancel_ev.set()
                    break
                if ev.kind == "status" and ev.meta:
                    yield _sse_event("status", ev.meta)
                elif ev.kind == "delta":
                    actual_model = ev.model or actual_model
                    chunks.append(ev.text)
                    if ev.token_usage:
                        usage_meta = ev.token_usage
                    yield _sse_event("delta", {"text": ev.text, "model": actual_model})
                elif ev.kind == "done":
                    if ev.model:
                        actual_model = ev.model
                    if ev.token_usage:
                        usage_meta = ev.token_usage
                    if ev.meta:
                        fallback_used = bool(ev.meta.get("fallback_used", False))
                        fallback_reason = ev.meta.get("fallback_reason")
                        retry_count = int(ev.meta.get("retry_count", 0))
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
                    "retryable": err.retryable,
                    "partial_content_received": err.partial_content_received or bool(chunks),
                    "attempted_models": err.attempted_models,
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
                model=actual_model,
                token_usage=usage_meta,
                latency_ms=latency_ms,
            )
            storage.log_activity(
                action="chat.regenerated",
                detail=f"Regenerated response via {actual_model} in {latency_ms} ms",
                status="success",
                actor=user.email or user.uid,
                owner_id=user.uid,
                metadata={
                    "conversation_id": conversation_id,
                    "model": actual_model,
                    "fallback_used": fallback_used,
                    "retry_count": retry_count,
                },
            )
            yield _sse_event(
                "done",
                {
                    "conversation_id": conversation_id,
                    "conversation_title": refreshed.title,
                    "requested_model": resolved_model,
                    "model_used": actual_model,
                    "fallback_used": fallback_used,
                    "fallback_reason": fallback_reason,
                    "retry_count": retry_count,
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
