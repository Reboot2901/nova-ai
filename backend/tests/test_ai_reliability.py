"""Automated reliability tests for NOVA AI model discovery, routing, retry, fallback & status.

All failure paths use controlled mock Gemini clients (never fabricating live network state).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient
from google.genai import errors as genai_errors

from app.core.config import Settings
from app.main import create_app
from app.models.schemas import MessageRecord, UserPreferences
from app.services.gemini_service import GeminiService, NovaAIError
from app.services.storage import NovaStorage, utc_now_iso


def _api_error(code: int, message: str, status: str = "ERROR") -> genai_errors.APIError:
    return genai_errors.APIError(
        code,
        {"error": {"code": code, "message": message, "status": status}},
        None,
    )


def _fake_response(text: str, total_tokens: int = 24) -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        usage_metadata=SimpleNamespace(
            prompt_token_count=12,
            candidates_token_count=total_tokens - 12,
            total_token_count=total_tokens,
        ),
    )


def _make_reliability_client(
    tmp_path: Path,
    *,
    fake_sdk_client: Any,
    api_key: str = "AIzaSyTestSecretShouldNeverLeak1234567890",
) -> TestClient:
    settings = Settings(
        _env_file=None,
        NOVA_ENV="test",
        NOVA_SQLITE_PATH=str(tmp_path / "reliability.db"),
        GEMINI_API_KEY=api_key,
        NOVA_DEFAULT_MODEL="gemini-3.8-flash",
    )
    storage = NovaStorage(tmp_path / "reliability.db")
    gemini = GeminiService(
        settings,
        max_retries_per_model=2,
        max_total_seconds=10.0,
        base_backoff_seconds=0.01,
    )
    gemini._client = fake_sdk_client  # noqa: SLF001
    gemini._client_key = api_key  # noqa: SLF001
    app = create_app(settings=settings, storage=storage, gemini=gemini)
    return TestClient(app)


def test_dynamic_model_discovery_filters_non_chat_and_tracks_diagnostics(tmp_path: Path) -> None:
    raw_models = [
        SimpleNamespace(
            name="models/gemini-3.8-flash",
            display_name="Gemini 3.8 Flash",
            supported_actions=["generateContent"],
            input_token_limit=1048576,
            output_token_limit=65536,
        ),
        SimpleNamespace(
            name="models/gemini-3.5-flash-lite",
            display_name="Gemini 3.5 Flash Lite",
            supported_actions=["generateContent"],
            input_token_limit=1048576,
            output_token_limit=65536,
        ),
        SimpleNamespace(
            name="models/gemini-2.5-flash-preview-tts",
            display_name="TTS Only",
            supported_actions=["generateContent"],
        ),
        SimpleNamespace(
            name="models/gemini-3-pro-image",
            display_name="Image Only",
            supported_actions=["generateContent"],
        ),
        SimpleNamespace(
            name="models/gemini-embedding-001",
            display_name="Embeddings",
            supported_actions=["embedContent"],
        ),
    ]
    fake_sdk = SimpleNamespace(
        models=SimpleNamespace(
            list=lambda: raw_models,
            generate_content=lambda **_kw: _fake_response("OK"),
        )
    )
    secret = "AIzaSySuperSecretReliabilityKey99999"
    with _make_reliability_client(tmp_path, fake_sdk_client=fake_sdk, api_key=secret) as client:
        # Before generation, readiness must show AI Configured (not AI Operational / AI Connected)
        before = client.get("/api/v1/system/readiness").json()
        assert before["ai_status"] == "ai_configured"
        assert before["ai_status_label"] == "AI Configured"

        # Refresh dynamic model discovery
        models_res = client.get("/api/v1/models?refresh=true").json()
        ids = [m["id"] for m in models_res["models"]]
        assert "gemini-3.8-flash" in ids
        assert "gemini-3.5-flash-lite" in ids
        assert "gemini-2.5-flash-preview-tts" not in ids
        assert "gemini-3-pro-image" not in ids
        assert "gemini-embedding-001" not in ids
        assert models_res["discovery_source"] == "live_api"

        # Explicit Test AI Connection runs small real generation -> AI Operational
        probe = client.post(
            "/api/v1/ai/test-connection", json={"model": "gemini-3.8-flash"}
        ).json()
        assert probe["ok"] is True
        assert probe["ai_status"] == "ai_operational"
        assert probe["model_used"] == "gemini-3.8-flash"

        diag = client.get("/api/v1/ai/diagnostics").json()
        assert diag["ai_status"] == "ai_operational"
        assert diag["actual_model_last_used"] == "gemini-3.8-flash"
        assert diag["last_successful_request"] is not None
        assert secret not in json.dumps(diag)
        assert secret not in json.dumps(probe)


def test_503_retry_success_and_automatic_fallback_routing(tmp_path: Path) -> None:
    calls: list[str] = []

    def generate_content(*, model: str, **_kw: Any) -> SimpleNamespace:
        calls.append(model)
        # Scenario A: first call on gemini-3.8-flash returns 503, second attempt succeeds
        if len(calls) == 1 and model == "gemini-3.8-flash":
            raise _api_error(503, "High demand temporary spike", "UNAVAILABLE")
        return _fake_response(f"Recovered via {model}")

    fake_sdk = SimpleNamespace(
        models=SimpleNamespace(list=lambda: [], generate_content=generate_content)
    )
    with _make_reliability_client(tmp_path / "retry_ok", fake_sdk_client=fake_sdk) as client:
        res = client.post(
            "/api/v1/chat",
            json={"message": "Hello NOVA", "model": "gemini-3.8-flash"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["model_used"] == "gemini-3.8-flash"
        assert body["retry_count"] == 1
        assert body["fallback_used"] is False
        assert calls == ["gemini-3.8-flash", "gemini-3.8-flash"]

    # Scenario B: primary always 503 -> retries boundedly then seamlessly falls back
    fb_calls: list[str] = []

    def fallback_generate(*, model: str, **_kw: Any) -> SimpleNamespace:
        fb_calls.append(model)
        if model in ("gemini-3.8-flash", "gemini-3.6-flash"):
            raise _api_error(503, "Model experiencing high demand", "UNAVAILABLE")
        return _fake_response(f"Fallback reply from {model}")

    fake_fb = SimpleNamespace(
        models=SimpleNamespace(list=lambda: [], generate_content=fallback_generate)
    )
    with _make_reliability_client(tmp_path / "fallback_ok", fake_sdk_client=fake_fb) as client:
        res = client.post(
            "/api/v1/chat",
            json={"message": "Help me debug", "model": "gemini-3.8-flash"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["fallback_used"] is True
        assert body["requested_model"] == "gemini-3.8-flash"
        assert body["model_used"] in ("gemini-3.5-flash-lite", "gemini-2.5-flash")
        assert body["assistant_message"]["model"] == body["model_used"]

        diag = client.get("/api/v1/ai/diagnostics").json()
        assert diag["ai_status"] == "fallback_active"
        assert diag["fallback_count"] >= 1
        assert diag["retry_count"] >= 2


def test_error_classification_all_unavailable_auth_quota_unsupported_and_no_duplicates(
    tmp_path: Path,
) -> None:
    # 1. All models unavailable -> 503 + preserves single user message on retry
    always_503 = SimpleNamespace(
        models=SimpleNamespace(
            list=lambda: [],
            generate_content=lambda **_kw: (_ for _ in ()).throw(
                _api_error(503, "Upstream overloaded", "UNAVAILABLE")
            ),
        )
    )
    with _make_reliability_client(tmp_path / "all_down", fake_sdk_client=always_503) as client:
        fail1 = client.post(
            "/api/v1/chat",
            json={"message": "Persist without duplicating", "model": "gemini-3.8-flash"},
        )
        assert fail1.status_code == 503
        err_body = fail1.json()["error"]
        conv_id = err_body["conversation_id"]
        assert len(err_body["attempted_models"]) >= 2

        # Retry with reuse_last_user_message=True must NOT duplicate the user message
        client.app.state.gemini._client = SimpleNamespace(  # noqa: SLF001
            models=SimpleNamespace(
                list=lambda: [],
                generate_content=lambda **_kw: _fake_response("Recovered cleanly"),
            )
        )
        retry_ok = client.post(
            "/api/v1/chat",
            json={
                "conversation_id": conv_id,
                "message": "Persist without duplicating",
                "model": "gemini-3.5-flash-lite",
                "reuse_last_user_message": True,
            },
        )
        assert retry_ok.status_code == 200
        conv = client.get(f"/api/v1/conversations/{conv_id}").json()
        user_msgs = [m for m in conv["messages"] if m["role"] == "user"]
        assert len(user_msgs) == 1

    # 2. Invalid API Key (401) -> fails immediately without fallback loops
    auth_calls = 0

    def bad_auth(**_kw: Any) -> Any:
        nonlocal auth_calls
        auth_calls += 1
        raise _api_error(401, "API_KEY_INVALID", "UNAUTHENTICATED")

    with _make_reliability_client(
        tmp_path / "bad_auth",
        fake_sdk_client=SimpleNamespace(
            models=SimpleNamespace(list=lambda: [], generate_content=bad_auth)
        ),
    ) as client:
        r = client.post("/api/v1/chat", json={"message": "Auth test"})
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "AI_PROVIDER_AUTH_ERROR"
        assert auth_calls == 1
        diag = client.get("/api/v1/ai/diagnostics").json()
        assert diag["ai_status"] == "authentication_failed"

    # 3. Quota exceeded (429) with auto-fallback disabled -> Rate Limited
    quota_sdk = SimpleNamespace(
        models=SimpleNamespace(
            list=lambda: [],
            generate_content=lambda **_kw: (_ for _ in ()).throw(
                _api_error(429, "Quota exceeded for quota metric", "RESOURCE_EXHAUSTED")
            ),
        )
    )
    with _make_reliability_client(tmp_path / "quota", fake_sdk_client=quota_sdk) as client:
        prefs = client.get("/api/v1/preferences").json()
        prefs["ai_auto_fallback"] = False
        prefs["ai_routing_mode"] = "manual"
        client.put("/api/v1/preferences", json=prefs)

        r = client.post("/api/v1/chat", json={"message": "Quota check", "model": "gemini-4-neon"})
        assert r.status_code == 429
        assert r.json()["error"]["code"] == "AI_PROVIDER_RATE_LIMITED"
        assert client.get("/api/v1/ai/diagnostics").json()["ai_status"] == "rate_limited"

    # 4. Unsupported model (404) marks model unavailable
    not_found_sdk = SimpleNamespace(
        models=SimpleNamespace(
            list=lambda: [],
            generate_content=lambda **_kw: (_ for _ in ()).throw(
                _api_error(404, "Model no longer available", "NOT_FOUND")
            ),
        )
    )
    with _make_reliability_client(
        tmp_path / "unsupported", fake_sdk_client=not_found_sdk
    ) as client:
        prefs = client.get("/api/v1/preferences").json()
        prefs["ai_auto_fallback"] = False
        prefs["ai_routing_mode"] = "manual"
        client.put("/api/v1/preferences", json=prefs)

        r = client.post("/api/v1/chat", json={"message": "Old model", "model": "gemini-3.6-flash"})
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "AI_MODEL_UNAVAILABLE"
        models = client.get("/api/v1/models").json()["models"]
        flagged = next(m for m in models if m["id"] == "gemini-3.6-flash")
        assert flagged["availability_status"] == "unavailable"


def test_streaming_interruption_no_silent_restart_and_cancellation(tmp_path: Path) -> None:
    stream_calls = 0

    def partial_crash_stream(**_kw: Any):
        nonlocal stream_calls
        stream_calls += 1
        yield _fake_response("First partial chunk ")
        raise _api_error(503, "Mid-stream disconnect", "UNAVAILABLE")

    fake_sdk = SimpleNamespace(
        models=SimpleNamespace(list=lambda: [], generate_content_stream=partial_crash_stream)
    )
    with _make_reliability_client(tmp_path / "stream_break", fake_sdk_client=fake_sdk) as client:
        res = client.post(
            "/api/v1/chat/stream",
            json={"message": "Stream carefully", "model": "gemini-3.8-flash"},
        )
        assert res.status_code == 200
        body = res.text
        assert "First partial chunk" in body
        assert "AI_STREAM_INTERRUPTED" in body
        assert '"partial_content_received": true' in body
        # Critically: MUST NOT have retried or switched models after partial chunk was emitted!
        assert stream_calls == 1

    # User cancellation via cancel_event stops immediately without retrying
    async def _run_cancel() -> None:
        settings = Settings(
            _env_file=None,
            NOVA_ENV="test",
            NOVA_SQLITE_PATH=str(tmp_path / "cancel.db"),
            GEMINI_API_KEY="AIzaSyCancelTest12345",
        )
        svc = GeminiService(settings, base_backoff_seconds=0.01)
        svc._client = fake_sdk  # noqa: SLF001
        svc._client_key = "AIzaSyCancelTest12345"  # noqa: SLF001
        ev = asyncio.Event()
        ev.set()
        msg = MessageRecord(
            id="m1",
            conversation_id="c1",
            role="user",
            content="Hello",
            created_at=utc_now_iso(),
        )
        try:
            async for _ in svc.stream_chat_events(
                history=[msg], prefs=UserPreferences(), cancel_event=ev
            ):
                pass
            raise AssertionError("Expected AI_REQUEST_CANCELLED")
        except NovaAIError as err:
            assert err.code == "AI_REQUEST_CANCELLED"

    asyncio.run(_run_cancel())
