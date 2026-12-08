"""NOVA AI V2.0 Mobility, Device Pairing, Cross-Device Sync & Notification Centre."""

from __future__ import annotations

import json
import secrets
import sqlite3
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.services.storage import DEFAULT_OWNER_ID, utc_now_iso

SENSITIVE_SYNC_ACTIONS = frozenset(
    {
        "email.send",
        "calendar.modify",
        "file.delete",
        "system.launch",
        "workflow.sensitive_execute",
    }
)


class MobilitySyncService:
    """Owner-scoped device pairing, revocation, cross-device sync & notification persistence."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS devices (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    device_type TEXT NOT NULL DEFAULT 'mobile_pwa',
                    permissions_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'active',
                    last_active_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT
                );

                CREATE TABLE IF NOT EXISTS pairing_codes (
                    code TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    device_name TEXT NOT NULL,
                    device_type TEXT NOT NULL,
                    permissions_json TEXT NOT NULL DEFAULT '[]',
                    expires_at TEXT NOT NULL,
                    used INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notifications (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'system',
                    priority TEXT NOT NULL DEFAULT 'normal',
                    title TEXT NOT NULL,
                    body TEXT NOT NULL,
                    privacy_safe_preview TEXT NOT NULL,
                    action_module TEXT NOT NULL DEFAULT 'command-centre',
                    is_read INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sync_log (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    idempotency_key TEXT UNIQUE NOT NULL,
                    client_updated_at TEXT NOT NULL,
                    server_updated_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    # --- Devices & Short-Lived Single-Use Pairing ---

    @staticmethod
    def _device_row(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "device_type": row["device_type"],
            "permissions": json.loads(row["permissions_json"] or "[]"),
            "status": row["status"],
            "last_active_at": row["last_active_at"],
            "created_at": row["created_at"],
            "revoked_at": row["revoked_at"],
        }

    def list_devices(self, owner_id: str = DEFAULT_OWNER_ID) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM devices WHERE owner_id = ? ORDER BY created_at DESC;",
                (owner_id,),
            ).fetchall()
        return [self._device_row(r) for r in rows]

    def create_pairing_code(
        self,
        *,
        owner_id: str,
        device_name: str,
        device_type: str = "mobile_pwa",
        permissions: list[str] | None = None,
        ttl_seconds: int = 300,
    ) -> dict[str, Any]:
        """Generate a short-lived single-use pairing code (zero permanent credentials in QR)."""
        raw = secrets.token_hex(4).upper()
        code = f"{raw[:4]}-{raw[4:]}"
        now = datetime.now(UTC)
        expires = now + timedelta(seconds=max(30, min(ttl_seconds, 600)))
        perms = permissions or ["read_status", "chat", "tasks", "approve_actions"]
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pairing_codes (
                    code, owner_id, device_name, device_type, permissions_json,
                    expires_at, used, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 0, ?);
                """,
                (
                    code,
                    owner_id,
                    device_name.strip()[:80],
                    device_type[:32],
                    json.dumps(perms),
                    expires.isoformat(),
                    now.isoformat(),
                ),
            )
        return {
            "pairing_code": code,
            "device_name": device_name.strip()[:80],
            "device_type": device_type[:32],
            "permissions": perms,
            "expires_at": expires.isoformat(),
            "single_use": True,
            "qr_payload": json.dumps(
                {
                    "app": "NOVA AI",
                    "pairing_code": code,
                    "expires_at": expires.isoformat(),
                }
            ),
            "security_note": (
                "Short-lived single-use pairing code bound to your authenticated NOVA account. "
                "Contains zero permanent API keys or session tokens."
            ),
        }

    def verify_pairing_code(
        self,
        *,
        owner_id: str,
        pairing_code: str,
        device_name_override: str | None = None,
    ) -> dict[str, Any]:
        clean = pairing_code.strip().upper()
        now = datetime.now(UTC)
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM pairing_codes WHERE code = ? AND owner_id = ?;",
                (clean, owner_id),
            ).fetchone()
            if not row:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "PAIRING_CODE_INVALID", "message": "Pairing code not found."},
                )
            if int(row["used"]) == 1:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "PAIRING_CODE_ALREADY_USED",
                        "message": "Single-use pairing code has already been redeemed.",
                    },
                )
            if row["expires_at"] < now.isoformat():
                raise HTTPException(
                    status_code=410,
                    detail={
                        "code": "PAIRING_CODE_EXPIRED",
                        "message": "Pairing code has expired. Generate a fresh code.",
                    },
                )

            conn.execute("UPDATE pairing_codes SET used = 1 WHERE code = ?;", (clean,))
            did = f"dev-{uuid.uuid4().hex[:12]}"
            final_name = (device_name_override or row["device_name"]).strip()[:80]
            now_iso = now.isoformat()
            conn.execute(
                """
                INSERT INTO devices (
                    id, owner_id, name, device_type, permissions_json, status,
                    last_active_at, created_at
                ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?);
                """,
                (
                    did,
                    owner_id,
                    final_name,
                    row["device_type"],
                    row["permissions_json"],
                    now_iso,
                    now_iso,
                ),
            )
            dev = conn.execute("SELECT * FROM devices WHERE id = ?;", (did,)).fetchone()
            assert dev is not None
            return self._device_row(dev)

    def revoke_device(self, *, owner_id: str, device_id: str) -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE devices SET status = 'revoked', revoked_at = ?
                WHERE id = ? AND owner_id = ?;
                """,
                (now, device_id, owner_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "DEVICE_NOT_FOUND", "message": "Device not found."},
                )
            row = conn.execute("SELECT * FROM devices WHERE id = ?;", (device_id,)).fetchone()
            assert row is not None
            return self._device_row(row)

    def assert_device_active(self, *, owner_id: str, device_id: str) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM devices WHERE id = ? AND owner_id = ?;",
                (device_id, owner_id),
            ).fetchone()
            if not row:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "DEVICE_NOT_FOUND", "message": "Unknown device."},
                )
            if row["status"] != "active":
                raise HTTPException(
                    status_code=403,
                    detail={
                        "code": "DEVICE_REVOKED",
                        "message": "Device access has been revoked. Pair the device again.",
                    },
                )
            now = utc_now_iso()
            conn.execute("UPDATE devices SET last_active_at = ? WHERE id = ?;", (now, device_id))
            return self._device_row(row)

    # --- Cross-Device Synchronisation ---

    def get_sync_status(self, owner_id: str = DEFAULT_OWNER_ID) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            active_devices = conn.execute(
                "SELECT COUNT(*) AS c FROM devices WHERE owner_id = ? AND status = 'active';",
                (owner_id,),
            ).fetchone()
            last_sync = conn.execute(
                "SELECT MAX(created_at) AS ts, COUNT(*) AS c FROM sync_log WHERE owner_id = ?;",
                (owner_id,),
            ).fetchone()
            conflicts = conn.execute(
                "SELECT COUNT(*) AS c FROM sync_log WHERE owner_id = ? AND status = 'conflict';",
                (owner_id,),
            ).fetchone()
        return {
            "sync_ready": True,
            "active_devices": int(active_devices["c"]) if active_devices else 0,
            "synced_events_count": int(last_sync["c"]) if last_sync else 0,
            "last_synced_at": last_sync["ts"] if last_sync else None,
            "conflict_count": int(conflicts["c"]) if conflicts else 0,
            "sensitive_replay_blocked": True,
            "note": (
                "Owner-scoped cross-device state sync active. Offline queued sensitive external "
                "actions are never auto-replayed without fresh human approval."
            ),
        }

    def push_sync_events(
        self,
        *,
        owner_id: str,
        device_id: str,
        events: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if device_id != "primary-web":
            self.assert_device_active(owner_id=owner_id, device_id=device_id)

        applied = 0
        duplicates = 0
        conflicts: list[dict[str, Any]] = []
        blocked_sensitive: list[dict[str, Any]] = []
        now = utc_now_iso()

        with self._lock, self._connect() as conn:
            for ev in events[:50]:
                idem = str(ev.get("idempotency_key") or uuid.uuid4().hex)[:80]
                entity_type = str(ev.get("entity_type") or "preference")[:40]
                entity_id = str(ev.get("entity_id") or "default")[:64]
                action = str(ev.get("action") or "update")[:64]
                client_ts = str(ev.get("client_updated_at") or now)

                existing = conn.execute(
                    "SELECT id FROM sync_log WHERE idempotency_key = ?;", (idem,)
                ).fetchone()
                if existing:
                    duplicates += 1
                    continue

                if action in SENSITIVE_SYNC_ACTIONS:
                    status = "skipped_sensitive_requires_revalidation"
                    blocked_sensitive.append(
                        {
                            "idempotency_key": idem,
                            "action": action,
                            "reason": "Sensitive queued actions require fresh human approval.",
                        }
                    )
                else:
                    prev = conn.execute(
                        """
                        SELECT MAX(server_updated_at) AS latest
                        FROM sync_log
                        WHERE owner_id = ? AND entity_type = ? AND entity_id = ?
                          AND status = 'applied';
                        """,
                        (owner_id, entity_type, entity_id),
                    ).fetchone()
                    latest_srv = prev["latest"] if prev else None
                    if latest_srv and client_ts < latest_srv:
                        status = "conflict"
                        conflicts.append(
                            {
                                "idempotency_key": idem,
                                "entity_type": entity_type,
                                "entity_id": entity_id,
                                "client_updated_at": client_ts,
                                "server_updated_at": latest_srv,
                            }
                        )
                    else:
                        status = "applied"
                        applied += 1

                conn.execute(
                    """
                    INSERT INTO sync_log (
                        id, owner_id, device_id, entity_type, entity_id,
                        idempotency_key, client_updated_at, server_updated_at,
                        status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        uuid.uuid4().hex,
                        owner_id,
                        device_id,
                        entity_type,
                        entity_id,
                        idem,
                        client_ts,
                        now,
                        status,
                        now,
                    ),
                )

        return {
            "synced_at": now,
            "applied": applied,
            "duplicates_ignored": duplicates,
            "conflicts": conflicts,
            "blocked_sensitive": blocked_sensitive,
        }

    # --- Mobile & Dashboard Notification Centre ---

    def list_notifications(
        self, owner_id: str = DEFAULT_OWNER_ID, limit: int = 40
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM notifications WHERE owner_id = ?
                ORDER BY is_read ASC, created_at DESC LIMIT ?;
                """,
                (owner_id, limit),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "category": r["category"],
                "priority": r["priority"],
                "title": r["title"],
                "body": r["body"],
                "privacy_safe_preview": r["privacy_safe_preview"],
                "action_module": r["action_module"],
                "is_read": bool(r["is_read"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def create_notification(
        self,
        *,
        owner_id: str,
        category: str,
        priority: str,
        title: str,
        body: str,
        action_module: str = "command-centre",
    ) -> dict[str, Any]:
        nid = uuid.uuid4().hex
        now = utc_now_iso()
        # Lock-screen safe preview omits confidential message bodies by default
        safe_preview = f"NOVA {category.capitalize()} notification — open NOVA to view details."
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO notifications (
                    id, owner_id, category, priority, title, body,
                    privacy_safe_preview, action_module, is_read, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?);
                """,
                (
                    nid,
                    owner_id,
                    category[:32],
                    priority[:16],
                    title.strip()[:120],
                    body.strip()[:600],
                    safe_preview,
                    action_module[:40],
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM notifications WHERE id = ?;", (nid,)).fetchone()
            assert row is not None
            return {
                "id": row["id"],
                "category": row["category"],
                "priority": row["priority"],
                "title": row["title"],
                "body": row["body"],
                "privacy_safe_preview": row["privacy_safe_preview"],
                "action_module": row["action_module"],
                "is_read": bool(row["is_read"]),
                "created_at": row["created_at"],
            }

    def mark_notification_read(self, notification_id: str, owner_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "UPDATE notifications SET is_read = 1 WHERE id = ? AND owner_id = ?;",
                (notification_id, owner_id),
            )
            return cur.rowcount > 0

    def delete_notification(self, notification_id: str, owner_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM notifications WHERE id = ? AND owner_id = ?;",
                (notification_id, owner_id),
            )
            return cur.rowcount > 0
