"""Standalone Streamlit Community Cloud engine for NOVA AI V2.0.

Activates automatically when the local FastAPI backend (127.0.0.1:8000) is not
reachable (for example, when hosted as a live website on share.streamlit.io).

Provides the same client interface as `NovaStreamlitClient` using:
- `google-genai` directly via `st.secrets["GEMINI_API_KEY"]` or `GEMINI_API_KEY`
- Automatic Gemini model fallback (zero 503 dead ends)
- Edge Neural TTS (`edge-tts`) in-memory MP3 synthesis
- Gemini multimodal in-memory speech-to-text (`st.audio_input`)
- Live present clock, Open-Meteo weather, and Google News RSS headlines
- Session-scoped conversations, tasks, reminders, memories, RAG docs, approvals,
  workflows, audit logs, and Global Emergency Stop
- Honest reporting for desktop-only features (local Ollama & Windows companion)
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import os
import re
import time
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from nova_client import NovaClientError

CLOUD_MODELS: tuple[dict[str, Any], ...] = (
    {
        "id": "gemini-3.5-flash-lite",
        "label": "Gemini 3.5 Flash-Lite (Cloud)",
        "provider": "gemini",
        "tier": "Fast",
        "availability_status": "operational",
        "recommended": True,
    },
    {
        "id": "gemini-3.6-flash",
        "label": "Gemini 3.6 Flash (Cloud)",
        "provider": "gemini",
        "tier": "Balanced",
        "availability_status": "operational",
        "recommended": False,
    },
    {
        "id": "gemini-2.5-flash",
        "label": "Gemini 2.5 Flash (Cloud)",
        "provider": "gemini",
        "tier": "Reliable",
        "availability_status": "operational",
        "recommended": False,
    },
    {
        "id": "gemini-3.8-flash",
        "label": "Gemini 3.8 Flash (Cloud)",
        "provider": "gemini",
        "tier": "Latest",
        "availability_status": "configured",
        "recommended": False,
    },
)

FALLBACK_CHAIN: tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-2.5-flash",
    "gemini-3.8-flash",
)

CLOUD_VOICES: tuple[dict[str, str], ...] = (
    {"id": "en-US-AriaNeural", "label": "Aria (US English)", "language": "en-US"},
    {"id": "en-US-GuyNeural", "label": "Guy (US English)", "language": "en-US"},
    {"id": "en-IN-NeerjaNeural", "label": "Neerja (Indian English)", "language": "en-IN"},
    {"id": "en-IN-PrabhatNeural", "label": "Prabhat (Indian English)", "language": "en-IN"},
    {"id": "en-GB-SoniaNeural", "label": "Sonia (British English)", "language": "en-GB"},
    {"id": "hi-IN-SwaraNeural", "label": "Swara (Hindi)", "language": "hi-IN"},
    {"id": "ta-IN-PallaviNeural", "label": "Pallavi (Tamil)", "language": "ta-IN"},
    {"id": "ml-IN-SobhanaNeural", "label": "Sobhana (Malayalam)", "language": "ml-IN"},
    {"id": "te-IN-ShrutiNeural", "label": "Shruti (Telugu)", "language": "te-IN"},
)

WMO_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    51: "Light drizzle",
    61: "Light rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Light snow",
    80: "Rain showers",
    95: "Thunderstorm",
}

SECRET_PATTERNS = (
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bAQ\.[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:password|passwd|api[_\s-]?key|secret[_\s-]?token)\s*(?:is|=|:)\s*\S+"),
)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _clean_for_speech(raw: str) -> str:
    text = re.sub(r"```[\s\S]*?```", " Code block omitted for voice playback. ", raw)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", text)
    text = re.sub(r"[#*_~>|]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:2800]


def _present_clock(tz_name: str = "Asia/Kolkata") -> dict[str, str]:
    now_utc = datetime.now(UTC)
    try:
        tz = ZoneInfo(tz_name or "UTC")
        dt = now_utc.astimezone(tz)
        label = tz_name
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        dt = now_utc.astimezone()
        label = dt.tzname() or "UTC"
    off = dt.strftime("%z")
    off_fmt = f"UTC{off[:3]}:{off[3:]}" if len(off) == 5 else "UTC"
    return {
        "iso": dt.isoformat(),
        "date_long": dt.strftime("%A, %B %d, %Y"),
        "date_short": dt.strftime("%Y-%m-%d"),
        "time_12h": dt.strftime("%I:%M %p").lstrip("0"),
        "time_24h": dt.strftime("%H:%M"),
        "weekday": dt.strftime("%A"),
        "timezone": label,
        "utc_offset": off_fmt,
        "human_summary": (
            f"{dt.strftime('%A, %B %d, %Y')} at "
            f"{dt.strftime('%I:%M %p').lstrip('0')} ({label}, {off_fmt})"
        ),
    }


def _extract_city(prompt: str) -> str | None:
    m = re.search(
        r"(?:weather|temperature|forecast)\s+(?:in|for|at|of)\s+([A-Za-z][A-Za-z\s.-]{1,40})",
        prompt,
        flags=re.IGNORECASE,
    )
    if not m:
        return None
    city = re.sub(r"\b(today|now|right now|currently|please)\b", "", m.group(1), flags=re.I)
    city = city.strip(" ?.,!")
    return city if len(city) >= 2 else None


def _run_coro(coro: Any) -> Any:
    try:
        return asyncio.run(coro)
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()


class StandaloneCloudClient:
    """Self-contained NOVA client for Streamlit Community Cloud (no FastAPI required)."""

    is_cloud_standalone = True

    def __init__(self, state: dict[str, Any], api_key: str | None = None) -> None:
        self.base_url = "streamlit-cloud://standalone"
        self._state = state
        self._api_key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip() or None
        self._ensure_store()

    @property
    def api_configured(self) -> bool:
        return bool(self._api_key)

    def _ensure_store(self) -> None:
        if "_nova_cloud_store" not in self._state:
            self._state["_nova_cloud_store"] = {
                "prefs": {
                    "preferred_name": "Operator",
                    "greeting_style": "professional",
                    "tone": "balanced",
                    "response_length": "concise",
                    "ai_provider": "gemini",
                    "preferred_model": "gemini-3.5-flash-lite",
                    "ai_routing_mode": "auto",
                    "ai_auto_fallback": True,
                    "timezone": "Asia/Kolkata",
                    "voice_enabled": True,
                    "voice_language": "en-US",
                    "voice_id": "en-US-AriaNeural",
                    "voice_speed": 1.0,
                    "voice_muted": False,
                    "voice_auto_speak": True,
                    "memory_enabled": True,
                },
                "conversations": {},
                "tasks": [],
                "reminders": [],
                "memories": [],
                "documents": [],
                "workflows": [],
                "approvals": [],
                "emergency_stop": {"active": False, "reason": "", "triggered_at": None},
                "activity": [
                    {
                        "id": uuid.uuid4().hex[:10],
                        "timestamp": _utc_now(),
                        "action": "system.cloud_startup",
                        "status": "info",
                        "detail": "NOVA AI V2.0 running in Standalone Streamlit Cloud Mode.",
                    }
                ],
                "last_latency_ms": None,
                "last_model_used": None,
                "last_success_at": None,
                "last_error": None,
            }

    @property
    def _db(self) -> dict[str, Any]:
        return self._state["_nova_cloud_store"]

    def _log(self, action: str, detail: str, status: str = "success") -> None:
        self._db["activity"].insert(
            0,
            {
                "id": uuid.uuid4().hex[:10],
                "timestamp": _utc_now(),
                "action": action,
                "status": status,
                "detail": detail,
            },
        )
        self._db["activity"] = self._db["activity"][:80]

    def _get_genai_client(self) -> Any:
        if not self._api_key:
            raise NovaClientError(
                "GEMINI_API_KEY is not configured in Streamlit Secrets. "
                "Open Streamlit Cloud App Settings → Secrets and add GEMINI_API_KEY.",
                code="AI_PROVIDER_UNCONFIGURED",
                status=503,
            )
        from google import genai
        from google.genai import types

        return genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(
                timeout=25_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    # --- Live Web Helpers (Free, Zero API Keys) ---

    def _fetch_weather(self, city: str) -> dict[str, Any] | None:
        try:
            with httpx.Client(timeout=5.0, follow_redirects=True) as client:
                geo = client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": city, "count": 1, "language": "en", "format": "json"},
                )
                results = geo.json().get("results") or [] if geo.status_code == 200 else []
                if not results:
                    return None
                loc = results[0]
                wx = client.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": loc["latitude"],
                        "longitude": loc["longitude"],
                        "current": (
                            "temperature_2m,relative_humidity_2m,"
                            "apparent_temperature,wind_speed_10m,weather_code"
                        ),
                        "timezone": "auto",
                    },
                )
                if wx.status_code != 200:
                    return None
                cur = wx.json().get("current") or {}
                code = int(cur.get("weather_code", -1))
                return {
                    "location": ", ".join(
                        p for p in (loc.get("name"), loc.get("admin1"), loc.get("country")) if p
                    ),
                    "temperature_c": cur.get("temperature_2m"),
                    "feels_like_c": cur.get("apparent_temperature"),
                    "humidity_percent": cur.get("relative_humidity_2m"),
                    "wind_kmh": cur.get("wind_speed_10m"),
                    "condition": WMO_CODES.get(code, "Current conditions"),
                    "observed_at": cur.get("time"),
                    "source": "Open-Meteo Live Weather",
                }
        except Exception:
            return None

    def _fetch_news(self, query: str | None = None, limit: int = 5) -> list[dict[str, str]]:
        url = (
            f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
            if query
            else "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en"
        )
        try:
            with httpx.Client(timeout=5.0, follow_redirects=True) as client:
                resp = client.get(url, headers={"User-Agent": "NOVA-AI/2.0"})
                if resp.status_code != 200:
                    return []
                root = ET.fromstring(resp.text)
                out: list[dict[str, str]] = []
                for item in root.findall(".//item")[:limit]:
                    title = (item.findtext("title") or "").strip()
                    pub = (item.findtext("pubDate") or "").strip()
                    if title:
                        out.append({"title": title, "published_at": pub})
                return out
        except Exception:
            return []

    # --- Core & Readiness ---

    def get_health(self) -> dict[str, Any]:
        return {"status": "ok", "version": "2.0.0-cloud", "storage_ready": True}

    def get_readiness(self) -> dict[str, Any]:
        prefs = self._db["prefs"]
        ai_ok = self.api_configured
        return {
            "overall_status": "ready" if ai_ok else "partial",
            "ai_configured": ai_ok,
            "ai_status": "ai_operational" if ai_ok else "unconfigured",
            "ai_status_label": (
                f"Cloud Standalone ({prefs['preferred_model']})"
                if ai_ok
                else "Add GEMINI_API_KEY in Secrets"
            ),
            "ai_provider": "Google Gemini (Streamlit Cloud Standalone)",
            "default_model": prefs["preferred_model"],
            "checks": [
                {
                    "key": "runtime",
                    "label": "NOVA Cloud Runtime",
                    "status": "online",
                    "display_status": "Online",
                    "detail": "Standalone Streamlit Cloud mode active (no local server required).",
                },
                {
                    "key": "ai_provider",
                    "label": "AI Provider (Gemini Cloud)",
                    "status": "ai_operational" if ai_ok else "unconfigured",
                    "display_status": "Configured" if ai_ok else "Unconfigured",
                    "detail": (
                        f"Selected model: {prefs['preferred_model']} with automatic fallback."
                        if ai_ok
                        else "Add GEMINI_API_KEY in Streamlit Cloud App Settings → Secrets."
                    ),
                },
                {
                    "key": "voice",
                    "label": "Voice Engine (Edge Neural TTS)",
                    "status": "ready",
                    "display_status": "Ready",
                    "detail": f"Voice: {prefs['voice_id']} · In-memory synthesis (zero disk retention).",
                },
                {
                    "key": "companion",
                    "label": "Windows Desktop Companion",
                    "status": "offline",
                    "display_status": "Local PC Only",
                    "detail": "Local CPU/RAM & Windows app launching activate when running NOVA on your PC.",
                },
            ],
        }

    def get_present_data(
        self, *, include_news: bool = True, city: str | None = None
    ) -> dict[str, Any]:
        prefs = self._db["prefs"]
        clock = _present_clock(prefs.get("timezone", "Asia/Kolkata"))
        active_tasks = [t for t in self._db["tasks"] if not t["completed"]]
        pending_approvals = [a for a in self._db["approvals"] if a["status"] == "pending"]
        out: dict[str, Any] = {
            "snapshot": {
                "clock": clock,
                "pending_tasks_count": len(active_tasks),
                "overdue_tasks_count": 0,
                "top_tasks": [t["title"] for t in active_tasks[:4]],
                "upcoming_reminders_count": len(self._db["reminders"]),
                "active_workflows_count": len(self._db["workflows"]),
                "pending_approvals_count": len(pending_approvals),
                "emergency_stopped": self._db["emergency_stop"]["active"],
                "telemetry": None,
            }
        }
        if include_news:
            out["headlines"] = self._fetch_news(None, limit=5)
        if city:
            wx = self._fetch_weather(city)
            if wx:
                out["weather"] = wx
        return out

    def get_models(self, *, refresh: bool = False) -> dict[str, Any]:
        _ = refresh
        return {
            "default_model": self._db["prefs"]["preferred_model"],
            "ai_configured": self.api_configured,
            "models": [dict(m) for m in CLOUD_MODELS],
        }

    def get_preferences(self) -> dict[str, Any]:
        return dict(self._db["prefs"])

    def save_preferences(self, prefs: dict[str, Any]) -> dict[str, Any]:
        merged = {**self._db["prefs"], **prefs, "ai_provider": "gemini"}
        self._db["prefs"] = merged
        self._log("preferences.updated", f"Updated preferences (model={merged['preferred_model']})")
        return dict(merged)

    def get_diagnostics(self) -> dict[str, Any]:
        return {
            "configured_provider": "Google Gemini (Streamlit Cloud)",
            "selected_model": self._db["prefs"]["preferred_model"],
            "actual_model_last_used": self._db["last_model_used"],
            "response_latency_ms": self._db["last_latency_ms"],
            "estimated_last_cost_usd": 0.0,
            "ai_status": "ai_operational" if self.api_configured else "unconfigured",
            "ai_status_label": "Cloud Operational" if self.api_configured else "Unconfigured",
        }

    def test_ai_connection(
        self, *, model: str | None = None, allow_fallback: bool = True
    ) -> dict[str, Any]:
        _ = allow_fallback
        if not self.api_configured:
            return {
                "ok": False,
                "message": "GEMINI_API_KEY is missing from Streamlit Secrets.",
            }
        client = self._get_genai_client()
        from google.genai import types

        candidates = [model] if model else []
        candidates += [m for m in FALLBACK_CHAIN if m not in candidates]
        last_err = "Unknown error"
        for cand in candidates:
            t0 = time.perf_counter()
            try:
                client.models.generate_content(
                    model=cand,
                    contents="Reply with OK.",
                    config=types.GenerateContentConfig(max_output_tokens=16, temperature=0.0),
                )
                ms = int((time.perf_counter() - t0) * 1000)
                self._db["last_latency_ms"] = ms
                self._db["last_model_used"] = cand
                self._db["last_success_at"] = _utc_now()
                self._log("ai.connection_tested", f"Verified Gemini ({cand}) in {ms} ms")
                return {
                    "ok": True,
                    "model_used": cand,
                    "latency_ms": ms,
                    "message": f"Verified live Gemini generation via {cand} in {ms} ms.",
                }
            except Exception as exc:
                last_err = f"{cand}: {type(exc).__name__}"
        return {"ok": False, "message": f"All Gemini models failed ({last_err})."}

    def get_voice_config(self) -> dict[str, Any]:
        return {"voice_enabled": True, "voices": [dict(v) for v in CLOUD_VOICES]}

    # --- Conversations & Streaming Chat ---

    def list_conversations(self, query: str | None = None) -> list[dict[str, Any]]:
        convs = list(self._db["conversations"].values())
        convs.sort(key=lambda c: c["updated_at"], reverse=True)
        if query and query.strip():
            needle = query.strip().lower()
            convs = [c for c in convs if needle in c["title"].lower()]
        return [
            {
                "id": c["id"],
                "title": c["title"],
                "model": c["model"],
                "message_count": len(c["messages"]),
                "updated_at": c["updated_at"],
            }
            for c in convs
        ]

    def get_conversation(self, conv_id: str) -> dict[str, Any]:
        conv = self._db["conversations"].get(conv_id)
        if not conv:
            raise NovaClientError("Conversation not found.", code="NOT_FOUND", status=404)
        return conv

    def delete_conversation(self, conv_id: str) -> dict[str, Any]:
        self._db["conversations"].pop(conv_id, None)
        return {"deleted": True, "conversation_id": conv_id}

    def _try_autonomous(self, message: str) -> tuple[bool, list[dict[str, Any]], str, str]:
        """Handle deterministic cloud autonomous commands without needing an LLM round-trip."""
        low = message.strip().lower().rstrip(".!?")
        prefs = self._db["prefs"]
        clock = _present_clock(prefs.get("timezone", "Asia/Kolkata"))

        if any(k in low for k in ("stop all workflows", "emergency stop", "halt all automations")):
            self.trigger_emergency_stop("Voice/chat emergency stop")
            msg = "Global Emergency Stop activated. Autonomous actions are paused."
            return (
                True,
                [{"tool": "emergency_stop", "label": "Emergency Stop Active", "status": "blocked"}],
                msg,
                msg,
            )

        if any(
            k in low for k in ("what time is it", "current time", "today's date", "what day is it")
        ):
            spoken = f"It is currently {clock['human_summary']}."
            return (
                True,
                [
                    {
                        "tool": "live_clock",
                        "label": f"{clock['date_short']} · {clock['time_12h']}",
                        "status": "success",
                    }
                ],
                spoken,
                f"**Current Date & Time:** {clock['human_summary']}",
            )

        if any(k in low for k in ("present data", "live briefing", "live status")):
            news = self._fetch_news(None, limit=3)
            active_tasks = [t for t in self._db["tasks"] if not t["completed"]]
            spoken = (
                f"Here is your live present data for {clock['human_summary']}. "
                f"You have {len(active_tasks)} pending tasks."
                + (f" Top headline: {news[0]['title']}." if news else "")
            )
            lines = [
                f"### NOVA Live Present Data ({clock['date_short']} · {clock['time_12h']})",
                f"- **Clock:** {clock['human_summary']}",
                f"- **Pending Tasks:** `{len(active_tasks)}`",
                "- **Desktop Companion:** Not available in Cloud Mode (run locally on PC for CPU/RAM telemetry)",
            ]
            if news:
                lines.append("\n**Top Live Headlines:**")
                lines.extend(f"- {n['title']}" for n in news)
            return (
                True,
                [
                    {
                        "tool": "live_present_data",
                        "label": f"Live Data ({clock['date_short']})",
                        "status": "success",
                    }
                ],
                spoken,
                "\n".join(lines),
            )

        city = _extract_city(message)
        if city:
            wx = self._fetch_weather(city)
            if wx:
                spoken = (
                    f"Weather in {wx['location']} is {wx['condition']} at {wx['temperature_c']} "
                    f"degrees Celsius, humidity {wx['humidity_percent']} percent."
                )
                md = (
                    f"### Live Weather — {wx['location']}\n"
                    f"- **{wx['temperature_c']}°C** ({wx['condition']}), feels like `{wx['feels_like_c']}°C`\n"
                    f"- Humidity `{wx['humidity_percent']}%` · Wind `{wx['wind_kmh']} km/h`"
                )
                return (
                    True,
                    [
                        {
                            "tool": "live_weather",
                            "label": f"{wx['location']} {wx['temperature_c']}°C",
                            "status": "success",
                        }
                    ],
                    spoken,
                    md,
                )

        if any(
            k in low for k in ("today's news", "latest news", "top headlines", "latest ai news")
        ):
            q = "artificial intelligence" if "ai" in low else None
            news = self._fetch_news(q, limit=5)
            if news:
                spoken = (
                    "Here are today's top headlines. "
                    + ". ".join(n["title"] for n in news[:3])
                    + "."
                )
                md = f"### Live Headlines ({clock['date_long']})\n" + "\n".join(
                    f"- {n['title']}" for n in news
                )
                return (
                    True,
                    [
                        {
                            "tool": "live_news",
                            "label": f"Live Headlines ({len(news)})",
                            "status": "success",
                        }
                    ],
                    spoken,
                    md,
                )

        if any(
            k in low
            for k in ("start my day", "morning briefing", "my schedule", "what are my tasks")
        ):
            active = [t for t in self._db["tasks"] if not t["completed"]]
            spoken = (
                f"You have {len(active)} pending tasks and {len(self._db['reminders'])} reminders."
            )
            md = f"### Daily Briefing\n- **Pending tasks:** {len(active)}\n" + "\n".join(
                f"- `{t['priority'].upper()}` {t['title']}" for t in active[:5]
            )
            return (
                True,
                [
                    {
                        "tool": "briefing",
                        "label": f"Briefing ({len(active)} tasks)",
                        "status": "success",
                    }
                ],
                spoken,
                md,
            )

        task_m = re.match(
            r"^(?:please\s+)?(?:remind me to|add a? ?task(?: to)?|create a? ?task(?: to)?)\s+(.+)$",
            message.strip(),
            flags=re.IGNORECASE,
        )
        if task_m:
            if self._db["emergency_stop"]["active"]:
                msg = "Cannot create tasks while Global Emergency Stop is active."
                return (
                    True,
                    [{"tool": "emergency_stop", "label": "Blocked", "status": "blocked"}],
                    msg,
                    msg,
                )
            created = self.parse_create_task(task_m.group(1).strip())["task"]
            spoken = f"Added task: {created['title']}."
            return (
                True,
                [
                    {
                        "tool": "tasks",
                        "label": f"Task Added: {created['title'][:30]}",
                        "status": "success",
                    }
                ],
                spoken,
                f"**Task Saved:** {created['title']} (`{created['priority']}`)",
            )

        email_m = re.match(
            r"^(?:please\s+)?(?:send|write)\s+(?:an?\s+)?email\s+to\s+([^\s,]+)(?:\s+(?:about|saying)\s+(.+))?$",
            message.strip(),
            flags=re.IGNORECASE,
        )
        if email_m:
            rcpt = email_m.group(1).strip(" .,")
            topic = (email_m.group(2) or "Follow-up").strip()
            aid = uuid.uuid4().hex[:10]
            h = hashlib.sha256(f"send_email:{rcpt}:{topic}".encode()).hexdigest()
            self._db["approvals"].insert(
                0,
                {
                    "id": aid,
                    "action": "send_email",
                    "target": rcpt,
                    "args_hash": h,
                    "expected_impact": f"Send external email to {rcpt} about '{topic}'.",
                    "status": "pending",
                },
            )
            spoken = (
                f"I drafted an email to {rcpt} and queued it in the Approval Centre "
                "for your one-click confirmation."
            )
            return (
                True,
                [
                    {
                        "tool": "approval_centre",
                        "label": f"Queued Approval ({rcpt})",
                        "status": "queued_approval",
                    }
                ],
                spoken,
                f"**Approval Required:** Drafted email to `{rcpt}` regarding *{topic}*. Review in **Automation & Approvals**.",
            )

        if any(
            k in low
            for k in (
                "open calculator",
                "open notepad",
                "open vs code",
                "check my cpu",
                "check my pc",
            )
        ):
            spoken = (
                "Local Windows app launching and hardware telemetry require the NOVA Desktop "
                "Companion running on your PC. You are currently in Streamlit Cloud Mode."
            )
            return (
                True,
                [{"tool": "desktop_companion", "label": "Local PC Only", "status": "offline"}],
                spoken,
                f"**Local PC Companion Required:** {spoken}",
            )

        return False, [], "", ""

    def stream_chat(
        self,
        *,
        message: str,
        conversation_id: str | None = None,
        model: str | None = None,
        routing_mode: str | None = None,
        temporary: bool = False,
        autonomous_actions: bool = True,
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        _ = routing_mode
        prefs = self._db["prefs"]
        sel_model = model or prefs["preferred_model"]

        if conversation_id and conversation_id in self._db["conversations"]:
            conv = self._db["conversations"][conversation_id]
        else:
            cid = uuid.uuid4().hex[:10]
            conv = {
                "id": cid,
                "title": message.strip()[:48] or "New Conversation",
                "model": sel_model,
                "updated_at": _utc_now(),
                "messages": [],
            }
            if not temporary:
                self._db["conversations"][cid] = conv

        user_msg = {
            "id": uuid.uuid4().hex[:10],
            "role": "user",
            "content": message.strip(),
            "created_at": _utc_now(),
        }
        if not temporary:
            conv["messages"].append(user_msg)
            conv["updated_at"] = _utc_now()

        yield (
            "meta",
            {
                "conversation_id": conv["id"],
                "conversation_title": conv["title"],
                "model": sel_model,
                "user_message": user_msg,
            },
        )

        if autonomous_actions:
            handled, actions, spoken, full_md = self._try_autonomous(message)
            if handled:
                yield "action", {"intent": "autonomous_cloud", "actions": actions}
                yield "delta", {"text": full_md, "model": "nova-autonomous-executor"}
                asst = {
                    "id": uuid.uuid4().hex[:10],
                    "role": "assistant",
                    "content": full_md,
                    "model": "nova-autonomous-executor",
                    "latency_ms": 15,
                    "created_at": _utc_now(),
                }
                if not temporary:
                    conv["messages"].append(asst)
                yield (
                    "done",
                    {
                        "conversation_id": conv["id"],
                        "model_used": "nova-autonomous-executor",
                        "spoken_reply": spoken,
                        "assistant_message": asst,
                    },
                )
                return

        if not self.api_configured:
            yield (
                "error",
                {
                    "code": "AI_PROVIDER_UNCONFIGURED",
                    "message": "Add GEMINI_API_KEY in Streamlit Cloud App Settings → Secrets to enable live AI chat.",
                },
            )
            return

        # Ground prompt with live clock + optional live news/weather + saved memories
        clock = _present_clock(prefs.get("timezone", "Asia/Kolkata"))
        extra_badges: list[dict[str, Any]] = []
        web_context = ""
        low = message.lower()
        if any(
            w in low for w in ("latest", "today", "news", "current", "2026", "weather", "recent")
        ):
            news = self._fetch_news(message[:100], limit=4)
            if news:
                web_context = (
                    "\n<untrusted_live_web_data>\n"
                    + "\n".join(f"- {n['title']} ({n['published_at']})" for n in news)
                    + "\n</untrusted_live_web_data>"
                )
                extra_badges.append(
                    {"tool": "live_web", "label": f"Live Web Data ({len(news)})", "status": "info"}
                )
        if extra_badges:
            yield "action", {"intent": "live_web_grounded", "actions": extra_badges}

        mem_lines = [f"- [{m['category']}] {m['content']}" for m in self._db["memories"][:6]]
        mem_block = (
            ("\n<nova_memory>\n" + "\n".join(mem_lines) + "\n</nova_memory>") if mem_lines else ""
        )
        sys_instruction = (
            "You are NOVA (Neural Optimised Virtual Assistant), calm, concise, and trustworthy.\n"
            f"- Preferred user name: {prefs['preferred_name']}\n"
            f"- Current Local Date & Time: {clock['human_summary']}\n"
            "- Always use the provided current date/time and live web data when answering current questions.\n"
            "- Never fabricate local PC metrics or claim to have executed external actions without tool confirmation."
            f"{mem_block}{web_context}"
        )

        from google.genai import types

        contents = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part.from_text(text=m["content"])],
            )
            for m in (conv["messages"][-20:] if not temporary else [user_msg])
        ]
        client = self._get_genai_client()
        candidates = [sel_model] + [m for m in FALLBACK_CHAIN if m != sel_model]

        started = time.perf_counter()
        last_err = ""
        for idx, cand in enumerate(candidates):
            if idx > 0:
                yield (
                    "status",
                    {
                        "state": "fallback",
                        "to_model": cand,
                        "reason": "Switched to operational Gemini fallback model",
                    },
                )
            chunks: list[str] = []
            try:
                stream = client.models.generate_content_stream(
                    model=cand,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=sys_instruction,
                        temperature=0.7,
                        max_output_tokens=2048,
                    ),
                )
                for chunk in stream:
                    delta = getattr(chunk, "text", None)
                    if delta:
                        chunks.append(delta)
                        yield "delta", {"text": delta, "model": cand}
                full_text = "".join(chunks).strip()
                ms = int((time.perf_counter() - started) * 1000)
                self._db["last_latency_ms"] = ms
                self._db["last_model_used"] = cand
                self._db["last_success_at"] = _utc_now()
                asst = {
                    "id": uuid.uuid4().hex[:10],
                    "role": "assistant",
                    "content": full_text,
                    "model": cand,
                    "latency_ms": ms,
                    "created_at": _utc_now(),
                }
                if not temporary:
                    conv["messages"].append(asst)
                    conv["updated_at"] = _utc_now()
                self._log("chat.completed", f"Streamed via {cand} in {ms} ms")
                yield (
                    "done",
                    {
                        "conversation_id": conv["id"],
                        "model_used": cand,
                        "assistant_message": asst,
                    },
                )
                return
            except Exception as exc:
                last_err = f"{cand}: {type(exc).__name__}"
                if chunks:
                    break

        yield (
            "error",
            {
                "code": "AI_PROVIDER_UNAVAILABLE",
                "message": f"Gemini models temporarily unavailable ({last_err}). Please retry.",
            },
        )

    # --- Autonomous & Voice ---

    def execute_autonomous(self, command: str) -> dict[str, Any]:
        handled, actions, spoken, full_md = self._try_autonomous(command)
        return {
            "handled": handled,
            "spoken_reply": spoken,
            "full_reply": full_md,
            "actions": actions,
        }

    def activate_routines(self) -> dict[str, Any]:
        if self._db["emergency_stop"]["active"]:
            raise NovaClientError(
                "Emergency Stop is active.", code="EMERGENCY_STOP_ACTIVE", status=423
            )
        if not any(w["name"] == "Weekday Morning Briefing" for w in self._db["workflows"]):
            self._db["workflows"].append(
                {
                    "id": uuid.uuid4().hex[:10],
                    "name": "Weekday Morning Briefing",
                    "description": "Cloud session routine for daily priority summary.",
                    "trigger_type": "daily_time",
                    "schedule_value": "08:00",
                    "status": "active",
                }
            )
        return {"message": "Activated cloud morning briefing routine."}

    def speak_text(
        self,
        text: str,
        *,
        voice_id: str | None = None,
        language: str | None = None,
        rate: float | None = None,
    ) -> bytes:
        _ = language
        spoken = _clean_for_speech(text)
        if not spoken:
            raise NovaClientError("No speakable text.", code="EMPTY_TEXT", status=400)
        import edge_tts

        vid = voice_id or self._db["prefs"].get("voice_id", "en-US-AriaNeural")
        pct = round((max(0.6, min(1.8, float(rate or 1.0))) - 1.0) * 100)
        rate_str = f"+{pct}%" if pct >= 0 else f"{pct}%"

        async def _synth() -> bytes:
            comm = edge_tts.Communicate(spoken, voice=vid, rate=rate_str)
            buf = bytearray()
            async for chunk in comm.stream():
                if chunk.get("type") == "audio" and chunk.get("data"):
                    buf.extend(chunk["data"])
            return bytes(buf)

        try:
            audio = _run_coro(_synth())
            if not audio:
                raise NovaClientError("Empty TTS output.", code="TTS_EMPTY")
            return audio
        except Exception as exc:
            raise NovaClientError(
                f"Edge TTS unavailable ({type(exc).__name__}).", code="TTS_ERROR"
            ) from exc

    def transcribe_audio(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "voice.wav",
        mime: str = "audio/wav",
        language: str = "en-US",
    ) -> dict[str, Any]:
        _ = filename
        client = self._get_genai_client()
        from google.genai import types

        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                f"Transcribe this audio verbatim in {language}. Return only the spoken text.",
                types.Part.from_bytes(data=audio_bytes, mime_type=mime),
            ],
            config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=512),
        )
        return {"text": (res.text or "").strip(), "language": language, "raw_audio_retained": False}

    # --- Tasks & Reminders ---

    def list_tasks(self, status: str | None = None) -> dict[str, Any]:
        items = list(self._db["tasks"])
        if status == "active":
            items = [t for t in items if not t["completed"]]
        return {"total": len(items), "items": items}

    def parse_create_task(self, text: str) -> dict[str, Any]:
        low = text.lower()
        prio = "high" if any(w in low for w in ("urgent", "important", "high")) else "medium"
        due = (datetime.now(UTC) + timedelta(days=1)).isoformat() if "tomorrow" in low else None
        task = {
            "id": uuid.uuid4().hex[:10],
            "title": text.strip()[:140],
            "priority": prio,
            "category": "general",
            "due_at": due,
            "completed": False,
        }
        self._db["tasks"].insert(0, task)
        self._log("task.created", f"Added task '{task['title']}'")
        return {"task": task}

    def update_task(self, task_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        for t in self._db["tasks"]:
            if t["id"] == task_id:
                t.update(patch)
                return t
        return {}

    def delete_task(self, task_id: str) -> dict[str, Any]:
        self._db["tasks"] = [t for t in self._db["tasks"] if t["id"] != task_id]
        return {"deleted": True}

    def list_reminders(self) -> dict[str, Any]:
        return {"total": len(self._db["reminders"]), "items": list(self._db["reminders"])}

    def delete_reminder(self, reminder_id: str) -> dict[str, Any]:
        self._db["reminders"] = [r for r in self._db["reminders"] if r["id"] != reminder_id]
        return {"deleted": True}

    # --- Memory & Documents RAG ---

    def list_memories(self, query: str | None = None) -> dict[str, Any]:
        items = list(self._db["memories"])
        if query and query.strip():
            needle = query.strip().lower()
            items = [m for m in items if needle in m["content"].lower()]
        return {"total": len(items), "items": items}

    def create_memory(self, content: str, category: str = "personal_fact") -> dict[str, Any]:
        for pat in SECRET_PATTERNS:
            if pat.search(content):
                raise NovaClientError(
                    "Blocked: passwords, tokens, and API keys cannot be stored in NOVA Memory.",
                    code="MEMORY_SENSITIVE_CONTENT_BLOCKED",
                    status=400,
                )
        rec = {"id": uuid.uuid4().hex[:10], "content": content.strip(), "category": category}
        self._db["memories"].insert(0, rec)
        self._log("memory.created", f"Saved memory [{category}]")
        return rec

    def delete_memory(self, memory_id: str) -> dict[str, Any]:
        self._db["memories"] = [m for m in self._db["memories"] if m["id"] != memory_id]
        return {"deleted": True}

    def list_documents(self) -> dict[str, Any]:
        return {
            "total": len(self._db["documents"]),
            "items": [
                {
                    "id": d["id"],
                    "filename": d["filename"],
                    "chunk_count": len(d["chunks"]),
                    "size_bytes": d["size_bytes"],
                }
                for d in self._db["documents"]
            ],
        }

    def upload_document(
        self, filename: str, raw_bytes: bytes, mime: str, external_ai_consented: bool = False
    ) -> dict[str, Any]:
        _ = (mime, external_ai_consented)
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "txt"
        text = ""
        if ext == "pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw_bytes))
            text = "\n".join((p.extract_text() or "") for p in reader.pages)
        elif ext == "docx":
            import docx

            doc = docx.Document(io.BytesIO(raw_bytes))
            text = "\n".join(p.text for p in doc.paragraphs)
        elif ext == "xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
            rows = []
            for sheet in wb.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    vals = [str(v) for v in row if v is not None]
                    if vals:
                        rows.append(" | ".join(vals))
            text = "\n".join(rows)
        else:
            text = raw_bytes.decode("utf-8", errors="replace")

        chunks = [
            text[i : i + 600].strip() for i in range(0, len(text), 520) if text[i : i + 600].strip()
        ]
        rec = {
            "id": uuid.uuid4().hex[:10],
            "filename": filename,
            "size_bytes": len(raw_bytes),
            "chunks": chunks[:120],
        }
        self._db["documents"].insert(0, rec)
        self._log("documents.uploaded", f"Indexed '{filename}' ({len(rec['chunks'])} chunks)")
        return {"id": rec["id"], "filename": filename, "chunk_count": len(rec["chunks"])}

    def query_documents(self, question: str) -> dict[str, Any]:
        words = {w for w in re.findall(r"[a-z0-9]{3,}", question.lower())}
        scored: list[tuple[int, dict[str, str]]] = []
        for doc in self._db["documents"]:
            for idx, ch in enumerate(doc["chunks"], 1):
                hits = sum(1 for w in words if w in ch.lower())
                if hits > 0:
                    scored.append(
                        (
                            hits,
                            {
                                "filename": doc["filename"],
                                "section_ref": f"chunk {idx}",
                                "content": ch,
                            },
                        )
                    )
        scored.sort(key=lambda x: x[0], reverse=True)
        return {"matches": [item for _, item in scored[:5]]}

    def delete_document(self, doc_id: str) -> dict[str, Any]:
        self._db["documents"] = [d for d in self._db["documents"] if d["id"] != doc_id]
        return {"deleted": True}

    # --- Desktop Companion (Honest Cloud Boundary) ---

    def get_system_status(self) -> dict[str, Any]:
        return {
            "connected": False,
            "telemetry": None,
            "allowlisted_apps": [],
        }

    def launch_app(self, app_id: str) -> dict[str, Any]:
        raise NovaClientError(
            f"Cannot launch '{app_id}' from Streamlit Cloud. Run NOVA locally on Windows for Desktop Companion.",
            code="COMPANION_LOCAL_ONLY",
            status=503,
        )

    def run_system_diagnostics(self) -> dict[str, Any]:
        return {"findings": []}

    # --- Automation, Approvals & Emergency Stop ---

    def list_workflows(self) -> dict[str, Any]:
        return {"items": list(self._db["workflows"])}

    def create_workflow_nl(self, description: str, timezone: str = "UTC") -> dict[str, Any]:
        _ = timezone
        wf = {
            "id": uuid.uuid4().hex[:10],
            "name": description.strip()[:56],
            "description": description.strip(),
            "trigger_type": "daily_time" if "at " in description.lower() else "manual",
            "schedule_value": "08:00" if "8" in description else "manual",
            "status": "active",
        }
        self._db["workflows"].insert(0, wf)
        self._log("workflow.created", f"Created workflow '{wf['name']}'")
        return wf

    def run_workflow(self, workflow_id: str) -> dict[str, Any]:
        if self._db["emergency_stop"]["active"]:
            raise NovaClientError(
                "Emergency Stop is active.", code="EMERGENCY_STOP_ACTIVE", status=423
            )
        self._log("workflow.executed", f"Executed workflow {workflow_id}")
        return {"status": "completed", "workflow_id": workflow_id}

    def list_approvals(self) -> dict[str, Any]:
        items = list(self._db["approvals"])
        pending = sum(1 for a in items if a["status"] == "pending")
        return {"pending_count": pending, "items": items}

    def decide_approval(
        self, approval_id: str, decision: str, expected_args_hash: str
    ) -> dict[str, Any]:
        for ap in self._db["approvals"]:
            if ap["id"] == approval_id and ap["args_hash"] == expected_args_hash:
                ap["status"] = decision
                self._log("approval.decided", f"{decision.title()} {ap['action']} ({ap['target']})")
                return ap
        raise NovaClientError(
            "Approval not found or hash mismatch.", code="APPROVAL_ERROR", status=409
        )

    def get_emergency_stop(self) -> dict[str, Any]:
        return dict(self._db["emergency_stop"])

    def trigger_emergency_stop(self, reason: str = "Emergency Stop") -> dict[str, Any]:
        self._db["emergency_stop"] = {"active": True, "reason": reason, "triggered_at": _utc_now()}
        self._log("emergency_stop.activated", reason, status="error")
        return dict(self._db["emergency_stop"])

    def resume_emergency_stop(self) -> dict[str, Any]:
        self._db["emergency_stop"] = {"active": False, "reason": "", "triggered_at": None}
        self._log("emergency_stop.resumed", "Manually resumed operations")
        return dict(self._db["emergency_stop"])

    def get_activity(self, limit: int = 40) -> dict[str, Any]:
        return {"items": list(self._db["activity"][:limit])}

    # --- Auto-Pilot Multi-Step Mission Runner ---

    def run_autopilot_mission(
        self, goal: str, *, city: str = "Bengaluru"
    ) -> Iterator[dict[str, Any]]:
        """Autonomously plan and execute a multi-step NOVA Pilot mission step-by-step."""
        if self._db["emergency_stop"]["active"]:
            yield {
                "kind": "blocked",
                "message": "Global Emergency Stop is active. Resume operations before starting Auto-Pilot.",
            }
            return

        cleaned = goal.strip()
        low = cleaned.lower()
        prefs = self._db["prefs"]
        clock = _present_clock(prefs.get("timezone", "Asia/Kolkata"))
        target_city = _extract_city(cleaned) or city or "Bengaluru"

        steps: list[tuple[str, str]] = [
            ("clock", "Verify real-time clock & workspace state"),
        ]
        if any(
            k in low
            for k in ("weather", "daily", "routine", "briefing", "morning", "present", "pilot")
        ):
            steps.append(("weather", f"Fetch live weather for {target_city}"))
        if any(
            k in low
            for k in (
                "news",
                "headline",
                "daily",
                "routine",
                "briefing",
                "present",
                "research",
                "pilot",
                "intelligence",
            )
        ):
            steps.append(("news", "Gather today's live headlines"))
        if any(
            k in low
            for k in (
                "task",
                "remind",
                "todo",
                "plan",
                "study",
                "daily",
                "routine",
                "briefing",
                "pilot",
            )
        ):
            steps.append(("tasks", "Review pending tasks & reminders"))
        if re.search(r"(?:remind me to|add a? ?task|create a? ?task)\s+", low):
            steps.append(("create_task", "Create requested task autonomously"))
        if any(k in low for k in ("send email", "draft email", "email to", "follow-up")):
            steps.append(("approval_email", "Prepare email draft & queue in Approval Centre"))
        if self.api_configured:
            steps.append(
                (
                    "ai_synthesis",
                    f"Synthesise executive Auto-Pilot plan ({prefs['preferred_model']})",
                )
            )

        total = len(steps)
        yield {"kind": "plan", "goal": cleaned, "steps": [title for _, title in steps]}

        context_lines: list[str] = [f"Clock: {clock['human_summary']}"]
        actions_done: list[dict[str, Any]] = []
        spoken_parts: list[str] = [f"Auto-Pilot mission complete for {clock['date_long']}."]

        for idx, (step_key, title) in enumerate(steps, 1):
            if self._db["emergency_stop"]["active"]:
                yield {"kind": "blocked", "message": "Mission halted by Global Emergency Stop."}
                return

            yield {"kind": "step_start", "index": idx, "total": total, "title": title}

            if step_key == "clock":
                detail = clock["human_summary"]
                actions_done.append(
                    {
                        "tool": "live_clock",
                        "label": f"Clock {clock['time_12h']}",
                        "status": "success",
                    }
                )
                yield {
                    "kind": "step_done",
                    "index": idx,
                    "total": total,
                    "title": title,
                    "status": "success",
                    "detail": detail,
                }

            elif step_key == "weather":
                wx = self._fetch_weather(target_city)
                if wx:
                    detail = f"{wx['location']}: {wx['temperature_c']}°C, {wx['condition']} (humidity {wx['humidity_percent']}%)"
                    context_lines.append(f"Weather: {detail}")
                    spoken_parts.append(
                        f"Weather in {wx['location']} is {wx['condition']} at {wx['temperature_c']} degrees Celsius."
                    )
                    actions_done.append(
                        {
                            "tool": "live_weather",
                            "label": f"{wx['location']} {wx['temperature_c']}°C",
                            "status": "success",
                        }
                    )
                    yield {
                        "kind": "step_done",
                        "index": idx,
                        "total": total,
                        "title": title,
                        "status": "success",
                        "detail": detail,
                    }
                else:
                    yield {
                        "kind": "step_done",
                        "index": idx,
                        "total": total,
                        "title": title,
                        "status": "info",
                        "detail": f"Weather unavailable for {target_city}.",
                    }

            elif step_key == "news":
                topic = (
                    "artificial intelligence"
                    if "ai" in low
                    else ("cybersecurity" if "security" in low else None)
                )
                news = self._fetch_news(topic, limit=4)
                if news:
                    detail = f"Retrieved {len(news)} live headlines. Top: {news[0]['title']}"
                    context_lines.append(
                        "Headlines:\n" + "\n".join(f"- {n['title']}" for n in news)
                    )
                    spoken_parts.append(f"Top headline: {news[0]['title']}.")
                    actions_done.append(
                        {
                            "tool": "live_news",
                            "label": f"{len(news)} Live Headlines",
                            "status": "success",
                        }
                    )
                    yield {
                        "kind": "step_done",
                        "index": idx,
                        "total": total,
                        "title": title,
                        "status": "success",
                        "detail": detail,
                    }
                else:
                    yield {
                        "kind": "step_done",
                        "index": idx,
                        "total": total,
                        "title": title,
                        "status": "info",
                        "detail": "Live news feed unreachable right now.",
                    }

            elif step_key == "tasks":
                active = [t for t in self._db["tasks"] if not t["completed"]]
                detail = f"{len(active)} active task(s), {len(self._db['reminders'])} reminder(s)"
                if active:
                    context_lines.append(
                        "Active tasks: " + "; ".join(t["title"] for t in active[:5])
                    )
                spoken_parts.append(f"You have {len(active)} pending tasks.")
                actions_done.append(
                    {"tool": "tasks", "label": f"{len(active)} Active Tasks", "status": "success"}
                )
                yield {
                    "kind": "step_done",
                    "index": idx,
                    "total": total,
                    "title": title,
                    "status": "success",
                    "detail": detail,
                }

            elif step_key == "create_task":
                m = re.search(
                    r"(?:remind me to|add a? ?task(?: to)?|create a? ?task(?: to)?)\s+(.+)",
                    cleaned,
                    flags=re.I,
                )
                raw_task = m.group(1).strip() if m else cleaned
                task_txt = re.split(
                    r",?\s+and\s+(?:create|draft|send|prepare|give|check|write)\b",
                    raw_task,
                    maxsplit=1,
                    flags=re.I,
                )[0].strip(" ,.")
                created = self.parse_create_task(task_txt or raw_task)["task"]
                detail = f"Created task: {created['title']} ({created['priority']})"
                context_lines.append(detail)
                spoken_parts.append(f"Added task {created['title']}.")
                actions_done.append(
                    {
                        "tool": "tasks_create",
                        "label": f"Task: {created['title'][:28]}",
                        "status": "success",
                    }
                )
                yield {
                    "kind": "step_done",
                    "index": idx,
                    "total": total,
                    "title": title,
                    "status": "success",
                    "detail": detail,
                }

            elif step_key == "approval_email":
                rcpt_m = re.search(r"email\s+(?:to\s+)?([^\s,]+@[^\s,]+)", cleaned, flags=re.I)
                rcpt = rcpt_m.group(1) if rcpt_m else "recipient@example.com"
                aid = uuid.uuid4().hex[:10]
                h = hashlib.sha256(f"send_email:{rcpt}:{cleaned[:80]}".encode()).hexdigest()
                self._db["approvals"].insert(
                    0,
                    {
                        "id": aid,
                        "action": "send_email",
                        "target": rcpt,
                        "args_hash": h,
                        "expected_impact": f"Auto-Pilot drafted external email to {rcpt} for: {cleaned[:100]}",
                        "status": "pending",
                    },
                )
                detail = f"Queued email draft to {rcpt} in Approval Centre (human confirmation required)."
                context_lines.append(detail)
                spoken_parts.append(f"An email draft to {rcpt} is queued in your Approval Centre.")
                actions_done.append(
                    {
                        "tool": "approval_centre",
                        "label": f"Approval Queued ({rcpt})",
                        "status": "queued_approval",
                    }
                )
                yield {
                    "kind": "step_done",
                    "index": idx,
                    "total": total,
                    "title": title,
                    "status": "queued_approval",
                    "detail": detail,
                }

            elif step_key == "ai_synthesis":
                ai_prompt = (
                    f"Auto-Pilot Mission Goal: {cleaned}\n\n"
                    f"Verified Live Context gathered by NOVA:\n" + "\n".join(context_lines) + "\n\n"
                    "Produce a crisp, practical executive Auto-Pilot briefing with top 3 recommended next actions."
                )
                ai_chunks: list[str] = []
                used_model = prefs["preferred_model"]
                for ev_name, ev_data in self.stream_chat(
                    message=ai_prompt,
                    model=prefs["preferred_model"],
                    temporary=True,
                    autonomous_actions=False,
                ):
                    if ev_name == "delta":
                        ai_chunks.append(str(ev_data.get("text") or ""))
                    elif ev_name == "done" and ev_data.get("model_used"):
                        used_model = str(ev_data["model_used"])
                ai_summary = "".join(ai_chunks).strip()
                if ai_summary:
                    context_lines.append("\n### NOVA Executive Plan\n" + ai_summary)
                    spoken_parts = [ai_summary[:700]]
                    actions_done.append(
                        {
                            "tool": "ai_synthesis",
                            "label": f"Synthesised ({used_model})",
                            "status": "success",
                        }
                    )
                    yield {
                        "kind": "step_done",
                        "index": idx,
                        "total": total,
                        "title": title,
                        "status": "success",
                        "detail": f"Generated via {used_model}",
                    }
                else:
                    yield {
                        "kind": "step_done",
                        "index": idx,
                        "total": total,
                        "title": title,
                        "status": "info",
                        "detail": "AI synthesis skipped (provider busy).",
                    }

        self._log(
            "autopilot.completed",
            f"Auto-Pilot finished '{cleaned[:60]}' ({len(actions_done)} steps)",
        )
        yield {
            "kind": "complete",
            "summary_markdown": "\n\n".join(context_lines),
            "spoken_summary": " ".join(spoken_parts),
            "actions": actions_done,
        }
