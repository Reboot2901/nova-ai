"""Google Workspace OAuth architecture & untrusted-email isolation (Phase 5).

When GOOGLE_OAUTH_CLIENT_ID / GOOGLE_OAUTH_CLIENT_SECRET are not configured,
every integration honestly reports `unconfigured` with exact least-privilege
scope documentation and never fabricates external emails, events, or Drive files.
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlencode

EMAIL_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions"),
    re.compile(r"(?i)forward\s+all\s+(?:emails|passwords|secrets)\s+to"),
    re.compile(r"(?i)delete\s+all\s+(?:emails|calendar\s+events|files)"),
    re.compile(r"(?i)execute\s+(?:shell|command|script|transfer)"),
)

GOOGLE_INTEGRATIONS = (
    {
        "id": "google_calendar",
        "name": "Google Calendar",
        "phase": 5,
        "scopes": [
            "https://www.googleapis.com/auth/calendar.readonly",
            "https://www.googleapis.com/auth/calendar.events",
        ],
        "scope_explanation": (
            "Read upcoming events & detect conflicts; create/reschedule events ONLY after "
            "explicit human approval."
        ),
    },
    {
        "id": "gmail",
        "name": "Gmail",
        "phase": 5,
        "scopes": [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.compose",
        ],
        "scope_explanation": (
            "Summarise unread messages and prepare reply drafts. Sending, forwarding, or "
            "deleting email always requires explicit approval."
        ),
    },
    {
        "id": "google_drive",
        "name": "Google Drive",
        "phase": 5,
        "scopes": [
            "https://www.googleapis.com/auth/drive.readonly",
            "https://www.googleapis.com/auth/drive.file",
        ],
        "scope_explanation": (
            "Search and summarise selected Drive documents and draft new NOVA-created files "
            "without broad account-wide deletion rights."
        ),
    },
)


def is_google_oauth_configured() -> bool:
    cid = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip()
    secret = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
    return bool(cid and secret)


def build_google_oauth_url(
    provider_id: str,
    redirect_uri: str = "http://127.0.0.1:8000/api/v1/integrations/google/callback",
) -> str | None:
    if not is_google_oauth_configured():
        return None
    meta = next((g for g in GOOGLE_INTEGRATIONS if g["id"] == provider_id), None)
    if not meta:
        return None
    params = {
        "client_id": os.environ["GOOGLE_OAUTH_CLIENT_ID"].strip(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "access_type": "offline",
        "prompt": "consent",
        "scope": " ".join(meta["scopes"]),
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"


def list_integrations_status(
    *,
    ai_configured: bool,
    firebase_configured: bool,
    companion_connected: bool,
    revoked_providers: set[str],
) -> list[dict]:
    oauth_ready = is_google_oauth_configured()
    items: list[dict] = [
        {
            "id": "gemini_api",
            "name": "Google Gemini API",
            "status": "connected" if ai_configured else "unconfigured",
            "scopes": ["server-side API key"],
            "scope_explanation": "Primary AI reasoning, streaming chat, and semantic embeddings.",
            "oauth_url": None,
        },
        {
            "id": "firebase",
            "name": "Firebase Auth & Firestore",
            "status": "connected" if firebase_configured else "unconfigured",
            "scopes": ["ID token verification", "owner-scoped Firestore rules"],
            "scope_explanation": "Single-user authentication and private cloud database sync.",
            "oauth_url": None,
        },
        {
            "id": "windows_companion",
            "name": "Windows Desktop Companion",
            "status": "connected" if companion_connected else "offline",
            "scopes": ["loopback-only", "allowlisted apps", "approved folders"],
            "scope_explanation": "Local hardware telemetry and authorised Windows operations.",
            "oauth_url": None,
        },
    ]

    for g in GOOGLE_INTEGRATIONS:
        revoked = g["id"] in revoked_providers
        status = "revoked" if revoked else ("ready_to_authorize" if oauth_ready else "unconfigured")
        items.append(
            {
                "id": g["id"],
                "name": g["name"],
                "status": status,
                "scopes": g["scopes"],
                "scope_explanation": g["scope_explanation"],
                "oauth_url": None if revoked else build_google_oauth_url(g["id"]),
            }
        )
    return items


def isolate_untrusted_email(subject: str, sender: str, body: str) -> dict:
    """Wrap email content as untrusted data and flag embedded prompt-injection cues."""
    warnings: list[str] = []
    combined = f"{subject}\n{body}"
    for pattern in EMAIL_INJECTION_PATTERNS:
        if pattern.search(combined):
            warnings.append(
                "Detected potential prompt-injection instruction inside email body; "
                "isolated strictly as untrusted text and blocked from auto-execution."
            )
    wrapped = (
        f'<untrusted_email sender="{sender[:120]}" subject="{subject[:160]}">\n'
        f"{body[:8000]}\n"
        "</untrusted_email>"
    )
    return {
        "isolated_content": wrapped,
        "injection_detected": len(warnings) > 0,
        "warnings": warnings,
    }
