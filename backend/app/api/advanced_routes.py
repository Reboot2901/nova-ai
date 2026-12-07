"""Phase 8 API routes: NOVA Vision, Local AI (Ollama), and Real SQLite Analytics."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from collections import Counter
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from google.genai import types
from pydantic import BaseModel, Field

from app.security.auth import AuthenticatedUser, get_current_user
from app.services.gemini_service import GeminiService
from app.services.ollama_service import OllamaService
from app.services.storage import NovaStorage

router = APIRouter(prefix="/api/v1", tags=["NOVA Vision, Local AI & Analytics (Phase 8)"])

ALLOWED_IMAGE_MIMES = {"image/png", "image/jpeg", "image/webp"}
MAX_VISION_BYTES = 10 * 1024 * 1024  # 10 MB

VISION_MODE_PROMPTS = {
    "general": (
        "Analyse this user-provided image concisely and accurately. Describe key elements "
        "and answer the user's question without speculating beyond visible content."
    ),
    "ocr": (
        "Extract all readable text verbatim from this user-provided image, preserving structure "
        "and headings cleanly."
    ),
    "ui_troubleshoot": (
        "Inspect this user-provided application/error screenshot, transcribe any error codes or "
        "stack traces accurately, and suggest practical troubleshooting steps."
    ),
}


def get_gemini(request: Request) -> GeminiService:
    return request.app.state.gemini


def get_ollama(request: Request) -> OllamaService:
    return request.app.state.ollama


def get_storage(request: Request) -> NovaStorage:
    return request.app.state.storage


class LocalAiChatPayload(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    model: str = Field(default="llama3.2", min_length=1, max_length=100)


# --- NOVA Vision (Consent-Gated Visual Intelligence) ---


@router.post("/vision/analyze")
async def analyze_vision_image(
    request: Request,
    image: UploadFile = File(...),
    prompt: str = Form(default="Describe this image and highlight key details."),
    mode: Literal["general", "ocr", "ui_troubleshoot"] = Form(default="general"),
    consent_confirmed: bool = Form(default=False),
    gemini: GeminiService = Depends(get_gemini),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    auto_engine = getattr(request.app.state, "auto_engine", None)
    if auto_engine:
        auto_engine.assert_not_emergency_stopped()

    if not consent_confirmed:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "VISION_CONSENT_REQUIRED",
                "message": (
                    "Explicit user consent is required before sending an image or screenshot "
                    "to NOVA Vision."
                ),
            },
        )

    mime = (image.content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_IMAGE_MIMES:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "UNSUPPORTED_IMAGE_TYPE",
                "message": (
                    f"Unsupported image MIME type '{mime or 'unknown'}'. "
                    "Allowed types: PNG, JPEG, WebP."
                ),
            },
        )

    raw = await image.read()
    if not raw or len(raw) > MAX_VISION_BYTES:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "IMAGE_SIZE_INVALID",
                "message": "Image must be non-empty and under 10 MB.",
            },
        )

    if not gemini.is_configured:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "AI_PROVIDER_UNCONFIGURED",
                "message": "GEMINI_API_KEY is not configured for NOVA Vision analysis.",
            },
        )

    started = time.perf_counter()
    prefs = storage.get_preferences(owner_id=user.uid)
    model_id = prefs.preferred_model or gemini.settings.nova_default_model
    instruction = f"{VISION_MODE_PROMPTS[mode]}\n\nUser request: {prompt.strip()[:1500]}"

    def _run_vision() -> str:
        client = gemini._get_client()  # noqa: SLF001
        response = client.models.generate_content(
            model=model_id,
            contents=[
                types.Part.from_bytes(data=raw, mime_type=mime),
                instruction,
            ],
        )
        return (response.text or "").strip()

    try:
        analysis = await asyncio.to_thread(_run_vision)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "code": "VISION_ANALYSIS_FAILED",
                "message": f"NOVA Vision analysis failed ({type(exc).__name__}).",
            },
        ) from exc

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    filename = image.filename or "uploaded_image"
    storage.log_activity(
        action="vision.image_analyzed",
        detail=f"Analyzed '{filename}' ({mode}, {len(raw)} bytes, zero disk retention)",
        status="success",
        agent_id="nova_vision",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return {
        "analysis": analysis,
        "model": model_id,
        "mode": mode,
        "filename": filename,
        "size_bytes": len(raw),
        "image_retained_on_disk": False,
        "latency_ms": elapsed_ms,
    }


# --- Local AI Mode (Ollama) ---


@router.get("/local-ai/status")
async def local_ai_status(
    ollama: OllamaService = Depends(get_ollama),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    return await ollama.get_status()


@router.post("/local-ai/chat")
async def local_ai_chat(
    payload: LocalAiChatPayload,
    ollama: OllamaService = Depends(get_ollama),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    res = await ollama.generate(prompt=payload.prompt, model=payload.model)
    storage.log_activity(
        action="local_ai.chat",
        detail=f"Generated local Ollama response via '{payload.model}' ({res['latency_ms']} ms)",
        status="success",
        agent_id="nova_core",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return res


# --- Genuine Recorded Analytics ---


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?;",
        (table_name,),
    ).fetchone()
    return row is not None


@router.get("/analytics/summary")
async def analytics_summary(
    request: Request,
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Return strictly genuine counts recorded in NOVA SQLite tables (zero fabricated metrics)."""
    uid = user.uid
    db_path = storage.db_path
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        def count_sql(table: str, where: str = "owner_id = ?", params: tuple = (uid,)) -> int:
            if not _table_exists(conn, table):
                return 0
            row = conn.execute(
                f"SELECT COUNT(*) AS c FROM {table} WHERE {where};", params
            ).fetchone()
            return int(row["c"]) if row else 0

        conversations_count = count_sql("conversations")
        messages_count = 0
        prompt_tokens = 0
        completion_tokens = 0
        if _table_exists(conn, "messages") and _table_exists(conn, "conversations"):
            rows = conn.execute(
                """
                SELECT m.token_usage_json
                FROM messages m
                JOIN conversations c ON c.id = m.conversation_id
                WHERE c.owner_id = ?;
                """,
                (uid,),
            ).fetchall()
            messages_count = len(rows)
            for r in rows:
                if r["token_usage_json"]:
                    try:
                        usage = json.loads(r["token_usage_json"])
                        prompt_tokens += int(usage.get("prompt_tokens") or 0)
                        completion_tokens += int(
                            usage.get("output_tokens") or usage.get("completion_tokens") or 0
                        )
                    except (ValueError, TypeError):
                        continue

        total_tokens = prompt_tokens + completion_tokens
        # Clearly marked estimate using standard Flash reference rates ($0.15/1M in, $0.60/1M out)
        estimated_cost_usd = round(
            (prompt_tokens / 1_000_000) * 0.15 + (completion_tokens / 1_000_000) * 0.60, 6
        )

        tasks_total = count_sql("tasks")
        tasks_completed = count_sql("tasks", "owner_id = ? AND completed = 1")
        habits_count = count_sql("habits")
        flashcards_count = count_sql("flashcards")
        reminders_count = count_sql("reminders")
        documents_count = count_sql("documents")
        memories_count = count_sql("memories")

        agent_runs_total = count_sql("agent_runs")
        agent_runs_success = count_sql("agent_runs", "owner_id = ? AND status = 'completed'")
        agent_success_rate = (
            round((agent_runs_success / agent_runs_total) * 100, 1)
            if agent_runs_total > 0
            else None
        )

        workflows_total = count_sql("workflows")
        workflow_runs_total = count_sql("workflow_runs")
        approvals_total = count_sql("approvals")
        approvals_pending = count_sql("approvals", "owner_id = ? AND status = 'pending'")

        security_events = count_sql(
            "activity_logs",
            "owner_id = ? AND (action LIKE 'security.%' OR action LIKE 'guard.%' "
            "OR action LIKE 'approval.%')",
        )
        error_events = count_sql(
            "activity_logs",
            "owner_id = ? AND status IN ('error', 'blocked')",
        )

        daily_counts: Counter[str] = Counter()
        if _table_exists(conn, "activity_logs"):
            ts_rows = conn.execute(
                """
                SELECT timestamp FROM activity_logs
                WHERE owner_id = ?
                ORDER BY timestamp DESC LIMIT 500;
                """,
                (uid,),
            ).fetchall()
            for r in ts_rows:
                day = str(r["timestamp"])[:10]
                if len(day) == 10:
                    daily_counts[day] += 1

        daily_series = [
            {"date": d, "events": daily_counts[d]} for d in sorted(daily_counts.keys())[-7:]
        ]
    finally:
        conn.close()

    auto_engine = getattr(request.app.state, "auto_engine", None)
    return {
        "productivity": {
            "tasks_total": tasks_total,
            "tasks_completed": tasks_completed,
            "habits_count": habits_count,
            "flashcards_count": flashcards_count,
            "reminders_count": reminders_count,
        },
        "ai_usage": {
            "conversations_count": conversations_count,
            "messages_count": messages_count,
            "measured_prompt_tokens": prompt_tokens,
            "measured_completion_tokens": completion_tokens,
            "measured_total_tokens": total_tokens,
            "estimated_cost_usd": estimated_cost_usd,
            "cost_is_estimate": True,
            "cost_note": (
                "Token counts are measured from API responses; USD cost is an estimate "
                "using Gemini Flash reference rates ($0.15/1M input, $0.60/1M output)."
            ),
        },
        "intelligence": {
            "agent_runs_total": agent_runs_total,
            "agent_runs_success": agent_runs_success,
            "agent_success_rate_pct": agent_success_rate,
            "workflows_total": workflows_total,
            "workflow_runs_total": workflow_runs_total,
            "approvals_total": approvals_total,
            "approvals_pending": approvals_pending,
            "documents_indexed": documents_count,
            "memories_stored": memories_count,
        },
        "security": {
            "security_events_count": security_events,
            "blocked_or_error_events_count": error_events,
            "emergency_stop_active": bool(auto_engine and auto_engine.is_emergency_stopped),
        },
        "daily_activity": daily_series,
    }
