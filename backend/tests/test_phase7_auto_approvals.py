"""Automated Phase 7 tests: NOVA Auto scheduler, Approval Centre, and Global Emergency Stop."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.services.auto_engine import AutoApprovalEngine, is_in_quiet_hours
from app.services.storage import DEFAULT_OWNER_ID
from tests.test_phase3_memory_auth import make_phase3_client


def test_quiet_hours_and_persistent_workflow_execution(tmp_path: Path) -> None:
    # Overnight quiet window 22:00 - 07:00 UTC
    late_night = datetime(2026, 12, 7, 23, 30, tzinfo=UTC)
    midday = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    assert is_in_quiet_hours("22:00", "07:00", "UTC", now_utc=late_night) is True
    assert is_in_quiet_hours("22:00", "07:00", "UTC", now_utc=midday) is False

    with make_phase3_client(tmp_path) as client:
        # Templates available
        tpl = client.get("/api/v1/workflows/templates")
        assert tpl.status_code == 200
        assert len(tpl.json()["items"]) >= 3

        # Create persistent scheduled workflow
        created = client.post(
            "/api/v1/workflows",
            json={
                "name": "Morning Task Digest",
                "description": "Prepare daily task overview",
                "trigger_type": "interval",
                "schedule_value": "30",
                "prompt_template": "Summarise my pending tasks and daily schedule.",
                "assigned_agents": ["nova_personal"],
                "approved_tools": ["tasks_crud"],
                "required_permissions": ["read_tasks"],
                "approval_required": False,
                "quiet_hours_start": "22:00",
                "quiet_hours_end": "07:00",
                "timezone": "UTC",
            },
        )
        assert created.status_code == 201
        wf_id = created.json()["id"]

        # Quiet hours enforcement via direct engine tick
        engine: AutoApprovalEngine = client.app.state.auto_engine
        skipped = engine.execute_workflow(
            workflow_id=wf_id,
            owner_id=DEFAULT_OWNER_ID,
            trigger_source="scheduler",
            respect_quiet_hours=True,
            now_utc=late_night,
        )
        assert skipped["status"] == "skipped_quiet_hours"

        # Normal execution completes cleanly
        run_res = client.post(f"/api/v1/workflows/{wf_id}/run", json={"respect_quiet_hours": False})
        assert run_res.status_code == 200
        assert run_res.json()["status"] == "completed"

        # Duplicate execution guard blocks concurrent run
        engine._active_workflow_ids.add(wf_id)
        try:
            dup = client.post(f"/api/v1/workflows/{wf_id}/run", json={"respect_quiet_hours": False})
            assert dup.status_code == 409
            assert dup.json()["error"]["code"] == "WORKFLOW_ALREADY_RUNNING"
        finally:
            engine._active_workflow_ids.discard(wf_id)

        # Pause & delete workflow
        paused = client.patch(f"/api/v1/workflows/{wf_id}", json={"status": "paused"})
        assert paused.status_code == 200
        assert paused.json()["status"] == "paused"

        runs = client.get("/api/v1/workflows/runs").json()
        assert runs["total"] >= 2


def test_approval_centre_exact_binding_no_self_approval_and_no_replay(tmp_path: Path) -> None:
    with make_phase3_client(tmp_path) as client:
        # Workflow requiring human approval queues in Approval Centre
        wf = client.post(
            "/api/v1/workflows",
            json={
                "name": "Approval-Gated Security Report",
                "trigger_type": "manual",
                "prompt_template": "Analyse ISO 27001 controls and draft report.",
                "assigned_agents": ["nova_guard"],
                "approval_required": True,
            },
        ).json()
        run = client.post(f"/api/v1/workflows/{wf['id']}/run").json()
        assert run["status"] == "awaiting_approval"
        approval_id = run["approval_id"]
        assert approval_id

        approvals = client.get("/api/v1/approvals").json()
        assert approvals["pending_count"] == 1
        target_approval = approvals["items"][0]
        args_hash = target_approval["args_hash"]

        # 1. Agent cannot self-approve -> 403
        self_approve = client.post(
            "/api/v1/approvals/decision",
            json={
                "approval_id": approval_id,
                "decision": "approved",
                "actor_type": "agent",
            },
        )
        assert self_approve.status_code == 403
        assert self_approve.json()["error"]["code"] == "AGENT_SELF_APPROVAL_BLOCKED"

        # 2. Tampered argument hash rejected -> 409
        bad_hash = client.post(
            "/api/v1/approvals/decision",
            json={
                "approval_id": approval_id,
                "decision": "approved",
                "expected_args_hash": "0" * 64,
            },
        )
        assert bad_hash.status_code == 409
        assert bad_hash.json()["error"]["code"] == "APPROVAL_ARGUMENT_MISMATCH"

        # 3. Valid human approval with exact args hash executes once
        ok = client.post(
            "/api/v1/approvals/decision",
            json={
                "approval_id": approval_id,
                "decision": "approved",
                "expected_args_hash": args_hash,
            },
        )
        assert ok.status_code == 200
        assert ok.json()["status"] == "executed"
        assert ok.json()["workflow_run"]["status"] == "completed"

        # 4. Replay attempt on already-finalised approval blocked -> 409
        replay = client.post(
            "/api/v1/approvals/decision",
            json={
                "approval_id": approval_id,
                "decision": "approved",
                "expected_args_hash": args_hash,
            },
        )
        assert replay.status_code == 409
        assert replay.json()["error"]["code"] == "APPROVAL_REPLAY_BLOCKED"

        # 5. Expired approval rejected -> 410
        exp_req = client.post(
            "/api/v1/approvals",
            json={
                "risk_tier": "sensitive",
                "action": "email.send",
                "target": "team@example.com",
                "arguments": {"subject": "Weekly Digest"},
                "expected_impact": "Sends external email",
                "agent_id": "nova_office",
                "ttl_minutes": 1,
            },
        ).json()
        engine: AutoApprovalEngine = client.app.state.auto_engine
        past = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
        with engine._connect() as conn:
            conn.execute(
                "UPDATE approvals SET expires_at = ? WHERE id = ?;", (past, exp_req["id"])
            )
        expired_res = client.post(
            "/api/v1/approvals/decision",
            json={"approval_id": exp_req["id"], "decision": "approved"},
        )
        assert expired_res.status_code == 410
        assert expired_res.json()["error"]["code"] == "APPROVAL_EXPIRED"


def test_global_emergency_stop_blocks_and_requires_manual_resume(tmp_path: Path) -> None:
    with make_phase3_client(tmp_path) as client:
        wf = client.post(
            "/api/v1/workflows",
            json={
                "name": "Scheduled Briefing",
                "trigger_type": "manual",
                "prompt_template": "Summarise tasks.",
                "approval_required": False,
            },
        ).json()

        # Activate Global Emergency Stop
        stop = client.post(
            "/api/v1/emergency-stop",
            json={"reason": "Security operator halt"},
        )
        assert stop.status_code == 200
        assert stop.json()["active"] is True

        # Blocks multi-agent run, workflow run, and app launch with HTTP 423
        blocked_agent = client.post(
            "/api/v1/agents/run",
            json={"prompt": "Review security logs"},
        )
        assert blocked_agent.status_code == 423
        assert blocked_agent.json()["error"]["code"] == "EMERGENCY_STOP_ACTIVE"

        blocked_wf = client.post(f"/api/v1/workflows/{wf['id']}/run")
        assert blocked_wf.status_code == 423

        blocked_launch = client.post(
            "/api/v1/system/apps/launch",
            json={"app_id": "notepad", "dry_run": True},
        )
        assert blocked_launch.status_code == 423

        # Manual resumption clears the stop
        resumed = client.post("/api/v1/emergency-stop/resume")
        assert resumed.status_code == 200
        assert resumed.json()["active"] is False

        # Workflow runs normally again
        after_resume = client.post(f"/api/v1/workflows/{wf['id']}/run")
        assert after_resume.status_code == 200
        assert after_resume.json()["status"] == "completed"
