"""Automated tests for NOVA Streamlit app client & SSE parser."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402
from nova_client import NovaClientError, NovaStreamlitClient  # noqa: E402


def test_streamlit_client_handles_offline_backend() -> None:
    client = NovaStreamlitClient("http://127.0.0.1:19999")
    try:
        client.get_health()
        raise AssertionError("Expected NovaClientError for unreachable port")
    except NovaClientError as err:
        assert err.code == "BACKEND_OFFLINE"


def test_streamlit_client_parses_readiness_and_sse(monkeypatch) -> None:
    sample_sse = (
        'event: action\ndata: {"intent": "present_clock", '
        '"actions": [{"tool": "live_clock", "label": "Clock", "status": "success"}]}\n\n'
        'event: delta\ndata: {"text": "It is Monday.", "model": "gemma3:4b"}\n\n'
        'event: done\ndata: {"model_used": "gemma3:4b", '
        '"assistant_message": {"role": "assistant", "content": "It is Monday."}}\n\n'
    )

    class _FakeStreamResp:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_lines(self):
            yield from sample_sse.splitlines()

    class _FakeHttpClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def stream(self, *args, **kwargs):
            return _FakeStreamResp()

    monkeypatch.setattr(httpx, "Client", _FakeHttpClient)
    client = NovaStreamlitClient("http://127.0.0.1:8000")
    events = list(client.stream_chat(message="What day is it?"))
    assert [name for name, _ in events] == ["action", "delta", "done"]
    assert events[0][1]["intent"] == "present_clock"
    assert events[1][1]["text"] == "It is Monday."
    assert events[2][1]["model_used"] == "gemma3:4b"


def test_standalone_cloud_mode_autonomous_tasks_approvals_and_secret_guards() -> None:
    from standalone_engine import StandaloneCloudClient

    state: dict = {}
    cloud = StandaloneCloudClient(state, api_key="")

    # Readiness reports unconfigured honestly without crashing
    ready = cloud.get_readiness()
    assert ready["ai_configured"] is False
    assert "Cloud" in ready["ai_provider"]

    # Autonomous clock, task creation, and approval-gated email work standalone
    clock_ev = list(cloud.stream_chat(message="What time is it?"))
    assert any(e == "action" for e, _ in clock_ev)
    assert any(e == "done" for e, _ in clock_ev)

    task_ev = list(cloud.stream_chat(message="Remind me to test Streamlit Cloud tomorrow"))
    assert any(e == "done" for e, _ in task_ev)
    assert cloud.list_tasks()["total"] == 1

    email_ev = list(cloud.stream_chat(message="Send email to team@example.com about deploy"))
    assert any(e == "done" for e, _ in email_ev)
    approvals = cloud.list_approvals()
    assert approvals["pending_count"] == 1

    # Desktop-only actions report honest local-only boundary
    pc_ev = list(cloud.stream_chat(message="Open calculator"))
    done_payload = dict(pc_ev)["done"]
    assert "Desktop" in done_payload["spoken_reply"]

    # Memory blocks secrets
    try:
        cloud.create_memory("My password is SuperSecretPassword123!")
        raise AssertionError("Expected secret memory block")
    except NovaClientError as err:
        assert err.code == "MEMORY_SENSITIVE_CONTENT_BLOCKED"

    # RAG document upload & query works standalone
    up = cloud.upload_document(
        "policy.txt", b"ISO 27001 requires access control reviews.", "text/plain"
    )
    assert up["chunk_count"] >= 1
    q = cloud.query_documents("ISO 27001 access control")
    assert len(q["matches"]) >= 1
