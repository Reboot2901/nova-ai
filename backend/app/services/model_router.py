"""Dynamic Gemini model discovery, intelligent routing, health tracking & diagnostics."""

from __future__ import annotations

import logging
import random
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.config import SUPPORTED_GEMINI_MODELS
from app.services.storage import utc_now_iso

logger = logging.getLogger(__name__)

RoutingMode = Literal["auto", "fast", "balanced", "advanced", "local", "manual"]

AIStatusCode = Literal[
    "unconfigured",
    "ai_configured",
    "connecting",
    "ai_operational",
    "processing",
    "retrying",
    "fallback_active",
    "service_degraded",
    "rate_limited",
    "authentication_failed",
    "provider_unavailable",
]

AI_STATUS_LABELS: dict[str, str] = {
    "unconfigured": "Unconfigured",
    "ai_configured": "AI Configured",
    "connecting": "Connecting",
    "ai_operational": "AI Operational",
    "processing": "Processing",
    "retrying": "Retrying",
    "fallback_active": "Fallback Active",
    "service_degraded": "Service Degraded",
    "rate_limited": "Rate Limited",
    "authentication_failed": "Authentication Failed",
    "provider_unavailable": "Provider Unavailable",
}

ModelAvailabilityState = Literal[
    "operational",
    "configured",
    "degraded",
    "rate_limited",
    "unavailable",
    "unconfigured",
]

# Non-chat / specialised media or deprecated identifiers filtered out of chat model dropdowns
EXCLUDED_MODEL_SUBSTRINGS = (
    "-tts",
    "-image",
    "nano-banana",
    "-transcribe",
    "lyria",
    "robotics",
    "computer-use",
    "deep-research",
    "antigravity",
    "embedding",
    "aqa",
    "imagen",
    "veo",
    "gemma-",
    "customtools",
    "gemini-2.5-pro",
    "gemini-2.5-flash-lite",
    "gemini-4-argon",
)

# Routing priority rankings across authorised Gemini chat models (ordered by reliability & fit)
MODE_PRIORITY: dict[str, tuple[str, ...]] = {
    "auto": (
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash",
        "gemini-flash-lite-latest",
        "gemini-3.1-flash-lite",
        "gemini-3.7-flash",
        "gemini-3.5-flash",
        "gemini-4-hydrogen",
        "gemini-flash-latest",
    ),
    "fast": (
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash",
        "gemini-flash-lite-latest",
        "gemini-3.1-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.8-flash",
    ),
    "balanced": (
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-2.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.7-flash",
        "gemini-flash-lite-latest",
        "gemini-3.1-flash-lite",
    ),
    "advanced": (
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-2.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-4-neon",
        "gemini-4-carbon",
    ),
}

# Models requiring paid/higher quota tier on free keys (never auto-selected in fallback)
QUOTA_RESTRICTED_MODELS = frozenset({"gemini-4-neon", "gemini-4-carbon", "gemini-pro-latest"})

RETRY_AFTER_RE = re.compile(r"(?i)retry(?:[\s_-]+(?:after|in|delay))?[:=\s]+(\d+(?:\.\d+)?)\s*s?")


def extract_retry_delay_seconds(exc: Exception) -> float | None:
    """Extract provider-supplied retry delay hint (Retry-After header or error message)."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) if response is not None else None
    if headers:
        raw = headers.get("retry-after") or headers.get("Retry-After")
        if raw:
            try:
                return max(0.2, min(float(raw), 10.0))
            except ValueError:
                pass
    match = RETRY_AFTER_RE.search(str(exc))
    if match:
        try:
            return max(0.2, min(float(match.group(1)), 10.0))
        except ValueError:
            pass
    return None


def compute_backoff_seconds(
    attempt_index: int,
    *,
    provider_hint: float | None = None,
    base_delay: float = 0.65,
    max_delay: float = 4.0,
) -> float:
    """Bounded exponential backoff with ±25% jitter, respecting provider hints up to max_delay."""
    if provider_hint is not None:
        return round(min(max(provider_hint, 0.2), max_delay), 3)
    raw = min(base_delay * (2**attempt_index), max_delay)
    jitter = raw * random.uniform(-0.25, 0.25)
    return round(max(0.2, min(raw + jitter, max_delay)), 3)


def is_chat_capable_model(model_id: str) -> bool:
    """Return True if a discovered Gemini model ID is suitable for text chat generation."""
    lowered = model_id.lower().strip()
    if not lowered.startswith("gemini-"):
        return False
    return not any(token in lowered for token in EXCLUDED_MODEL_SUBSTRINGS)


def infer_model_tier(model_id: str) -> tuple[str, str, bool]:
    """Derive human tier, concise description, and recommended badge for discovered models."""
    low = model_id.lower()
    if "flash-lite" in low:
        return (
            "Fast",
            "Low-latency Flash-Lite model with high availability for responsive everyday chat.",
            low == "gemini-3.5-flash-lite",
        )
    if "2.5-flash" in low:
        return (
            "Reliable",
            "Stable, fast Gemini 2.5 Flash model suited for reliable fallback & daily queries.",
            False,
        )
    if "3.8-flash" in low:
        return (
            "Balanced",
            "Latest Gemini 3.8 Flash model for high-quality reasoning, coding, and chat.",
            True,
        )
    if "3.6-flash" in low or "3.7-flash" in low or "3.5-flash" in low:
        return (
            "Balanced",
            "General-purpose Gemini 3.x Flash model for daily conversations and summaries.",
            False,
        )
    if "4-carbon" in low or "4-neon" in low or "pro" in low:
        return (
            "Advanced",
            "Higher-tier reasoning model (availability depends on account quota tier).",
            False,
        )
    if "4-hydrogen" in low:
        return (
            "Advanced",
            "Next-generation Gemini 4 Hydrogen model for complex reasoning.",
            False,
        )
    return (
        "General",
        "Authorised Gemini generateContent model discovered via official API.",
        False,
    )


@dataclass
class ModelHealthRecord:
    """Live runtime availability & latency telemetry for a single model ID."""

    availability: ModelAvailabilityState = "configured"
    cooldown_until: float = 0.0
    last_error_code: str | None = None
    last_checked_at: str | None = None
    last_success_at: str | None = None
    last_latency_ms: int | None = None
    consecutive_failures: int = 0
    total_successes: int = 0

    def effective_availability(self, now_mono: float | None = None) -> ModelAvailabilityState:
        now = now_mono if now_mono is not None else time.monotonic()
        if self.availability == "unavailable":
            return "unavailable"
        if self.availability in ("degraded", "rate_limited") and now >= self.cooldown_until:
            return "configured"
        return self.availability


@dataclass
class DiscoveredModel:
    id: str
    label: str
    provider: str
    tier: str
    description: str
    input_token_limit: int
    output_token_limit: int
    recommended: bool = False
    discovered: bool = True
    supports_generation: bool = True
    available_for_routing: bool = True
    availability_status: ModelAvailabilityState = "configured"
    last_error_code: str | None = None
    last_checked_at: str | None = None
    last_latency_ms: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "provider": self.provider,
            "tier": self.tier,
            "description": self.description,
            "input_token_limit": self.input_token_limit,
            "output_token_limit": self.output_token_limit,
            "recommended": self.recommended,
            "discovered": self.discovered,
            "supports_generation": self.supports_generation,
            "available_for_routing": self.available_for_routing,
            "availability_status": self.availability_status,
            "last_error_code": self.last_error_code,
            "last_checked_at": self.last_checked_at,
            "last_latency_ms": self.last_latency_ms,
        }


@dataclass
class AIDiagnosticsState:
    """Thread-safe tracker of genuine AI operational status, retries, fallbacks & errors."""

    status: AIStatusCode = "unconfigured"
    configured_provider: str = "Google Gemini (google-genai)"
    selected_model: str = "gemini-3.8-flash"
    last_model_used: str | None = None
    last_success_at: str | None = None
    last_failure_at: str | None = None
    last_latency_ms: int | None = None
    recent_error_code: str | None = None
    recent_error_message: str | None = None
    retry_count: int = 0
    fallback_count: int = 0
    last_token_usage: dict[str, int] | None = None
    active_requests: int = 0
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def sync_configuration(self, *, is_configured: bool, default_model: str) -> None:
        with self._lock:
            self.selected_model = default_model
            if not is_configured:
                self.status = "unconfigured"
            elif self.status == "unconfigured":
                self.status = "ai_configured"

    def mark_processing(self, model: str) -> None:
        with self._lock:
            self.selected_model = model
            self.active_requests += 1
            self.status = "processing"

    def mark_retrying(self, model: str, error_code: str) -> None:
        with self._lock:
            self.retry_count += 1
            self.recent_error_code = error_code
            self.status = "retrying"

    def mark_success(
        self,
        *,
        requested_model: str,
        actual_model: str,
        latency_ms: int,
        token_usage: dict[str, int] | None,
        fallback_used: bool,
    ) -> None:
        with self._lock:
            self.active_requests = max(0, self.active_requests - 1)
            self.selected_model = requested_model
            self.last_model_used = actual_model
            self.last_success_at = utc_now_iso()
            self.last_latency_ms = latency_ms
            self.last_token_usage = token_usage
            if fallback_used:
                self.fallback_count += 1
                self.status = "fallback_active"
            else:
                self.recent_error_code = None
                self.recent_error_message = None
                self.status = "ai_operational"

    def mark_failure(
        self,
        *,
        requested_model: str,
        error_code: str,
        error_message: str,
        latency_ms: int | None = None,
    ) -> None:
        with self._lock:
            self.active_requests = max(0, self.active_requests - 1)
            self.selected_model = requested_model
            self.last_failure_at = utc_now_iso()
            if latency_ms is not None:
                self.last_latency_ms = latency_ms
            self.recent_error_code = error_code
            self.recent_error_message = error_message[:280]

            if error_code == "AI_PROVIDER_UNCONFIGURED":
                self.status = "unconfigured"
            elif error_code == "AI_PROVIDER_AUTH_ERROR":
                self.status = "authentication_failed"
            elif error_code == "AI_PROVIDER_RATE_LIMITED":
                self.status = "rate_limited"
            elif error_code in ("AI_PROVIDER_OVERLOADED", "AI_PROVIDER_TIMEOUT"):
                self.status = "service_degraded"
            else:
                self.status = "provider_unavailable"

    def snapshot(
        self,
        *,
        is_configured: bool,
        discovered_count: int,
        operational_count: int,
        routing_mode: str,
        auto_fallback_enabled: bool,
        fallback_models: list[str],
    ) -> dict[str, Any]:
        with self._lock:
            effective_status: AIStatusCode = self.status if is_configured else "unconfigured"
            return {
                "ai_status": effective_status,
                "ai_status_label": AI_STATUS_LABELS.get(effective_status, "AI Configured"),
                "configured_provider": self.configured_provider,
                "api_configured": is_configured,
                "backend_connected": True,
                "selected_model": self.selected_model,
                "actual_model_last_used": self.last_model_used,
                "routing_mode": routing_mode,
                "auto_fallback_enabled": auto_fallback_enabled,
                "fallback_models": fallback_models,
                "last_successful_request": self.last_success_at,
                "last_failed_request": self.last_failure_at,
                "response_latency_ms": self.last_latency_ms,
                "recent_error_code": self.recent_error_code,
                "recent_error_message": self.recent_error_message,
                "retry_count": self.retry_count,
                "fallback_count": self.fallback_count,
                "last_token_usage": self.last_token_usage,
                "models_discovered_count": discovered_count,
                "operational_models_count": operational_count,
                "provider_availability": (
                    "operational"
                    if effective_status in ("ai_operational", "fallback_active")
                    else "degraded"
                    if effective_status in ("service_degraded", "rate_limited", "retrying")
                    else "configured"
                    if effective_status in ("ai_configured", "connecting", "processing")
                    else "unavailable"
                ),
            }


class ModelRouter:
    """Dynamic model discovery, availability tracking, and intelligent routing."""

    DISCOVERY_TTL_SECONDS = 600.0

    def __init__(self, *, default_model: str = "gemini-3.8-flash") -> None:
        self.default_model = default_model
        self._lock = threading.RLock()
        self._discovered_models: list[DiscoveredModel] = []
        self._discovered_at: float = 0.0
        self._discovered_at_iso: str | None = None
        self._discovery_source: Literal["live_api", "static_fallback", "unconfigured"] = (
            "unconfigured"
        )
        self._health: dict[str, ModelHealthRecord] = {}

    def _baseline_models(self, *, configured: bool) -> list[DiscoveredModel]:
        state: ModelAvailabilityState = "configured" if configured else "unconfigured"
        items: list[DiscoveredModel] = []
        for m in SUPPORTED_GEMINI_MODELS:
            items.append(
                DiscoveredModel(
                    id=m.id,
                    label=m.label,
                    provider="gemini",
                    tier=m.tier,
                    description=m.description,
                    input_token_limit=m.input_limit,
                    output_token_limit=m.output_limit,
                    recommended=m.recommended,
                    discovered=False,
                    supports_generation=True,
                    available_for_routing=configured,
                    availability_status=state,
                )
            )
        return items

    def update_discovered_models(self, raw_models: list[Any]) -> list[DiscoveredModel]:
        """Parse official `client.models.list()` response into chat-capable discovered models."""
        parsed: list[DiscoveredModel] = []
        seen: set[str] = set()
        for raw in raw_models:
            actions = getattr(raw, "supported_actions", None) or []
            if "generateContent" not in actions:
                continue
            model_id = str(getattr(raw, "name", "") or "").removeprefix("models/").strip()
            if not model_id or model_id in seen or not is_chat_capable_model(model_id):
                continue
            seen.add(model_id)
            tier, desc, recommended = infer_model_tier(model_id)
            label = str(getattr(raw, "display_name", "") or model_id).strip()
            in_lim = int(getattr(raw, "input_token_limit", None) or 1_048_576)
            out_lim = int(getattr(raw, "output_token_limit", None) or 65_536)
            parsed.append(
                DiscoveredModel(
                    id=model_id,
                    label=label,
                    provider="gemini",
                    tier=tier,
                    description=desc,
                    input_token_limit=in_lim,
                    output_token_limit=out_lim,
                    recommended=recommended,
                    discovered=True,
                    supports_generation=True,
                    available_for_routing=True,
                    availability_status="configured",
                )
            )

        # Sort preferred / recommended chat models to the top cleanly
        priority_index = {mid: idx for idx, mid in enumerate(MODE_PRIORITY["auto"])}
        parsed.sort(key=lambda m: (priority_index.get(m.id, 999), m.id))

        with self._lock:
            self._discovered_models = parsed
            self._discovered_at = time.monotonic()
            self._discovered_at_iso = utc_now_iso()
            self._discovery_source = "live_api"
        return self.get_catalog(is_configured=True)

    def needs_discovery(self, *, force: bool = False) -> bool:
        with self._lock:
            if force or not self._discovered_models:
                return True
            return (time.monotonic() - self._discovered_at) >= self.DISCOVERY_TTL_SECONDS

    def record_model_success(self, model_id: str, latency_ms: int) -> None:
        now_iso = utc_now_iso()
        with self._lock:
            rec = self._health.setdefault(model_id, ModelHealthRecord())
            rec.availability = "operational"
            rec.cooldown_until = 0.0
            rec.last_error_code = None
            rec.last_checked_at = now_iso
            rec.last_success_at = now_iso
            rec.last_latency_ms = latency_ms
            rec.consecutive_failures = 0
            rec.total_successes += 1

    def record_model_failure(
        self, model_id: str, error_code: str, cooldown_seconds: float | None = None
    ) -> None:
        now_mono = time.monotonic()
        now_iso = utc_now_iso()
        with self._lock:
            rec = self._health.setdefault(model_id, ModelHealthRecord())
            rec.last_error_code = error_code
            rec.last_checked_at = now_iso
            rec.consecutive_failures += 1

            if error_code in ("AI_MODEL_UNAVAILABLE", "AI_INVALID_REQUEST"):
                rec.availability = "unavailable"
                rec.cooldown_until = now_mono + 3600.0
            elif error_code == "AI_PROVIDER_RATE_LIMITED":
                rec.availability = "rate_limited"
                rec.cooldown_until = now_mono + (cooldown_seconds or 300.0)
            elif error_code in (
                "AI_PROVIDER_OVERLOADED",
                "AI_PROVIDER_TIMEOUT",
                "AI_PROVIDER_ERROR",
            ):
                rec.availability = "degraded"
                rec.cooldown_until = now_mono + (cooldown_seconds or 120.0)
            else:
                rec.availability = "degraded"
                rec.cooldown_until = now_mono + (cooldown_seconds or 60.0)

    def get_catalog(self, *, is_configured: bool) -> list[DiscoveredModel]:
        now_mono = time.monotonic()
        with self._lock:
            base = (
                list(self._discovered_models)
                if (is_configured and self._discovered_models)
                else self._baseline_models(configured=is_configured)
            )
            enriched: list[DiscoveredModel] = []
            for item in base:
                rec = self._health.get(item.id)
                eff_status: ModelAvailabilityState = (
                    "unconfigured"
                    if not is_configured
                    else rec.effective_availability(now_mono)
                    if rec
                    else "configured"
                )
                enriched.append(
                    DiscoveredModel(
                        id=item.id,
                        label=item.label,
                        provider=item.provider,
                        tier=item.tier,
                        description=item.description,
                        input_token_limit=item.input_token_limit,
                        output_token_limit=item.output_token_limit,
                        recommended=item.recommended,
                        discovered=item.discovered,
                        supports_generation=item.supports_generation,
                        available_for_routing=(is_configured and eff_status != "unavailable"),
                        availability_status=eff_status,
                        last_error_code=rec.last_error_code if rec else None,
                        last_checked_at=rec.last_checked_at if rec else None,
                        last_latency_ms=rec.last_latency_ms if rec else None,
                    )
                )
            return enriched

    @property
    def discovery_metadata(self) -> dict[str, Any]:
        with self._lock:
            return {
                "discovery_source": self._discovery_source,
                "discovered_at": self._discovered_at_iso,
                "discovered_count": len(self._discovered_models),
            }

    def known_model_ids(self, *, is_configured: bool) -> set[str]:
        return {m.id for m in self.get_catalog(is_configured=is_configured)}

    def is_model_supported(self, model_id: str, *, is_configured: bool) -> bool:
        catalog = self.get_catalog(is_configured=is_configured)
        for m in catalog:
            if m.id == model_id:
                return m.availability_status != "unavailable"
        return False

    def build_candidate_chain(
        self,
        *,
        requested_model: str | None,
        preferred_model: str,
        routing_mode: RoutingMode,
        auto_fallback_enabled: bool,
        custom_fallbacks: list[str],
        is_configured: bool,
    ) -> list[str]:
        """Compute ordered authorised candidate models for this request.

        - Never silently switches to quota-restricted/paid models during automatic fallback.
        - Respects manual mode when auto_fallback_enabled is False.
        - Deprioritises models currently in degraded/rate_limited cooldown behind healthy ones
          when routing_mode == 'auto', while still trying the user's explicit model first in
          manual/balanced/fast/advanced modes.
        """
        catalog = self.get_catalog(is_configured=is_configured)
        available_map = {m.id: m for m in catalog if m.availability_status != "unavailable"}

        primary = (requested_model or preferred_model or self.default_model).strip()
        # Allow explicitly testing an unknown/unsupported model so 404/400 handling is accurate
        explicit_requested = bool(requested_model and requested_model.strip())

        ordered: list[str] = []

        def _append_unique(mid: str) -> None:
            if mid and mid not in ordered:
                ordered.append(mid)

        if routing_mode == "manual":
            _append_unique(primary)
        elif routing_mode == "auto":
            # If user explicitly picked a model that isn't currently degraded, try it first
            primary_meta = available_map.get(primary)
            if primary_meta and primary_meta.availability_status in ("operational", "configured"):
                _append_unique(primary)
            elif explicit_requested and primary not in available_map:
                _append_unique(primary)

            # Then healthy models in auto priority order
            for mid in MODE_PRIORITY["auto"]:
                meta = available_map.get(mid)
                if meta and meta.availability_status in ("operational", "configured"):
                    _append_unique(mid)

            # Then custom user fallbacks if healthy
            for mid in custom_fallbacks:
                meta = available_map.get(mid)
                if meta and meta.availability_status in ("operational", "configured"):
                    _append_unique(mid)

            # Finally include primary if it was temporarily degraded so it gets retried if needed
            if primary in available_map:
                _append_unique(primary)
        else:
            # fast / balanced / advanced: try explicit requested model first, then mode-ranked
            if explicit_requested:
                _append_unique(primary)
            for mid in MODE_PRIORITY.get(routing_mode, MODE_PRIORITY["balanced"]):
                if mid in available_map and mid not in QUOTA_RESTRICTED_MODELS:
                    _append_unique(mid)
            if not explicit_requested and primary in available_map:
                _append_unique(primary)

        if auto_fallback_enabled:
            for mid in custom_fallbacks:
                if mid in available_map and mid not in QUOTA_RESTRICTED_MODELS:
                    _append_unique(mid)
            for mid in MODE_PRIORITY["auto"]:
                if mid in available_map and mid not in QUOTA_RESTRICTED_MODELS:
                    _append_unique(mid)
            # Ensure at least one operational model is included if discovered
            for m in catalog:
                if (
                    m.availability_status == "operational"
                    and m.id not in QUOTA_RESTRICTED_MODELS
                ):
                    _append_unique(m.id)
        else:
            # Strict single-model execution when automatic fallback is disabled
            ordered = ordered[:1] if ordered else [primary]

        # Cap chain length to keep execution bounded
        return ordered[:5] if ordered else [primary]
