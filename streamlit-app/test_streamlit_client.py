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
