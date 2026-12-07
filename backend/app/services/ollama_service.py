"""Phase 8 Local AI (Ollama) service with honest availability detection."""

from __future__ import annotations

import time
from typing import Any

import httpx
from fastapi import HTTPException

from app.core.config import Settings


class OllamaService:
    """Interfaces with an optional local Ollama runtime without fabricating status."""

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")

    async def get_status(self) -> dict[str, Any]:
        """Probe Ollama /api/tags with a short loopback timeout."""
        try:
            async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            return {
                "available": True,
                "status_label": "Online",
                "base_url": self.base_url,
                "models": models,
                "processing_location": "local",
                "hardware_note": (
                    "Local Ollama models run strictly on your workstation CPU/GPU; "
                    "prompts stay on-device."
                ),
            }
        except Exception:
            return {
                "available": False,
                "status_label": "Offline",
                "base_url": self.base_url,
                "models": [],
                "processing_location": "local",
                "hardware_note": (
                    "Ollama is not running on this machine. Install Ollama (https://ollama.com) "
                    "and pull a local model (e.g., `ollama pull llama3.2`) to enable offline "
                    "Local AI mode. Requires >= 8 GB RAM (16 GB+ recommended)."
                ),
            }

    async def generate(self, *, prompt: str, model: str) -> dict[str, Any]:
        """Run a non-streaming local prompt through Ollama."""
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=45.0, trust_env=False) as client:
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
