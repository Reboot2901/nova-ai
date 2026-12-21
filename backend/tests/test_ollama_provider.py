"""Automated tests for first-class Ollama local AI provider routing, streaming & diagnostics."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models.schemas import MemoryRecord, MessageRecord, UserPreferences
from app.services.gemini_service import GeminiService, GenerationResult, StreamEvent
from app.services.ollama_service import OllamaService
from app.services.storage import NovaStorage


class _FakeOnlineOllama(OllamaService):
    """Deterministic local Ollama mock returning 3 installed models and streaming tokens."""

    async def get_status(self) -> dict[str, Any]:
        return {
            "available": True,
            "status_label": "Online",
            "base_url": self.base_url,
            "models": ["gemma3:4b", "llama3:latest", "mistral:latest"],
            "raw_models": [
                {
                    "name": "gemma3:4b",
                    "size": 3_338_018_048,
                    "details": {"family": "gemma3", "parameter_size": "4.3B"},
                },
                {
                    "name": "llama3:latest",
                    "size": 4_661_224_676,
                    "details": {"family": "llama", "parameter_size": "8.0B"},
                },
                {
                    "name": "mistral:latest",
                    "size": 4_372_824_384,
                    "details": {"family": "llama", "parameter_size": "7.2B"},
                },
            ],
            "processing_location": "local",
            "hardware_note": "Mock local Ollama online.",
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
        target = self.resolve_model(model, ["gemma3:4b", "llama3:latest", "mistral:latest"])
        self.last_model_used = target
        self.last_latency_ms = 42
        return GenerationResult(
            text=f"Local Ollama reply from {target}",
            model=target,
            token_usage={"prompt_tokens": 12, "output_tokens": 8, "total_tokens": 20},
            latency_ms=42,
            requested_model=target,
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
        target = self.resolve_model(model, ["gemma3:4b", "llama3:latest", "mistral:latest"])
        self.last_model_used = target
        self.last_latency_ms = 35
        yield StreamEvent(kind="delta", text="Hello from ", model=target)
        yield StreamEvent(kind="delta", text=f"local {target}!", model=target)
        yield StreamEvent(
            kind="done",
            model=target,
            token_usage={"prompt_tokens": 10, "output_tokens": 6, "total_tokens": 16},
            meta={
                "requested_model": target,
                "model_used": target,
                "fallback_used": False,
                "fallback_reason": None,
                "retry_count": 0,
            },
        )

    async def test_connection(self, *, model: str | None = None) -> dict[str, Any]:
        target = self.resolve_model(model, ["gemma3:4b", "llama3:latest", "mistral:latest"])
        return {
            "ok": True,
            "ai_status": "ai_operational",
            "ai_status_label": "Ollama Operational",
            "requested_model": target,
            "model_used": target,
            "fallback_used": False,
            "latency_ms": 30,
            "token_usage": {"prompt_tokens": 5, "output_tokens": 2, "total_tokens": 7},
            "error_code": None,
            "message": f"Verified live local generation via Ollama ({target}) in 30 ms.",
        }


def test_switch_to_ollama_readiness_models_streaming_and_diagnostics(tmp_path: Path) -> None:
    settings = Settings(
        nova_env="test",
        nova_sqlite_path=str(tmp_path / "ollama.db"),
        gemini_api_key="",  # Explicitly NO Gemini key — Ollama must work 100% standalone!
    )
    app = create_app(
        settings=settings,
        storage=NovaStorage(settings.resolved_sqlite_path),
        gemini=GeminiService(settings),
        ollama=_FakeOnlineOllama(settings),
    )

    with TestClient(app) as client:
        # Switch active provider to Ollama via preferences
        prefs = client.get("/api/v1/preferences").json()
        prefs["ai_provider"] = "ollama"
        prefs["ai_routing_mode"] = "local"
        prefs["preferred_model"] = "gemma3:4b"
        saved = client.put("/api/v1/preferences", json=prefs)
        assert saved.status_code == 200
        assert saved.json()["ai_provider"] == "ollama"
        assert saved.json()["preferred_model"] == "gemma3:4b"

        # Readiness should show Ollama Local Operational even without GEMINI_API_KEY
        ready = client.get("/api/v1/system/readiness").json()
        assert ready["ai_configured"] is True
        assert ready["ai_status"] == "ai_operational"
        assert "Ollama" in ready["ai_provider"]
        assert ready["default_model"] == "gemma3:4b"

        # Models endpoint should list Ollama models first
        models = client.get("/api/v1/models").json()
        assert models["discovery_source"] == "ollama_local_api"
        assert models["default_model"] == "gemma3:4b"
        assert models["models"][0]["provider"] == "ollama"
        assert {m["id"] for m in models["models"] if m["provider"] == "ollama"} == {
            "gemma3:4b",
            "llama3:latest",
            "mistral:latest",
        }

        # Non-streaming chat routes to Ollama
        chat_res = client.post(
            "/api/v1/chat",
            json={"message": "Explain zero trust briefly.", "model": "llama3:latest"},
        )
        assert chat_res.status_code == 200
        assert chat_res.json()["model_used"] == "llama3:latest"
        assert "Local Ollama reply" in chat_res.json()["assistant_message"]["content"]

        # Streaming chat routes to Ollama and persists message
        with client.stream(
            "POST",
            "/api/v1/chat/stream",
            json={"message": "Say hello locally.", "autonomous_actions": False},
        ) as resp:
            assert resp.status_code == 200
            raw = "".join(resp.iter_text())
        assert "Hello from " in raw
        done_json = json.loads(raw.split("event: done\ndata: ")[1].split("\n\n")[0])
        assert done_json["model_used"] == "gemma3:4b"
        assert done_json["assistant_message"]["content"] == "Hello from local gemma3:4b!"

        # Diagnostics & Test AI Connection target Ollama
        diag = client.get("/api/v1/ai/diagnostics").json()
        assert "Ollama" in diag["configured_provider"]
        assert diag["estimated_last_cost_usd"] == 0.0

        probe = client.post("/api/v1/ai/test-connection", json={"model": "gemma3:4b"}).json()
        assert probe["ok"] is True
        assert probe["model_used"] == "gemma3:4b"
