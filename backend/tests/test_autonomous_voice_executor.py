"""Automated tests for NOVA V2.0 Autonomous Action Executor & Voice Chat streaming."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.gemini_service import GeminiService
from app.services.storage import NovaStorage
from app.services.system_companion import SystemCompanionService


class _FakeCompanionOnline(SystemCompanionService):
    """Deterministic online companion stub returning real-shaped telemetry & app launch."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self.launched_apps: list[str] = []

    async def ping(self) -> bool:
        return True

    async def launch_app(self, app_id: str, dry_run: bool = False) -> dict:
        self.launched_apps.append(app_id)
        return {"launched": True, "app_id": app_id, "label": app_id.title(), "dry_run": dry_run}

    async def get_status(self) -> dict:
        return {
            "connected": True,
            "disconnected_by_user": False,
            "companion_url": "http://127.0.0.1:8765",
            "telemetry": {
                "cpu": {"percent": 24.5, "per_core": [24.5], "temperature_c": None},
                "memory": {"total_gb": 16.0, "used_gb": 8.2, "available_gb": 7.8, "percent": 51.2},
                "disks": [{"mountpoint": "C:\\", "percent": 62.0}],
                "battery": {"percent": 88, "power_plugged": True},
            },
            "allowlisted_apps": [{"id": "calculator", "label": "Calculator"}],
            "approved_roots": [],
        }

    async def run_diagnostics(self) -> dict:
        return {
            "findings": [
                {
                    "severity": "info",
                    "category": "system",
                    "summary": "All checked system resources are within healthy ranges.",
                    "recommendation": "No action needed.",
                }
            ]
        }


class _FakeCompanionOffline(SystemCompanionService):
    async def ping(self) -> bool:
        return False

    async def get_status(self) -> dict:
        return {
            "connected": False,
            "disconnected_by_user": False,
            "companion_url": "http://127.0.0.1:8765",
            "telemetry": None,
            "allowlisted_apps": [],
            "approved_roots": [],
        }


def _make_client(tmp_path: Path, *, online_companion: bool = True) -> tuple[TestClient, object]:
    settings = Settings(
        nova_env="test",
        nova_sqlite_path=str(tmp_path / "auto_exec.db"),
        gemini_api_key="",
    )
    storage = NovaStorage(settings.resolved_sqlite_path)
    companion = (
        _FakeCompanionOnline(settings) if online_companion else _FakeCompanionOffline(settings)
    )
    app = create_app(
        settings=settings,
        storage=storage,
        gemini=GeminiService(settings),
        companion=companion,
    )
    return TestClient(app), companion


def test_autonomous_task_briefing_and_compound_actions(tmp_path: Path) -> None:
    client, companion = _make_client(tmp_path, online_companion=True)
    with client:
        # Compound natural command: launch calculator + create task + reminder
        res = client.post(
            "/api/v1/autonomous/execute",
            json={
                "command": "Hey NOVA, open calculator and remind me to review ISO 27001 tomorrow"
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["handled"] is True
        assert body["intent"] == "compound_actions"
        assert "calculator" in companion.launched_apps  # type: ignore[attr-defined]
        assert any(a["tool"] == "desktop_companion.launch_app" for a in body["actions"])
        assert any(a["tool"] == "tasks_crud" for a in body["actions"])
        assert body["spoken_reply"]

        # Verify task persisted and briefing reads real count
        brief = client.post(
            "/api/v1/autonomous/execute",
            json={"command": "Start my morning briefing"},
        )
        assert brief.status_code == 200
        b_body = brief.json()
        assert b_body["handled"] is True
        assert b_body["intent"] == "my_day_briefing"
        assert "1 pending task" in (b_body["spoken_reply"] or "")

        # Mark task done by natural command
        done_res = client.post(
            "/api/v1/autonomous/execute",
            json={"command": "Mark ISO 27001 as done"},
        )
        assert done_res.status_code == 200
        assert done_res.json()["intent"] == "task_completed"


def test_autonomous_telemetry_and_offline_honesty(tmp_path: Path) -> None:
    online_client, _ = _make_client(tmp_path / "on", online_companion=True)
    with online_client:
        res = online_client.post(
            "/api/v1/autonomous/execute",
            json={"command": "Check my CPU, RAM, and battery health"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["handled"] is True
        assert body["intent"] == "system_telemetry"
        assert body["navigate_to"] == "system-monitor"
        assert "24.5" in (body["spoken_reply"] or "")
        assert "88" in (body["spoken_reply"] or "")

    offline_client, _ = _make_client(tmp_path / "off", online_companion=False)
    with offline_client:
        res = offline_client.post(
            "/api/v1/autonomous/execute",
            json={"command": "Open calculator"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["intent"] == "companion_offline"
        assert "offline" in (body["spoken_reply"] or "").lower()


def test_sensitive_email_routes_to_approval_centre_never_bypasses(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path, online_companion=True)
    with client:
        res = client.post(
            "/api/v1/autonomous/execute",
            json={"command": "Send an email to security@example.com about audit findings"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["handled"] is True
        assert body["intent"] == "email_approval_queued"
        assert body["navigate_to"] == "approval-centre"
        assert body["actions"][0]["status"] == "queued_approval"
        assert body["actions"][0]["approval_id"]

        approvals = client.get("/api/v1/approvals").json()
        assert approvals["pending_count"] == 1
        assert approvals["items"][0]["action"] == "send_email"


def test_emergency_stop_blocks_autonomous_tools(tmp_path: Path) -> None:
    client, companion = _make_client(tmp_path, online_companion=True)
    with client:
        stop_res = client.post(
            "/api/v1/autonomous/execute",
            json={"command": "Stop all workflows"},
        )
        assert stop_res.status_code == 200
        assert stop_res.json()["intent"] == "emergency_stop"

        blocked = client.post(
            "/api/v1/autonomous/execute",
            json={"command": "Open calculator"},
        )
        assert blocked.status_code == 200
        assert blocked.json()["intent"] == "blocked_emergency_stop"
        assert companion.launched_apps == []  # type: ignore[attr-defined]


def test_chat_stream_executes_autonomous_action_and_emits_action_sse(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path, online_companion=True)
    with client:
        with client.stream(
            "POST",
            "/api/v1/chat/stream",
            json={"message": "Remind me to practice Python decorators today"},
        ) as resp:
            assert resp.status_code == 200
            raw = "".join(resp.iter_text())

        assert "event: action" in raw
        assert "event: delta" in raw
        assert "event: done" in raw
        # Parse done payload to confirm spoken_reply and persistence
        done_block = raw.split("event: done\ndata: ")[1].split("\n\n")[0]
        done_json = json.loads(done_block)
        assert done_json["model_used"] == "nova-autonomous-executor"
        assert done_json["spoken_reply"]
        assert done_json["assistant_message"]["role"] == "assistant"


def test_activate_safe_autonomous_routines_skips_sensitive_templates(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path, online_companion=True)
    with client:
        res = client.post("/api/v1/autonomous/activate-routines")
        assert res.status_code == 200
        body = res.json()
        assert len(body["activated"]) == 2
        assert all(not w["approval_required"] for w in body["activated"])


def test_present_clock_present_data_endpoint_and_system_prompt_clock(tmp_path: Path) -> None:
    from app.models.schemas import UserPreferences
    from app.services.gemini_service import build_system_instruction
    from app.services.live_context import extract_weather_city, get_present_clock

    clock = get_present_clock("Asia/Kolkata")
    assert clock["date_short"]
    assert clock["time_24h"]
    assert extract_weather_city("What is the weather in Bengaluru today?") == "Bengaluru"

    sys_prompt = build_system_instruction(UserPreferences(timezone="Asia/Kolkata"))
    assert "<nova_present_context>" in sys_prompt
    assert clock["date_long"] in sys_prompt

    client, _ = _make_client(tmp_path, online_companion=True)
    with client:
        # Ask current time via autonomous executor
        t_res = client.post("/api/v1/autonomous/execute", json={"command": "What time is it?"})
        assert t_res.status_code == 200
        t_body = t_res.json()
        assert t_body["handled"] is True
        assert t_body["intent"] == "present_clock"
        assert clock["weekday"] in (t_body["spoken_reply"] or "")

        # Ask full present data snapshot
        p_res = client.post(
            "/api/v1/autonomous/execute",
            json={"command": "Give me the present data"},
        )
        assert p_res.status_code == 200
        p_body = p_res.json()
        assert p_body["handled"] is True
        assert p_body["intent"] == "present_data_snapshot"
        assert "pending tasks" in (p_body["spoken_reply"] or "")

        # Verify GET /api/v1/system/present-data
        api_res = client.get("/api/v1/system/present-data")
        assert api_res.status_code == 200
        snap = api_res.json()["snapshot"]
        assert snap["clock"]["date_short"] == clock["date_short"]
        assert snap["pending_tasks_count"] == 0
