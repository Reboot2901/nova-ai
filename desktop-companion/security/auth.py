"""Loopback & shared-token security for NOVA Desktop Companion."""

from __future__ import annotations

import hmac
import os

from fastapi import HTTPException, Request

DEFAULT_LOCAL_TOKEN = "nova-local-companion-dev-token"


def get_companion_token() -> str:
    raw = os.environ.get("NOVA_COMPANION_TOKEN", DEFAULT_LOCAL_TOKEN).strip()
    return raw or DEFAULT_LOCAL_TOKEN


def verify_companion_request(request: Request) -> None:
    """Reject non-loopback or unauthenticated companion requests."""
    client_host = request.client.host if request.client else ""
    if client_host not in ("127.0.0.1", "::1", "testclient", "localhost"):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "LOOPBACK_ONLY",
                "message": "NOVA Desktop Companion accepts loopback connections only.",
            },
        )

    expected = get_companion_token()
    provided = request.headers.get("x-nova-companion-token", "").strip()
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail={
                "code": "COMPANION_UNAUTHORIZED",
                "message": "Missing or invalid X-Nova-Companion-Token header.",
            },
        )
