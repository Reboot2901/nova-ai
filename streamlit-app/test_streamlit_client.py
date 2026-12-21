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


def test_autopilot_mission_plans_executes_queues_approval_and_respects_emergency_stop(
    monkeypatch,
) -> None:
    from standalone_engine import StandaloneCloudClient

    state: dict = {}
    cloud = StandaloneCloudClient(state, api_key="")

    # Stub external HTTP weather/news fetches so unit test is deterministic & fast
    monkeypatch.setattr(
        cloud,
        "_fetch_weather",
        lambda city: {
            "location": city,
            "temperature_c": 26.5,
            "feels_like_c": 27.0,
            "humidity_percent": 60,
            "wind_kmh": 11.2,
            "condition": "Partly Cloudy",
        },
    )
    monkeypatch.setattr(
        cloud,
        "_fetch_news",
        lambda query=None, limit=4: [
            {"title": "AI Safety Benchmark Released", "published_at": "Today", "link": ""}
        ],
    )

    mission = (
        "Run my daily briefing, remind me to review ISO 27001 controls tomorrow, "
        "and draft an email to team@example.com with today's status"
    )
    events = list(cloud.run_autopilot_mission(mission, city="Bengaluru"))
    kinds = [ev["kind"] for ev in events]

    assert kinds[0] == "plan"
    assert "step_start" in kinds
    assert "step_done" in kinds
    assert kinds[-1] == "complete"

    complete = events[-1]
    assert complete["spoken_summary"].strip()
    assert "Bengaluru" in complete["summary_markdown"]
    assert "AI Safety Benchmark Released" in complete["summary_markdown"]

    # Task was created autonomously and cleaned of trailing email clause
    tasks = cloud.list_tasks()["items"]
    assert len(tasks) == 1
    assert "ISO 27001" in tasks[0]["title"]
    assert "draft an email" not in tasks[0]["title"].lower()

    # Sensitive email was queued in Approval Centre (never silently sent)
    approvals = cloud.list_approvals()
    assert approvals["pending_count"] == 1
    assert approvals["items"][0]["action"] == "send_email"
    assert approvals["items"][0]["target"] == "team@example.com"

    # Global Emergency Stop immediately blocks Auto-Pilot missions
    cloud.trigger_emergency_stop("Unit test halt")
    blocked_events = list(cloud.run_autopilot_mission("Run my daily briefing"))
    assert len(blocked_events) == 1
    assert blocked_events[0]["kind"] == "blocked"
    assert "Emergency Stop" in blocked_events[0]["message"]
