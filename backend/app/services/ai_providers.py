"""Modular AI provider abstraction for NOVA AI (Gemini primary, Ollama local, OpenAI optional)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol, runtime_checkable

ProviderAvailability = Literal["operational", "configured", "offline", "unconfigured", "disabled"]


@dataclass
class ProviderSummary:
    """Safe, secret-free summary of a registered AI provider."""

    id: str
    name: str
    kind: Literal["cloud", "local"]
    enabled: bool
    configured: bool
    availability: ProviderAvailability
    requires_billing: bool
    notes: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "enabled": self.enabled,
            "configured": self.configured,
            "availability": self.availability,
            "requires_billing": self.requires_billing,
            "notes": self.notes,
        }


@runtime_checkable
class AIProviderInterface(Protocol):
    """Unified interface for current and future NOVA AI model providers."""

    provider_id: str
    display_name: str

    @property
    def is_configured(self) -> bool: ...

    async def get_provider_summary(self) -> ProviderSummary: ...


class ProviderRegistry:
    """Tracks primary and optional AI providers without enabling unconfigured paid services."""

    def __init__(self, *, gemini: Any, ollama: Any, settings: Any) -> None:
        self.gemini = gemini
        self.ollama = ollama
        self.settings = settings

    async def list_providers(self) -> list[dict[str, Any]]:
        gemini_configured = bool(self.gemini and self.gemini.is_configured)
        gemini_status = (
            self.gemini.diagnostics.status
            if hasattr(self.gemini, "diagnostics")
            else "unconfigured"
        )
        gemini_avail: ProviderAvailability = (
            "operational"
            if gemini_status in ("ai_operational", "fallback_active")
            else "configured"
            if gemini_configured
            else "unconfigured"
        )

        ollama_status = (
            await self.ollama.get_status()
            if self.ollama is not None
            else {"available": False, "models": []}
        )
        ollama_avail: ProviderAvailability = (
            "operational" if ollama_status.get("available") else "offline"
        )

        openai_key = bool(getattr(self.settings, "openai_api_key", None))

        providers = [
            ProviderSummary(
                id="gemini",
                name="Google Gemini (google-genai)",
                kind="cloud",
                enabled=gemini_configured,
                configured=gemini_configured,
                availability=gemini_avail,
                requires_billing=False,
                notes=(
                    "Primary AI provider with dynamic model discovery, jittered retries, "
                    "and authorised fallback routing."
                ),
            ),
            ProviderSummary(
                id="ollama",
                name="Ollama (Local On-Device AI)",
                kind="local",
                enabled=bool(ollama_status.get("available")),
                configured=bool(ollama_status.get("available")),
                availability=ollama_avail,
                requires_billing=False,
                notes=(
                    f"Local runtime on {ollama_status.get('base_url', 'http://127.0.0.1:11434')} "
                    f"({len(ollama_status.get('models', []))} local models)."
                    if ollama_status.get("available")
                    else "Optional local provider; currently offline. Start Ollama to enable."
                ),
            ),
            ProviderSummary(
                id="openai",
                name="OpenAI (Optional Future Provider)",
                kind="cloud",
                enabled=False,
                configured=openai_key,
                availability="disabled" if not openai_key else "configured",
                requires_billing=True,
                notes=(
                    "Disabled by default. NOVA never routes to external paid providers without "
                    "explicit user configuration and approval."
                ),
            ),
        ]
        return [p.to_dict() for p in providers]
