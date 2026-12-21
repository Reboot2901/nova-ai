"""Phase 8 & V2.0 Local AI (Ollama) service with streaming chat, discovery, and diagnostics."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx
from fastapi import HTTPException

from app.core.config import Settings
from app.models.schemas import MemoryRecord, MessageRecord, UserPreferences
from app.services.gemini_service import (
    GenerationResult,
    NovaAIError,
    StreamEvent,
    build_system_instruction,
    format_message_with_attachments,
)
from app.services.storage import utc_now_iso

PREFERRED_LOCAL_ORDER: tuple[str, ...] = (
    "gemma3:4b",
    "llama3.2:latest",
    "llama3:latest",
    "mistral:latest",
    "qwen2.5:latest",
)


def _format_size_gb(size_bytes: int | float | None) -> str:
    if not size_bytes or size_bytes <= 0:
        return "Local"
    gb = float(size_bytes) / (1024**3)
    return f"{gb:.1f} GB Local"


class OllamaService:
    """First-class local Ollama provider supporting discovery, multi-turn chat, and streaming."""

    provider_id = "ollama"
    display_name = "Ollama (Local On-Device)"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.last_successful_request: str | None = None
        self.last_failed_request: str | None = None
        self.last_model_used: str | None = None
        self.last_latency_ms: int | None = None
        self.last_token_usage: dict[str, int] | None = None
        self.recent_error_code: str | None = None
        self.recent_error_message: str | None = None

    async def get_status(self) -> dict[str, Any]:
        """Probe Ollama /api/tags with a short loopback timeout."""
        try:
            async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
            raw_models = data.get("models", []) or []
            models = [m.get("name", "") for m in raw_models if m.get("name")]
            return {
                "available": True,
                "status_label": "Online",
                "base_url": self.base_url,
                "models": models,
                "raw_models": raw_models,
                "processing_location": "local",
                "hardware_note": (
                    "Local Ollama models run strictly on your workstation CPU/GPU; "
                    "prompts stay on-device with zero cloud API quotas."
                ),
            }
        except Exception:
            return {
                "available": False,
                "status_label": "Offline",
                "base_url": self.base_url,
                "models": [],
                "raw_models": [],
                "processing_location": "local",
                "hardware_note": (
                    "Ollama is not running on this machine. Install Ollama (https://ollama.com) "
                    "and pull a local model (e.g., `ollama pull gemma3:4b`) to enable offline "
                    "Local AI mode. Requires >= 8 GB RAM (16 GB+ recommended)."
                ),
            }

    async def list_model_catalog(self) -> list[dict[str, Any]]:
        """Discover installed Ollama models as ModelCatalogItem-compatible dicts."""
        status = await self.get_status()
        if not status.get("available"):
            return []
        now_iso = utc_now_iso()
        raw_models = status.get("raw_models") or []
        names = [m.get("name", "") for m in raw_models if m.get("name")]
        recommended_id = self.resolve_model(None, names)
        items: list[dict[str, Any]] = []
        for entry in raw_models:
            name = str(entry.get("name") or "").strip()
            if not name:
                continue
            details = entry.get("details") or {}
            param_size = details.get("parameter_size") or ""
            family = details.get("family") or "local"
            size_label = _format_size_gb(entry.get("size"))
            label = f"{name} (Ollama)"
            desc = (
                f"On-device Ollama model ({family}"
                + (f", {param_size}" if param_size else "")
                + f", {size_label}). Zero cloud quota."
            )
            items.append(
                {
                    "id": name,
                    "label": label,
                    "provider": "ollama",
                    "tier": f"Local · {param_size or size_label}",
                    "description": desc,
                    "input_token_limit": 32768,
                    "output_token_limit": 4096,
                    "recommended": name == recommended_id,
                    "discovered": True,
                    "supports_generation": True,
                    "available_for_routing": True,
                    "availability_status": "operational",
                    "last_error_code": None,
                    "last_checked_at": now_iso,
                    "last_latency_ms": (
                        self.last_latency_ms if self.last_model_used == name else None
                    ),
                }
            )
        return items

    @staticmethod
    def resolve_model(requested_model: str | None, installed_models: list[str]) -> str:
        """Select the best available installed Ollama model."""
        if requested_model and requested_model in installed_models:
            return requested_model
        for pref in PREFERRED_LOCAL_ORDER:
            if pref in installed_models:
                return pref
        return installed_models[0] if installed_models else (requested_model or "gemma3:4b")

    @staticmethod
    def _build_ollama_messages(
        *,
        history: list[MessageRecord],
        prefs: UserPreferences,
        recalled_memories: list[MemoryRecord] | None = None,
        live_context: str | None = None,
    ) -> list[dict[str, str]]:
        sys_prompt = build_system_instruction(prefs, recalled_memories, live_context=live_context)
        msgs: list[dict[str, str]] = [{"role": "system", "content": sys_prompt}]
        for msg in history[-24:]:
            if msg.role == "system":
                continue
            role = "assistant" if msg.role == "assistant" else "user"
            content = (
                format_message_with_attachments(msg.content, msg.attachments)
                if msg.role == "user"
                else msg.content
            )
            msgs.append({"role": role, "content": content})
        return msgs

    async def generate(self, *, prompt: str, model: str) -> dict[str, Any]:
        """Run a non-streaming local prompt through Ollama /api/generate (Phase 8 compat)."""
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=90.0, trust_env=False) as client:
                resp = await client.post(
                    f"{self.base_url}/api/generate",
                    json={"model": model, "prompt": prompt, "stream": False},
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "OLLAMA_UNAVAILABLE",
                    "message": (
                        f"Local Ollama runtime unavailable at {self.base_url} "
                        f"({type(exc).__name__}). Start Ollama and verify model '{model}' exists."
                    ),
                },
            ) from exc

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "reply": str(data.get("response", "")).strip(),
            "model": model,
            "processing_location": "local",
            "latency_ms": elapsed_ms,
        }

    async def chat(
        self,
        *,
        history: list[MessageRecord],
        prefs: UserPreferences,
        model: str | None = None,
        recalled_memories: list[MemoryRecord] | None = None,
        live_context: str | None = None,
    ) -> GenerationResult:
        """Execute a multi-turn non-streaming completion via Ollama /api/chat."""
        status = await self.get_status()
        if not status.get("available"):
            self.last_failed_request = utc_now_iso()
            self.recent_error_code = "OLLAMA_OFFLINE"
            self.recent_error_message = f"Ollama is offline at {self.base_url}."
            raise NovaAIError(
                code="OLLAMA_OFFLINE",
                status_code=503,
                retryable=True,
                message=(
                    f"Local Ollama server is not reachable at {self.base_url}. "
                    "Start Ollama or switch provider to Gemini in Settings."
                ),
            )
        installed = status.get("models") or []
        if not installed:
            raise NovaAIError(
                code="OLLAMA_NO_MODELS",
                status_code=503,
                retryable=False,
                message=(
                    "Ollama is running but no local models are installed. "
                    "Run `ollama pull gemma3:4b`."
                ),
            )

        target_model = self.resolve_model(model or prefs.preferred_model, installed)
        messages = self._build_ollama_messages(
            history=history,
            prefs=prefs,
            recalled_memories=recalled_memories,
            live_context=live_context,
        )
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
                resp = await client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": target_model,
                        "messages": messages,
                        "stream": False,
                        "options": {
                            "temperature": prefs.temperature,
                            "num_predict": min(prefs.max_output_tokens, 4096),
                        },
                    },
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            self.last_failed_request = utc_now_iso()
            self.recent_error_code = "OLLAMA_ERROR"
            self.recent_error_message = f"Ollama request failed ({type(exc).__name__})."
            raise NovaAIError(
                code="OLLAMA_ERROR",
                status_code=502,
                retryable=True,
                message=(
                    f"Local Ollama model '{target_model}' failed to respond ({type(exc).__name__})."
                ),
            ) from exc

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        text = str((data.get("message") or {}).get("content") or "").strip()
        p_tok = int(data.get("prompt_eval_count") or 0)
        o_tok = int(data.get("eval_count") or 0)
        usage = (
            {"prompt_tokens": p_tok, "output_tokens": o_tok, "total_tokens": p_tok + o_tok}
            if (p_tok or o_tok)
            else None
        )
        self.last_successful_request = utc_now_iso()
        self.last_model_used = target_model
        self.last_latency_ms = elapsed_ms
        self.last_token_usage = usage
        self.recent_error_code = None
        self.recent_error_message = None

        return GenerationResult(
            text=text,
            model=target_model,
            token_usage=usage,
            latency_ms=elapsed_ms,
            requested_model=model or target_model,
            fallback_used=bool(model and model != target_model),
            fallback_reason=(
                f"Switched to installed local model {target_model}"
                if (model and model != target_model)
                else None
            ),
            retry_count=0,
            attempted_models=[target_model],
        )

    async def stream_chat_events(
        self,
        *,
        history: list[MessageRecord],
        prefs: UserPreferences,
        model: str | None = None,
        recalled_memories: list[MemoryRecord] | None = None,
        cancel_event: asyncio.Event | None = None,
        live_context: str | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Stream live tokens from local Ollama /api/chat as NOVA StreamEvents."""
        status = await self.get_status()
        if not status.get("available"):
            self.last_failed_request = utc_now_iso()
            self.recent_error_code = "OLLAMA_OFFLINE"
            self.recent_error_message = f"Ollama is offline at {self.base_url}."
            raise NovaAIError(
                code="OLLAMA_OFFLINE",
                status_code=503,
                retryable=True,
                message=(
                    f"Local Ollama server is not reachable at {self.base_url}. "
                    "Start Ollama or switch provider to Gemini in Settings."
                ),
            )
        installed = status.get("models") or []
        if not installed:
            raise NovaAIError(
                code="OLLAMA_NO_MODELS",
                status_code=503,
                retryable=False,
                message="Ollama has no installed local models. Run `ollama pull gemma3:4b`.",
            )

        requested = model or prefs.preferred_model
        target_model = self.resolve_model(requested, installed)
        fallback_used = bool(requested and requested != target_model)
        if fallback_used:
            yield StreamEvent(
                kind="status",
                model=target_model,
                meta={
                    "state": "fallback",
                    "from_model": requested,
                    "to_model": target_model,
                    "reason": f"Routed to installed local Ollama model {target_model}",
                },
            )

        messages = self._build_ollama_messages(
            history=history,
            prefs=prefs,
            recalled_memories=recalled_memories,
            live_context=live_context,
        )
        started = time.perf_counter()
        usage: dict[str, int] | None = None
        yielded_any = False

        try:
            async with (
                httpx.AsyncClient(timeout=180.0, trust_env=False) as client,
                client.stream(
                    "POST",
                    f"{self.base_url}/api/chat",
                    json={
                        "model": target_model,
                        "messages": messages,
                        "stream": True,
                        "options": {
                            "temperature": prefs.temperature,
                            "num_predict": min(prefs.max_output_tokens, 4096),
                        },
                    },
                ) as resp,
            ):
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if cancel_event and cancel_event.is_set():
                        return
                    if not line.strip():
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    delta = str((chunk.get("message") or {}).get("content") or "")
                    if delta:
                        yielded_any = True
                        yield StreamEvent(kind="delta", text=delta, model=target_model)
                    if chunk.get("done"):
                        p_tok = int(chunk.get("prompt_eval_count") or 0)
                        o_tok = int(chunk.get("eval_count") or 0)
                        if p_tok or o_tok:
                            usage = {
                                "prompt_tokens": p_tok,
                                "output_tokens": o_tok,
                                "total_tokens": p_tok + o_tok,
                            }
                        break
        except Exception as exc:
            self.last_failed_request = utc_now_iso()
            self.recent_error_code = "OLLAMA_STREAM_ERROR"
            self.recent_error_message = f"Ollama stream failed ({type(exc).__name__})."
            raise NovaAIError(
                code="AI_STREAM_INTERRUPTED" if yielded_any else "OLLAMA_ERROR",
                status_code=502,
                retryable=True,
                partial_content_received=yielded_any,
                message=(
                    f"Local Ollama model '{target_model}' interrupted or failed "
                    f"({type(exc).__name__})."
                ),
            ) from exc

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        self.last_successful_request = utc_now_iso()
        self.last_model_used = target_model
        self.last_latency_ms = elapsed_ms
        self.last_token_usage = usage
        self.recent_error_code = None
        self.recent_error_message = None

        yield StreamEvent(
            kind="done",
            model=target_model,
            token_usage=usage,
            meta={
                "requested_model": requested,
                "model_used": target_model,
                "fallback_used": fallback_used,
                "fallback_reason": (
                    f"Routed to installed local model {target_model}" if fallback_used else None
                ),
                "retry_count": 0,
            },
        )

    async def test_connection(self, *, model: str | None = None) -> dict[str, Any]:
        """Run a real small generation check against local Ollama."""
        status = await self.get_status()
        if not status.get("available"):
            self.last_failed_request = utc_now_iso()
            self.recent_error_code = "OLLAMA_OFFLINE"
            self.recent_error_message = f"Ollama not reachable at {self.base_url}."
            return {
                "ok": False,
                "ai_status": "provider_unavailable",
                "ai_status_label": "Ollama Offline",
                "requested_model": model or "gemma3:4b",
                "model_used": None,
                "fallback_used": False,
                "latency_ms": 0,
                "error_code": "OLLAMA_OFFLINE",
                "message": f"Ollama is offline at {self.base_url}. Start Ollama and retry.",
            }
        installed = status.get("models") or []
        target = self.resolve_model(model, installed)
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=90.0, trust_env=False) as client:
                resp = await client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": target,
                        "messages": [{"role": "user", "content": "Reply with OK."}],
                        "stream": False,
                        "options": {"num_predict": 16, "temperature": 0.0},
                    },
                )
                resp.raise_for_status()
                data = resp.json()
            latency_ms = int((time.perf_counter() - started) * 1000)
            p_tok = int(data.get("prompt_eval_count") or 0)
            o_tok = int(data.get("eval_count") or 0)
            usage = (
                {"prompt_tokens": p_tok, "output_tokens": o_tok, "total_tokens": p_tok + o_tok}
                if (p_tok or o_tok)
                else None
            )
            self.last_successful_request = utc_now_iso()
            self.last_model_used = target
            self.last_latency_ms = latency_ms
            self.last_token_usage = usage
            self.recent_error_code = None
            self.recent_error_message = None
            return {
                "ok": True,
                "ai_status": "ai_operational",
                "ai_status_label": "Ollama Operational",
                "requested_model": model or target,
                "model_used": target,
                "fallback_used": bool(model and model != target),
                "attempted_models": [target],
                "latency_ms": latency_ms,
                "token_usage": usage,
                "error_code": None,
                "message": (
                    f"Verified live local generation via Ollama ({target}) in {latency_ms} ms."
                ),
            }
        except Exception as exc:
            latency_ms = int((time.perf_counter() - started) * 1000)
            self.last_failed_request = utc_now_iso()
            self.recent_error_code = "OLLAMA_ERROR"
            self.recent_error_message = f"Ollama probe failed ({type(exc).__name__})."
            return {
                "ok": False,
                "ai_status": "provider_unavailable",
                "ai_status_label": "Ollama Error",
                "requested_model": target,
                "model_used": None,
                "fallback_used": False,
                "latency_ms": latency_ms,
                "error_code": "OLLAMA_ERROR",
                "message": f"Local Ollama test failed for '{target}' ({type(exc).__name__}).",
            }
