"""FastAPI application entrypoint for NOVA AI backend."""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agents.orchestrator import AgentOrchestrator
from app.agents.specialists import ScholarLifeStore
from app.api.advanced_routes import router as advanced_router
from app.api.agents_routes import router as agents_router
from app.api.auto_routes import router as auto_router
from app.api.mobility_routes import router as mobility_router
from app.api.personal_office_routes import router as personal_office_router
from app.api.routes import router as api_v1_router
from app.api.system_routes import router as system_router
from app.core.config import Settings, get_settings
from app.security.auth import AuthService
from app.security.logging import configure_logging
from app.security.middleware import (
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
    SlidingWindowRateLimitMiddleware,
)
from app.services.ai_providers import ProviderRegistry
from app.services.auto_engine import AutoApprovalEngine
from app.services.autonomous_executor import AutonomousActionExecutor
from app.services.docs_rag import DocsRAGStore
from app.services.gemini_service import GeminiService
from app.services.live_context import LiveContextService
from app.services.memory_service import MemoryService
from app.services.mobility_sync import MobilitySyncService
from app.services.ollama_service import OllamaService
from app.services.personal_store import PersonalOfficeStore
from app.services.storage import NovaStorage
from app.services.system_companion import SystemCompanionService
from app.services.voice_service import VoiceService

logger = logging.getLogger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    storage: NovaStorage | None = None,
    gemini: GeminiService | None = None,
    voice: VoiceService | None = None,
    auth: AuthService | None = None,
    memory: MemoryService | None = None,
    companion: SystemCompanionService | None = None,
    ollama: OllamaService | None = None,
) -> FastAPI:
    """Create and configure the NOVA AI FastAPI application."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.nova_log_level)

    resolved_storage = storage or NovaStorage(resolved_settings.resolved_sqlite_path)
    resolved_gemini = gemini or GeminiService(resolved_settings)
    resolved_voice = voice or VoiceService()
    resolved_auth = auth or AuthService(resolved_settings)
    resolved_memory = memory or MemoryService(
        resolved_gemini, embedding_model=resolved_settings.nova_embedding_model
    )
    resolved_companion = companion or SystemCompanionService(resolved_settings)
    resolved_personal = PersonalOfficeStore(resolved_settings.resolved_sqlite_path)
    resolved_docs = DocsRAGStore(resolved_settings.resolved_sqlite_path)
    resolved_scholar_life = ScholarLifeStore(resolved_settings.resolved_sqlite_path)
    resolved_orchestrator = AgentOrchestrator(
        db_path=resolved_settings.resolved_sqlite_path,
        gemini=resolved_gemini,
        docs=resolved_docs,
        personal=resolved_personal,
    )
    resolved_auto_engine = AutoApprovalEngine(
        db_path=resolved_settings.resolved_sqlite_path,
        orchestrator=resolved_orchestrator,
    )
    resolved_ollama = ollama or OllamaService(resolved_settings)
    resolved_mobility = MobilitySyncService(resolved_settings.resolved_sqlite_path)
    resolved_providers = ProviderRegistry(
        gemini=resolved_gemini, ollama=resolved_ollama, settings=resolved_settings
    )
    resolved_live_context = LiveContextService(
        settings=resolved_settings,
        personal=resolved_personal,
        auto_engine=resolved_auto_engine,
        companion=resolved_companion,
    )
    resolved_autonomous = AutonomousActionExecutor(
        storage=resolved_storage,
        auto_engine=resolved_auto_engine,
        personal=resolved_personal,
        companion=resolved_companion,
        docs=resolved_docs,
        orchestrator=resolved_orchestrator,
        mobility=resolved_mobility,
        live_context=resolved_live_context,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.started_at = time.monotonic()
        logger.info(
            "Starting %s (%s) in %s mode | AI configured=%s",
            resolved_settings.nova_app_name,
            resolved_settings.nova_version,
            resolved_settings.nova_env,
            resolved_gemini.is_configured,
        )
        resolved_storage.log_activity(
            action="system.startup",
            detail=(
                f"NOVA Core backend online (AI provider: "
                f"{'Configured' if resolved_gemini.is_configured else 'Unconfigured'})"
            ),
            status="info",
            metadata={"version": resolved_settings.nova_version},
        )
        scheduler_task: asyncio.Task[None] | None = None
        if resolved_settings.nova_env != "test":
            if resolved_gemini.is_configured:
                asyncio.create_task(resolved_gemini.discover_models(force=True))

            async def _scheduler_loop() -> None:
                while True:
                    await asyncio.sleep(30)
                    try:
                        await asyncio.to_thread(resolved_auto_engine.tick_due_workflows)
                    except Exception:
                        logger.exception("NOVA Auto scheduler tick failed")

            scheduler_task = asyncio.create_task(_scheduler_loop())
        try:
            yield
        finally:
            if scheduler_task:
                scheduler_task.cancel()
                with suppress(asyncio.CancelledError):
                    await scheduler_task
            logger.info("Shutting down %s backend", resolved_settings.nova_app_name)

    app = FastAPI(
        title="NOVA AI — Neural Optimised Virtual Assistant API",
        version=resolved_settings.nova_version,
        description=(
            "Versioned REST & SSE API powering NOVA AI Phase 1 Foundation. "
            "Includes readiness diagnostics, conversation persistence, streaming Gemini AI, "
            "safe Phase 1 attachment previews, preferences, and audit logging."
        ),
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    app.state.storage = resolved_storage
    app.state.gemini = resolved_gemini
    app.state.voice = resolved_voice
    app.state.auth = resolved_auth
    app.state.memory = resolved_memory
    app.state.companion = resolved_companion
    app.state.personal = resolved_personal
    app.state.docs = resolved_docs
    app.state.scholar_life = resolved_scholar_life
    app.state.orchestrator = resolved_orchestrator
    app.state.auto_engine = resolved_auto_engine
    app.state.ollama = resolved_ollama
    app.state.mobility = resolved_mobility
    app.state.providers = resolved_providers
    app.state.live_context = resolved_live_context
    app.state.autonomous_executor = resolved_autonomous
    app.state.started_at = time.monotonic()

    # Security middlewares (order matters: CORS wraps responses cleanly)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "Accept"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_bytes=resolved_settings.nova_max_request_bytes,
    )
    app.add_middleware(
        SlidingWindowRateLimitMiddleware,
        requests_per_minute=resolved_settings.nova_rate_limit_per_minute,
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict):
            error_body = exc.detail
        else:
            error_body = {"code": f"HTTP_{exc.status_code}", "message": str(exc.detail)}
        return JSONResponse(status_code=exc.status_code, content={"error": error_body})

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Invalid request payload.",
                    "fields": [
                        {
                            "loc": ".".join(str(p) for p in err.get("loc", [])),
                            "msg": err.get("msg", "Invalid value"),
                        }
                        for err in exc.errors()
                    ],
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled backend exception: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected internal error occurred. Details were logged safely.",
                }
            },
        )

    app.include_router(api_v1_router)
    app.include_router(system_router)
    app.include_router(personal_office_router)
    app.include_router(agents_router)
    app.include_router(auto_router)
    app.include_router(advanced_router)
    app.include_router(mobility_router)
    return app


app = create_app()
