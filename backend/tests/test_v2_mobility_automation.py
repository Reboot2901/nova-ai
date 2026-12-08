"""Automated V2.0 tests: Device Pairing, Sync, Notifications, Automation Studio & Voice Commands."""

from __future__ import annotations

import hashlib
import hmac
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from tests.test_phase3_memory_auth import make_phase3_client


def test_v2_device_pairing_expiry_single_use_and_revocation(tmp_path: Path) -> None:
    with make_phase3_client(tmp_path) as client:
        # 1. Generate short-lived single-use pairing code (zero permanent secrets in QR)
        pair = client.post(
            "/api/v1/devices/pair",
            json={"device_name": "Pixel 9 Pro", "device_type": "mobile_android"},
        )
        assert pair.status_code == 201
        code = pair.json()["pairing_code"]
        assert "AIza" not in pair.json()["qr_payload"]

        # 2. Verify code pairs the device cleanly
        dev = client.post("/api/v1/devices/verify", json={"pairing_code": code})
        assert dev.status_code == 201
        dev_id = dev.json()["id"]
        assert dev.json()["status"] == "active"

        # 3. Replay of single-use pairing code blocked -> 409
        replay = client.post("/api/v1/devices/verify", json={"pairing_code": code})
        assert replay.status_code == 409
        assert replay.json()["error"]["code"] == "PAIRING_CODE_ALREADY_USED"

        # 4. Expired pairing code blocked -> 410
        pair2 = client.post(
            "/api/v1/devices/pair",
            json={"device_name": "Old Tablet", "device_type": "tablet"},
        ).json()
        past = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
        with client.app.state.mobility._connect() as conn:  # noqa: SLF001
            conn.execute(
                "UPDATE pairing_codes SET expires_at = ? WHERE code = ?;",
                (past, pair2["pairing_code"]),
            )
        exp = client.post("/api/v1/devices/verify", json={"pairing_code": pair2["pairing_code"]})
        assert exp.status_code == 410
        assert exp.json()["error"]["code"] == "PAIRING_CODE_EXPIRED"

        # 5. Revoke device -> subsequent sync push from revoked device blocked (403)
        rev = client.post("/api/v1/devices/revoke", json={"device_id": dev_id})
        assert rev.status_code == 200
        assert rev.json()["status"] == "revoked"

        blocked_sync = client.post(
            "/api/v1/sync/push",
            json={"device_id": dev_id, "events": [{"idempotency_key": "k1", "action": "update"}]},
        )
        assert blocked_sync.status_code == 403
        assert blocked_sync.json()["error"]["code"] == "DEVICE_REVOKED"


def test_v2_cross_device_sync_conflicts_sensitive_replay_block_and_notifications(
    tmp_path: Path,
) -> None:
    with make_phase3_client(tmp_path) as client:
        now = datetime.now(UTC).isoformat()
        older = (datetime.now(UTC) - timedelta(hours=2)).isoformat()

        r1 = client.post(
            "/api/v1/sync/push",
            json={
                "device_id": "primary-web",
                "events": [
                    {
                        "idempotency_key": "sync-1",
                        "entity_type": "task",
                        "entity_id": "t-1",
                        "action": "update",
                        "client_updated_at": now,
                    },
                    # Duplicate idempotency key ignored
                    {
                        "idempotency_key": "sync-1",
                        "entity_type": "task",
                        "entity_id": "t-1",
                        "action": "update",
                        "client_updated_at": now,
                    },
                    # Stale timestamp produces explicit conflict
                    {
                        "idempotency_key": "sync-stale",
                        "entity_type": "task",
                        "entity_id": "t-1",
                        "action": "update",
                        "client_updated_at": older,
                    },
                    # Sensitive queued action is never auto-replayed
                    {
                        "idempotency_key": "sync-email",
                        "entity_type": "office",
                        "entity_id": "mail-1",
                        "action": "email.send",
                        "client_updated_at": now,
                    },
                ],
            },
        )
        assert r1.status_code == 200
        body = r1.json()
        assert body["applied"] == 1
        assert body["duplicates_ignored"] == 1
        assert len(body["conflicts"]) == 1
        assert len(body["blocked_sensitive"]) == 1

        # Notifications CRUD & privacy-safe lock-screen preview
        note = client.post(
            "/api/v1/notifications",
            json={
                "category": "approval",
                "priority": "high",
                "title": "Sensitive Action Pending",
                "body": "Secret project budget attachment waiting for approval.",
                "action_module": "approval-centre",
            },
        ).json()
        assert "Secret project budget" not in note["privacy_safe_preview"]
        assert client.post(f"/api/v1/notifications/{note['id']}/read").status_code == 200
        assert client.delete(f"/api/v1/notifications/{note['id']}").status_code == 200


def test_v2_automation_studio_nl_dry_run_webhook_hmac_replay_and_voice_commands(
    tmp_path: Path,
) -> None:
    with make_phase3_client(tmp_path) as client:
        # 1. Natural-language automation creator
        nl = client.post(
            "/api/v1/workflows/from-nl",
            json={
                "description": (
                    "Every weekday at 8 AM, check my calendar, list important tasks "
                    "and prepare a daily briefing"
                ),
                "timezone": "UTC",
            },
        ).json()
        assert nl["trigger_type"] == "daily_time"
        assert nl["schedule_value"] == "08:00"
        assert "nova_personal" in nl["assigned_agents"]

        # 2. Dry-run preview makes zero external changes
        dry = client.post("/api/v1/workflows/test", json=nl).json()
        assert dry["dry_run"] is True
        assert dry["external_changes_made"] is False
        assert len(dry["planned_steps"]) == 6

        # 3. Webhook HMAC-SHA256 signature & replay protection
        wf = client.post(
            "/api/v1/workflows",
            json={
                "name": "Webhook Triggered Check",
                "trigger_type": "webhook",
                "prompt_template": "Summarise tasks.",
                "approval_required": False,
                "quiet_hours_start": None,
                "quiet_hours_end": None,
            },
        ).json()
        raw_payload = b'{"event":"test"}'
        ts = str(int(time.time()))
        nonce = "nonce-unique-001"
        sig = hmac.new(
            b"nova-dev-webhook-secret",
            f"{ts}.{nonce}.".encode() + raw_payload,
            hashlib.sha256,
        ).hexdigest()

        bad_sig = client.post(
            f"/api/v1/workflows/{wf['id']}/webhook",
            content=raw_payload,
            headers={
                "X-NOVA-Signature": "0" * 64,
                "X-NOVA-Timestamp": ts,
                "X-NOVA-Nonce": nonce,
            },
        )
        assert bad_sig.status_code == 401
        assert bad_sig.json()["error"]["code"] == "WEBHOOK_SIGNATURE_INVALID"

        ok_hook = client.post(
            f"/api/v1/workflows/{wf['id']}/webhook",
            content=raw_payload,
            headers={"X-NOVA-Signature": sig, "X-NOVA-Timestamp": ts, "X-NOVA-Nonce": nonce},
        )
        assert ok_hook.status_code == 200
        assert ok_hook.json()["status"] == "completed"

        replay_hook = client.post(
            f"/api/v1/workflows/{wf['id']}/webhook",
            content=raw_payload,
            headers={"X-NOVA-Signature": sig, "X-NOVA-Timestamp": ts, "X-NOVA-Nonce": nonce},
        )
        assert replay_hook.status_code == 409
        assert replay_hook.json()["error"]["code"] == "WEBHOOK_REPLAY_BLOCKED"

        # 4. V2.0 providers, security events & voice command dispatcher
        assert client.get("/api/v1/providers").status_code == 200
        assert client.get("/api/v1/security/events").status_code == 200
        cmd = client.post(
            "/api/v1/voice/command",
            json={"transcript": "Hey NOVA, remind me to study ISO 27001 tomorrow"},
        ).json()
        assert cmd["handled"] is True
        assert cmd["action"] == "task_created"
