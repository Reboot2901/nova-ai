"""Owner-scoped SQLite persistence for Phase 5 NOVA Personal & Office (Tasks, Reminders, Drafts)."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.services.storage import DEFAULT_OWNER_ID, utc_now_iso


def parse_natural_task(raw: str) -> dict:
    """Parse natural-language cues (today, tomorrow, priority, #category) cleanly."""
    text = raw.strip()
    priority = "medium"
    category = "general"
    due_at: str | None = None

    cat_match = re.search(r"#([A-Za-z0-9_-]{2,24})", text)
    if cat_match:
        category = cat_match.group(1).lower()
        text = re.sub(r"#[A-Za-z0-9_-]{2,24}", "", text).strip()

    lowered = text.lower()
    if any(w in lowered for w in ("urgent", "critical", "asap", "p0")):
        priority = "critical"
    elif any(w in lowered for w in ("high priority", "important", "p1")):
        priority = "high"
    elif any(w in lowered for w in ("low priority", "someday", "p3")):
        priority = "low"

    now = datetime.now(UTC)
    if "tomorrow" in lowered:
        due_dt = (now + timedelta(days=1)).replace(hour=17, minute=0, second=0, microsecond=0)
        due_at = due_dt.isoformat()
    elif "today" in lowered or "tonight" in lowered:
        due_dt = now.replace(hour=18, minute=0, second=0, microsecond=0)
        due_at = due_dt.isoformat()
    else:
        in_days = re.search(r"\bin\s+(\d{1,2})\s+days?\b", lowered)
        if in_days:
            due_dt = (now + timedelta(days=int(in_days.group(1)))).replace(
                hour=17, minute=0, second=0, microsecond=0
            )
            due_at = due_dt.isoformat()

    cleaned_title = re.sub(
        r"(?i)\b(high priority|low priority|urgent|critical|asap|today|tomorrow|tonight)\b",
        "",
        text,
    )
    cleaned_title = " ".join(cleaned_title.split()).strip(" -,:;") or raw.strip()
    return {
        "title": cleaned_title[:160],
        "priority": priority,
        "category": category,
        "due_at": due_at,
    }


class PersonalOfficeStore:
    """Owner-scoped SQLite store for Tasks, Reminders, Reflections, and Office Drafts."""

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
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    priority TEXT NOT NULL DEFAULT 'medium',
                    category TEXT NOT NULL DEFAULT 'general',
                    due_at TEXT,
                    recurrence TEXT NOT NULL DEFAULT 'none',
                    subtasks_json TEXT NOT NULL DEFAULT '[]',
                    completed INTEGER NOT NULL DEFAULT 0,
                    completed_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_tasks_owner ON tasks(owner_id, completed, due_at);

                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    remind_at TEXT NOT NULL,
                    timezone TEXT NOT NULL DEFAULT 'UTC',
                    notes TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_reminders_owner
                    ON reminders(owner_id, status, remind_at);

                CREATE TABLE IF NOT EXISTS reflections (
                    owner_id TEXT NOT NULL,
                    date_iso TEXT NOT NULL,
                    wins TEXT NOT NULL DEFAULT '',
                    blockers TEXT NOT NULL DEFAULT '',
                    tomorrow_focus TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (owner_id, date_iso)
                );

                CREATE TABLE IF NOT EXISTS office_proposals (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'awaiting_approval',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS integration_revocations (
                    owner_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    revoked_at TEXT NOT NULL,
                    PRIMARY KEY (owner_id, provider)
                );
                """
            )

    # --- Tasks ---

    def _row_to_task(self, row: sqlite3.Row) -> dict:
        due_at = row["due_at"]
        completed = bool(row["completed"])
        is_overdue = False
        if due_at and not completed:
            is_overdue = due_at < utc_now_iso()
        return {
            "id": row["id"],
            "owner_id": row["owner_id"],
            "title": row["title"],
            "description": row["description"],
            "priority": row["priority"],
            "category": row["category"],
            "due_at": due_at,
            "recurrence": row["recurrence"],
            "subtasks": json.loads(row["subtasks_json"] or "[]"),
            "completed": completed,
            "completed_at": row["completed_at"],
            "is_overdue": is_overdue,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_tasks(
        self,
        *,
        owner_id: str = DEFAULT_OWNER_ID,
        q: str | None = None,
        status: str | None = None,
        priority: str | None = None,
    ) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM tasks
                WHERE owner_id = ?
                ORDER BY completed ASC, CASE priority
                    WHEN 'critical' THEN 0 WHEN 'high' THEN 1
                    WHEN 'medium' THEN 2 ELSE 3 END,
                    due_at ASC NULLS LAST, updated_at DESC;
                """,
                (owner_id,),
            ).fetchall()
        items = [self._row_to_task(r) for r in rows]
        if q and q.strip():
            needle = q.strip().lower()
            items = [
                t
                for t in items
                if needle in t["title"].lower()
                or needle in t["description"].lower()
                or needle in t["category"].lower()
            ]
        if status == "active":
            items = [t for t in items if not t["completed"]]
        elif status == "completed":
            items = [t for t in items if t["completed"]]
        elif status == "overdue":
            items = [t for t in items if t["is_overdue"]]
        if priority:
            items = [t for t in items if t["priority"] == priority]
        return items

    def create_task(
        self,
        *,
        owner_id: str,
        title: str,
        description: str = "",
        priority: str = "medium",
        category: str = "general",
        due_at: str | None = None,
        recurrence: str = "none",
        subtasks: list[dict] | None = None,
    ) -> dict:
        task_id = uuid.uuid4().hex
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO tasks (
                    id, owner_id, title, description, priority, category,
                    due_at, recurrence, subtasks_json, completed, completed_at,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?);
                """,
                (
                    task_id,
                    owner_id,
                    title.strip()[:160],
                    description.strip()[:2000],
                    priority,
                    category.strip().lower()[:40] or "general",
                    due_at,
                    recurrence,
                    json.dumps(subtasks or []),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,)).fetchone()
            assert row is not None
            return self._row_to_task(row)

    def update_task(self, task_id: str, owner_id: str, patch: dict) -> dict | None:
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM tasks WHERE id = ? AND owner_id = ?;",
                (task_id, owner_id),
            ).fetchone()
            if not existing:
                return None

            title = patch.get("title", existing["title"])
            description = patch.get("description", existing["description"])
            priority = patch.get("priority", existing["priority"])
            category = patch.get("category", existing["category"])
            due_at = patch["due_at"] if "due_at" in patch else existing["due_at"]
            recurrence = patch.get("recurrence", existing["recurrence"])
            subtasks_json = (
                json.dumps(patch["subtasks"])
                if "subtasks" in patch and patch["subtasks"] is not None
                else existing["subtasks_json"]
            )
            completed = (
                1
                if patch.get("completed")
                else 0
                if "completed" in patch and patch["completed"] is not None
                else existing["completed"]
            )
            now = utc_now_iso()
            completed_at = existing["completed_at"]
            if completed and not existing["completed"]:
                completed_at = now
            elif not completed:
                completed_at = None

            conn.execute(
                """
                UPDATE tasks
                SET title = ?, description = ?, priority = ?, category = ?,
                    due_at = ?, recurrence = ?, subtasks_json = ?,
                    completed = ?, completed_at = ?, updated_at = ?
                WHERE id = ? AND owner_id = ?;
                """,
                (
                    str(title).strip()[:160],
                    str(description).strip()[:2000],
                    priority,
                    str(category).strip().lower()[:40],
                    due_at,
                    recurrence,
                    subtasks_json,
                    completed,
                    completed_at,
                    now,
                    task_id,
                    owner_id,
                ),
            )
            row = conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,)).fetchone()
            assert row is not None
            return self._row_to_task(row)

    def delete_task(self, task_id: str, owner_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM tasks WHERE id = ? AND owner_id = ?;",
                (task_id, owner_id),
            )
            return cur.rowcount > 0

    # --- Reminders ---

    def list_reminders(self, owner_id: str = DEFAULT_OWNER_ID) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM reminders
                WHERE owner_id = ?
                ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, remind_at ASC;
                """,
                (owner_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def create_reminder(
        self,
        *,
        owner_id: str,
        title: str,
        remind_at: str,
        timezone: str = "UTC",
        notes: str = "",
    ) -> dict:
        rid = uuid.uuid4().hex
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO reminders
                    (id, owner_id, title, remind_at, timezone, notes, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'pending', ?);
                """,
                (rid, owner_id, title.strip()[:160], remind_at, timezone, notes.strip()[:500], now),
            )
            row = conn.execute("SELECT * FROM reminders WHERE id = ?;", (rid,)).fetchone()
            assert row is not None
            return dict(row)

    def update_reminder_status(self, reminder_id: str, owner_id: str, status: str) -> dict | None:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "UPDATE reminders SET status = ? WHERE id = ? AND owner_id = ?;",
                (status, reminder_id, owner_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM reminders WHERE id = ?;", (reminder_id,)).fetchone()
            return dict(row) if row else None

    def delete_reminder(self, reminder_id: str, owner_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM reminders WHERE id = ? AND owner_id = ?;",
                (reminder_id, owner_id),
            )
            return cur.rowcount > 0

    # --- Daily Reflection ---

    def get_reflection(self, owner_id: str, date_iso: str) -> dict:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM reflections WHERE owner_id = ? AND date_iso = ?;",
                (owner_id, date_iso),
            ).fetchone()
        if not row:
            return {
                "date_iso": date_iso,
                "wins": "",
                "blockers": "",
                "tomorrow_focus": "",
                "updated_at": None,
            }
        return dict(row)

    def save_reflection(
        self, owner_id: str, date_iso: str, wins: str, blockers: str, tomorrow_focus: str
    ) -> dict:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO reflections
                    (owner_id, date_iso, wins, blockers, tomorrow_focus, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(owner_id, date_iso) DO UPDATE SET
                    wins = excluded.wins,
                    blockers = excluded.blockers,
                    tomorrow_focus = excluded.tomorrow_focus,
                    updated_at = excluded.updated_at;
                """,
                (owner_id, date_iso, wins[:1500], blockers[:1500], tomorrow_focus[:1500], now),
            )
        return {
            "date_iso": date_iso,
            "wins": wins[:1500],
            "blockers": blockers[:1500],
            "tomorrow_focus": tomorrow_focus[:1500],
            "updated_at": now,
        }

    # --- Office Proposals & Drafts (Approval-Gated) ---

    def create_proposal(self, *, owner_id: str, kind: str, title: str, payload: dict) -> dict:
        pid = uuid.uuid4().hex
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO office_proposals
                    (id, owner_id, kind, title, payload_json, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'awaiting_approval', ?, ?);
                """,
                (pid, owner_id, kind, title[:160], json.dumps(payload), now, now),
            )
        return {
            "id": pid,
            "kind": kind,
            "title": title[:160],
            "payload": payload,
            "status": "awaiting_approval",
            "created_at": now,
            "updated_at": now,
        }

    def list_proposals(self, owner_id: str, kind: str | None = None) -> list[dict]:
        with self._lock, self._connect() as conn:
            if kind:
                rows = conn.execute(
                    """
                    SELECT * FROM office_proposals
                    WHERE owner_id = ? AND kind = ?
                    ORDER BY created_at DESC LIMIT 50;
                    """,
                    (owner_id, kind),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM office_proposals
                    WHERE owner_id = ?
                    ORDER BY created_at DESC LIMIT 50;
                    """,
                    (owner_id,),
                ).fetchall()
        return [
            {
                "id": r["id"],
                "kind": r["kind"],
                "title": r["title"],
                "payload": json.loads(r["payload_json"] or "{}"),
                "status": r["status"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def update_proposal_status(self, proposal_id: str, owner_id: str, status: str) -> dict | None:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE office_proposals
                SET status = ?, updated_at = ?
                WHERE id = ? AND owner_id = ?;
                """,
                (status, now, proposal_id, owner_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM office_proposals WHERE id = ?;", (proposal_id,)
            ).fetchone()
            assert row is not None
            return {
                "id": row["id"],
                "kind": row["kind"],
                "title": row["title"],
                "payload": json.loads(row["payload_json"] or "{}"),
                "status": row["status"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }

    def mark_integration_revoked(self, owner_id: str, provider: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO integration_revocations (owner_id, provider, revoked_at)
                VALUES (?, ?, ?)
                ON CONFLICT(owner_id, provider) DO UPDATE SET revoked_at = excluded.revoked_at;
                """,
                (owner_id, provider, utc_now_iso()),
            )

    def get_revoked_providers(self, owner_id: str) -> set[str]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT provider FROM integration_revocations WHERE owner_id = ?;",
                (owner_id,),
            ).fetchall()
        return {str(r["provider"]) for r in rows}
