"""Phase 7 NOVA Auto: Persistent scheduler, Approval Centre & Global Emergency Stop."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException

from app.agents.orchestrator import AgentOrchestrator
from app.services.storage import DEFAULT_OWNER_ID, utc_now_iso

VALID_TRIGGERS = {"manual", "interval", "daily_time", "event", "webhook", "conditional"}
VALID_RISK_TIERS = {"read_only", "low_impact", "sensitive"}

WORKFLOW_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "id": "weekday_morning_briefing",
        "name": "Weekday Morning Briefing",
        "description": (
            "Generates a morning digest of priority tasks, overdue items, and study focus "
            "each weekday at 08:00."
        ),
        "trigger_type": "daily_time",
        "schedule_value": "08:00",
        "prompt_template": "Prepare my weekday morning briefing covering tasks and priorities.",
        "assigned_agents": ["nova_personal", "nova_auto"],
        "approved_tools": ["tasks_crud", "briefing_builder"],
        "required_permissions": ["read_tasks", "notify_user"],
        "approval_required": False,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
    },
    {
        "id": "evening_reflection_prompt",
        "name": "Evening Reflection & Tomorrow Prep",
        "description": "Prompts an end-of-day wins/blockers reflection at 20:30.",
        "trigger_type": "daily_time",
        "schedule_value": "20:30",
        "prompt_template": (
            "Summarise completed items today and suggest top 3 priorities for tomorrow."
        ),
        "assigned_agents": ["nova_personal", "nova_life"],
        "approved_tools": ["tasks_crud", "habit_tracker"],
        "required_permissions": ["read_tasks", "read_habits"],
        "approval_required": False,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
    },
    {
        "id": "sensitive_external_digest",
        "name": "Approval-Gated External Status Draft",
        "description": (
            "Prepares a weekly security & project summary draft and routes to the Approval Centre "
            "before any external dispatch."
        ),
        "trigger_type": "interval",
        "schedule_value": "10080",
        "prompt_template": "Review security status and prepare an email draft for approval.",
        "assigned_agents": ["nova_guard", "nova_office"],
        "approved_tools": ["policy_mapper", "gmail_draft"],
        "required_permissions": ["read_docs", "propose_email_draft"],
        "approval_required": True,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
    },
)


def compute_args_hash(action: str, target: str, arguments: dict[str, Any]) -> str:
    """Deterministic SHA-256 binding over action, target, and exact arguments."""
    canonical = json.dumps(
        {"action": action, "target": target, "arguments": arguments},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_in_quiet_hours(
    start_hhmm: str | None,
    end_hhmm: str | None,
    timezone_name: str = "UTC",
    now_utc: datetime | None = None,
) -> bool:
    """Return True if local time in timezone_name falls inside [start_hhmm, end_hhmm)."""
    if not start_hhmm or not end_hhmm:
        return False
    try:
        sh, sm = (int(p) for p in start_hhmm.split(":"))
        eh, em = (int(p) for p in end_hhmm.split(":"))
    except ValueError:
        return False

    current = now_utc or datetime.now(UTC)
    try:
        tz = ZoneInfo(timezone_name)
        local_dt = current.astimezone(tz)
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        local_dt = current.astimezone(UTC)

    now_min = local_dt.hour * 60 + local_dt.minute
    start_min = sh * 60 + sm
    end_min = eh * 60 + em

    if start_min == end_min:
        return False
    if start_min < end_min:
        return start_min <= now_min < end_min
    return now_min >= start_min or now_min < end_min


def compute_next_run_iso(
    trigger_type: str, schedule_value: str, now_utc: datetime | None = None
) -> str | None:
    """Calculate the next scheduled UTC ISO timestamp for interval/daily_time workflows."""
    now = now_utc or datetime.now(UTC)
    if trigger_type == "interval":
        try:
            minutes = max(1, int(schedule_value))
        except ValueError:
            minutes = 60
        return (now + timedelta(minutes=minutes)).isoformat()
    if trigger_type == "daily_time":
        try:
            hh, mm = (int(p) for p in schedule_value.split(":"))
            candidate = now.replace(hour=hh % 24, minute=mm % 60, second=0, microsecond=0)
            if candidate <= now:
                candidate += timedelta(days=1)
            return candidate.isoformat()
        except ValueError:
            return (now + timedelta(days=1)).isoformat()
    return None


class AutoApprovalEngine:
    """Persistent workflow scheduler, human-in-the-loop Approval Centre, and Emergency Stop."""

    def __init__(self, db_path: Path, orchestrator: AgentOrchestrator | None = None) -> None:
        self.db_path = db_path
        self.orchestrator = orchestrator
        self._lock = threading.RLock()
        self._active_workflow_ids: set[str] = set()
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
                CREATE TABLE IF NOT EXISTS workflows (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    trigger_type TEXT NOT NULL DEFAULT 'manual',
                    schedule_value TEXT NOT NULL DEFAULT '',
                    prompt_template TEXT NOT NULL,
                    assigned_agents_json TEXT NOT NULL DEFAULT '[]',
                    approved_tools_json TEXT NOT NULL DEFAULT '[]',
                    required_permissions_json TEXT NOT NULL DEFAULT '[]',
                    approval_required INTEGER NOT NULL DEFAULT 0,
                    max_steps INTEGER NOT NULL DEFAULT 5,
                    max_retries INTEGER NOT NULL DEFAULT 2,
                    quiet_hours_start TEXT,
                    quiet_hours_end TEXT,
                    timezone TEXT NOT NULL DEFAULT 'UTC',
                    status TEXT NOT NULL DEFAULT 'active',
                    last_run_at TEXT,
                    next_run_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS workflow_runs (
                    id TEXT PRIMARY KEY,
                    workflow_id TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    trigger_source TEXT NOT NULL,
                    status TEXT NOT NULL,
                    approval_id TEXT,
                    result_summary TEXT NOT NULL DEFAULT '',
                    error_message TEXT NOT NULL DEFAULT '',
                    attempt INTEGER NOT NULL DEFAULT 1,
                    started_at TEXT NOT NULL,
                    finished_at TEXT
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    risk_tier TEXT NOT NULL DEFAULT 'sensitive',
                    action TEXT NOT NULL,
                    target TEXT NOT NULL,
                    arguments_json TEXT NOT NULL DEFAULT '{}',
                    args_hash TEXT NOT NULL,
                    expected_impact TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    workflow_id TEXT,
                    status TEXT NOT NULL DEFAULT 'pending',
                    expires_at TEXT NOT NULL,
                    decided_by TEXT,
                    decided_at TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS system_control (
                    key TEXT PRIMARY KEY,
                    active INTEGER NOT NULL DEFAULT 0,
                    reason TEXT NOT NULL DEFAULT '',
                    triggered_by TEXT NOT NULL DEFAULT '',
                    triggered_at TEXT,
                    cancelled_runs INTEGER NOT NULL DEFAULT 0
                );

                INSERT OR IGNORE INTO system_control (key, active, reason, triggered_by)
                VALUES ('emergency_stop', 0, '', '');

                CREATE TABLE IF NOT EXISTS webhook_nonces (
                    nonce TEXT PRIMARY KEY,
                    workflow_id TEXT NOT NULL,
                    received_at TEXT NOT NULL
                );
                """
            )

    # --- Global Emergency Stop ---

    @property
    def is_emergency_stopped(self) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT active FROM system_control WHERE key = 'emergency_stop';"
            ).fetchone()
            return bool(row and row["active"])

    def get_emergency_stop_state(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM system_control WHERE key = 'emergency_stop';"
            ).fetchone()
            assert row is not None
            return {
                "active": bool(row["active"]),
                "reason": row["reason"],
                "triggered_by": row["triggered_by"],
                "triggered_at": row["triggered_at"],
                "cancelled_runs": int(row["cancelled_runs"]),
            }

    def assert_not_emergency_stopped(self) -> None:
        if self.is_emergency_stopped:
            raise HTTPException(
                status_code=423,
                detail={
                    "code": "EMERGENCY_STOP_ACTIVE",
                    "message": (
                        "Global Emergency Stop is active. Autonomous workflows and tool "
                        "execution are suspended until manually resumed."
                    ),
                },
            )

    def trigger_emergency_stop(self, *, actor: str, reason: str = "") -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            cur_runs = conn.execute(
                """
                UPDATE workflow_runs
                SET status = 'cancelled', error_message = 'Cancelled by Global Emergency Stop',
                    finished_at = ?
                WHERE status IN ('running', 'awaiting_approval');
                """,
                (now,),
            )
            cur_wf = conn.execute(
                "UPDATE workflows SET status = 'paused', updated_at = ? WHERE status = 'active';",
                (now,),
            )
            cancelled = cur_runs.rowcount
            conn.execute(
                """
                UPDATE system_control
                SET active = 1, reason = ?, triggered_by = ?, triggered_at = ?, cancelled_runs = ?
                WHERE key = 'emergency_stop';
                """,
                (reason.strip() or "Manual Emergency Stop activated", actor, now, cancelled),
            )
            self._active_workflow_ids.clear()
        state = self.get_emergency_stop_state()
        state["paused_workflows"] = cur_wf.rowcount
        return state

    def resume_from_emergency_stop(self, *, actor: str) -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE system_control
                SET active = 0, reason = ?, triggered_by = ?, triggered_at = ?
                WHERE key = 'emergency_stop';
                """,
                (f"Manually resumed by {actor}", actor, now),
            )
        return self.get_emergency_stop_state()

    # --- Workflows ---

    @staticmethod
    def _workflow_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "trigger_type": row["trigger_type"],
            "schedule_value": row["schedule_value"],
            "prompt_template": row["prompt_template"],
            "assigned_agents": json.loads(row["assigned_agents_json"] or "[]"),
            "approved_tools": json.loads(row["approved_tools_json"] or "[]"),
            "required_permissions": json.loads(row["required_permissions_json"] or "[]"),
            "approval_required": bool(row["approval_required"]),
            "max_steps": int(row["max_steps"]),
            "max_retries": int(row["max_retries"]),
            "quiet_hours_start": row["quiet_hours_start"],
            "quiet_hours_end": row["quiet_hours_end"],
            "timezone": row["timezone"],
            "status": row["status"],
            "last_run_at": row["last_run_at"],
            "next_run_at": row["next_run_at"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_workflows(self, owner_id: str = DEFAULT_OWNER_ID) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM workflows WHERE owner_id = ? ORDER BY created_at DESC;",
                (owner_id,),
            ).fetchall()
        return [self._workflow_row_to_dict(r) for r in rows]

    def create_workflow(
        self,
        *,
        owner_id: str,
        name: str,
        description: str,
        trigger_type: str,
        schedule_value: str,
        prompt_template: str,
        assigned_agents: list[str],
        approved_tools: list[str],
        required_permissions: list[str],
        approval_required: bool,
        max_steps: int,
        max_retries: int,
        quiet_hours_start: str | None,
        quiet_hours_end: str | None,
        timezone: str,
    ) -> dict[str, Any]:
        t_type = trigger_type if trigger_type in VALID_TRIGGERS else "manual"
        wid = uuid.uuid4().hex
        now = utc_now_iso()
        next_run = compute_next_run_iso(t_type, schedule_value)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workflows (
                    id, owner_id, name, description, trigger_type, schedule_value,
                    prompt_template, assigned_agents_json, approved_tools_json,
                    required_permissions_json, approval_required, max_steps, max_retries,
                    quiet_hours_start, quiet_hours_end, timezone, status, next_run_at,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?);
                """,
                (
                    wid,
                    owner_id,
                    name.strip()[:120],
                    description.strip()[:500],
                    t_type,
                    schedule_value.strip()[:40],
                    prompt_template.strip()[:2000],
                    json.dumps(assigned_agents[:6]),
                    json.dumps(approved_tools[:10]),
                    json.dumps(required_permissions[:10]),
                    int(approval_required),
                    max(1, min(max_steps, 10)),
                    max(0, min(max_retries, 3)),
                    quiet_hours_start,
                    quiet_hours_end,
                    timezone or "UTC",
                    next_run,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM workflows WHERE id = ?;", (wid,)).fetchone()
            assert row is not None
            return self._workflow_row_to_dict(row)

    def update_workflow_status(
        self, workflow_id: str, owner_id: str, status: str
    ) -> dict[str, Any] | None:
        clean_status = "paused" if status == "paused" else "active"
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "UPDATE workflows SET status = ?, updated_at = ? WHERE id = ? AND owner_id = ?;",
                (clean_status, now, workflow_id, owner_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM workflows WHERE id = ?;", (workflow_id,)).fetchone()
            return self._workflow_row_to_dict(row) if row else None

    def delete_workflow(self, workflow_id: str, owner_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM workflows WHERE id = ? AND owner_id = ?;",
                (workflow_id, owner_id),
            )
            return cur.rowcount > 0

    def cancel_workflow_runs(self, workflow_id: str, owner_id: str) -> int:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE workflow_runs
                SET status = 'cancelled', error_message = 'Cancelled by user', finished_at = ?
                WHERE workflow_id = ? AND owner_id = ?
                  AND status IN ('running', 'awaiting_approval');
                """,
                (now, workflow_id, owner_id),
            )
            self._active_workflow_ids.discard(workflow_id)
            return cur.rowcount

    def dry_run_workflow(
        self,
        *,
        name: str,
        trigger_type: str,
        schedule_value: str,
        prompt_template: str,
        assigned_agents: list[str],
        approved_tools: list[str],
        approval_required: bool,
        quiet_hours_start: str | None,
        quiet_hours_end: str | None,
        timezone: str,
    ) -> dict[str, Any]:
        """Preview planned workflow steps without modifying external state or queuing runs."""
        in_quiet = is_in_quiet_hours(quiet_hours_start, quiet_hours_end, timezone)
        quiet_state = "In quiet hours (would defer)" if in_quiet else "Clear to run"
        stop_state = "BLOCKED (Emergency Stop active)" if self.is_emergency_stopped else "Permitted"
        planned_steps = [
            f"1. Trigger check: {trigger_type} ({schedule_value or 'on-demand'})",
            f"2. Quiet-hours check ({timezone}): {quiet_state}",
            f"3. Permission & Emergency Stop check: {stop_state}",
            f"4. Agents selected: {', '.join(assigned_agents) or 'nova_auto'}",
            f"5. Approved tools: {', '.join(approved_tools) or 'read-only analysis'}",
            (
                "6. Approval checkpoint: Would pause in Approval Centre for human sign-off"
                if approval_required
                else "6. Execution: Would execute read-only/low-impact steps and log audit trail"
            ),
        ]
        return {
            "dry_run": True,
            "workflow_name": name,
            "would_be_blocked_by_emergency_stop": self.is_emergency_stopped,
            "currently_in_quiet_hours": in_quiet,
            "next_scheduled_run": compute_next_run_iso(trigger_type, schedule_value),
            "planned_steps": planned_steps,
            "external_changes_made": False,
        }

    def verify_and_trigger_webhook(
        self,
        *,
        workflow_id: str,
        owner_id: str,
        raw_body: bytes,
        signature: str,
        timestamp: str,
        nonce: str,
        secret: str | None = None,
    ) -> dict[str, Any]:
        """Validate HMAC-SHA256 signature, timestamp freshness, and single-use nonce."""
        self.assert_not_emergency_stopped()
        resolved_secret = secret or os.environ.get("NOVA_WEBHOOK_SECRET", "nova-dev-webhook-secret")
        try:
            ts_int = int(timestamp)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "WEBHOOK_TIMESTAMP_INVALID",
                    "message": "Invalid X-NOVA-Timestamp.",
                },
            ) from exc

        now_ts = int(datetime.now(UTC).timestamp())
        if abs(now_ts - ts_int) > 300:
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "WEBHOOK_TIMESTAMP_EXPIRED",
                    "message": "Webhook timestamp expired.",
                },
            )

        signing_payload = f"{timestamp}.{nonce}.".encode() + raw_body
        expected_sig = hmac.new(
            resolved_secret.encode("utf-8"), signing_payload, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected_sig, signature.strip().lower()):
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "WEBHOOK_SIGNATURE_INVALID",
                    "message": "Invalid HMAC-SHA256 webhook signature.",
                },
            )

        with self._lock, self._connect() as conn:
            seen = conn.execute(
                "SELECT nonce FROM webhook_nonces WHERE nonce = ?;", (nonce,)
            ).fetchone()
            if seen:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "WEBHOOK_REPLAY_BLOCKED",
                        "message": "Webhook replay detected: nonce was already processed.",
                    },
                )
            conn.execute(
                "INSERT INTO webhook_nonces (nonce, workflow_id, received_at) VALUES (?, ?, ?);",
                (nonce, workflow_id, utc_now_iso()),
            )

        return self.execute_workflow(
            workflow_id=workflow_id,
            owner_id=owner_id,
            trigger_source="webhook",
            respect_quiet_hours=True,
        )

    def list_workflow_runs(
        self, owner_id: str = DEFAULT_OWNER_ID, limit: int = 30
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT r.*, w.name AS workflow_name
                FROM workflow_runs r
                LEFT JOIN workflows w ON w.id = r.workflow_id
                WHERE r.owner_id = ?
                ORDER BY r.started_at DESC
                LIMIT ?;
                """,
                (owner_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def execute_workflow(
        self,
        *,
        workflow_id: str,
        owner_id: str,
        trigger_source: str = "manual",
        respect_quiet_hours: bool = True,
        bypass_approval_id: str | None = None,
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        """Run a workflow with emergency-stop, duplicate-run, quiet-hours, and approval guards."""
        self.assert_not_emergency_stopped()

        with self._lock:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT * FROM workflows WHERE id = ? AND owner_id = ?;",
                    (workflow_id, owner_id),
                ).fetchone()
                if not row:
                    raise HTTPException(
                        status_code=404,
                        detail={"code": "WORKFLOW_NOT_FOUND", "message": "Workflow not found."},
                    )
                wf = self._workflow_row_to_dict(row)

                # Duplicate execution guard (in-memory + DB)
                active_run = conn.execute(
                    "SELECT id FROM workflow_runs WHERE workflow_id = ? AND status = 'running';",
                    (workflow_id,),
                ).fetchone()
                if workflow_id in self._active_workflow_ids or active_run:
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "code": "WORKFLOW_ALREADY_RUNNING",
                            "message": (
                                "Duplicate execution prevented: workflow is already running."
                            ),
                        },
                    )

                run_id = uuid.uuid4().hex
                started_at = (now_utc or datetime.now(UTC)).isoformat()

                # Quiet hours enforcement
                if respect_quiet_hours and is_in_quiet_hours(
                    wf["quiet_hours_start"],
                    wf["quiet_hours_end"],
                    wf["timezone"],
                    now_utc=now_utc,
                ):
                    conn.execute(
                        """
                        INSERT INTO workflow_runs (
                            id, workflow_id, owner_id, trigger_source, status,
                            result_summary, started_at, finished_at
                        ) VALUES (?, ?, ?, ?, 'skipped_quiet_hours', ?, ?, ?);
                        """,
                        (
                            run_id,
                            workflow_id,
                            owner_id,
                            trigger_source,
                            (
                                f"Skipped execution during quiet hours "
                                f"({wf['quiet_hours_start']}–{wf['quiet_hours_end']} "
                                f"{wf['timezone']})."
                            ),
                            started_at,
                            started_at,
                        ),
                    )
                    run_row = conn.execute(
                        "SELECT * FROM workflow_runs WHERE id = ?;", (run_id,)
                    ).fetchone()
                    assert run_row is not None
                    return dict(run_row)

                # Approval gate if required and not already approved
                if wf["approval_required"] and not bypass_approval_id:
                    approval = self.create_approval_request(
                        owner_id=owner_id,
                        risk_tier="sensitive",
                        action="workflow.execute",
                        target=wf["name"],
                        arguments={
                            "workflow_id": workflow_id,
                            "prompt_template": wf["prompt_template"],
                            "assigned_agents": wf["assigned_agents"],
                        },
                        expected_impact=(
                            f"Executes workflow '{wf['name']}' using tools: "
                            f"{', '.join(wf['approved_tools']) or 'read-only analysis'}."
                        ),
                        agent_id="nova_auto",
                        workflow_id=workflow_id,
                    )
                    conn.execute(
                        """
                        INSERT INTO workflow_runs (
                            id, workflow_id, owner_id, trigger_source, status,
                            approval_id, result_summary, started_at, finished_at
                        ) VALUES (?, ?, ?, ?, 'awaiting_approval', ?, ?, ?, ?);
                        """,
                        (
                            run_id,
                            workflow_id,
                            owner_id,
                            trigger_source,
                            approval["id"],
                            "Paused pending human decision in NOVA Approval Centre.",
                            started_at,
                            started_at,
                        ),
                    )
                    run_row = conn.execute(
                        "SELECT * FROM workflow_runs WHERE id = ?;", (run_id,)
                    ).fetchone()
                    assert run_row is not None
                    return dict(run_row)

                self._active_workflow_ids.add(workflow_id)
                conn.execute(
                    """
                    INSERT INTO workflow_runs (
                        id, workflow_id, owner_id, trigger_source, status,
                        approval_id, started_at
                    ) VALUES (?, ?, ?, ?, 'running', ?, ?);
                    """,
                    (run_id, workflow_id, owner_id, trigger_source, bypass_approval_id, started_at),
                )

        # Execute outside DB lock
        try:
            if self.orchestrator:
                orch_res = self.orchestrator.run_workflow(
                    prompt=wf["prompt_template"],
                    owner_id=owner_id,
                    max_steps=wf["max_steps"],
                )
                summary = orch_res["result_summary"]
            else:
                summary = f"Workflow '{wf['name']}' completed within configured policy limits."
            final_status = "completed"
            err_msg = ""
        except Exception as exc:
            summary = ""
            final_status = "failed"
            err_msg = f"{type(exc).__name__}: {exc}"
        finally:
            with self._lock:
                self._active_workflow_ids.discard(workflow_id)

        finished_at = utc_now_iso()
        next_run = compute_next_run_iso(wf["trigger_type"], wf["schedule_value"])
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE workflow_runs
                SET status = ?, result_summary = ?, error_message = ?, finished_at = ?
                WHERE id = ?;
                """,
                (final_status, summary, err_msg, finished_at, run_id),
            )
            conn.execute(
                """
                UPDATE workflows
                SET last_run_at = ?, next_run_at = ?, updated_at = ?
                WHERE id = ?;
                """,
                (finished_at, next_run, finished_at, workflow_id),
            )
            run_row = conn.execute(
                "SELECT * FROM workflow_runs WHERE id = ?;", (run_id,)
            ).fetchone()
            assert run_row is not None
            return dict(run_row)

    def tick_due_workflows(self, now_utc: datetime | None = None) -> list[dict[str, Any]]:
        """Scheduler tick: execute active workflows whose next_run_at <= now."""
        if self.is_emergency_stopped:
            return []
        now = now_utc or datetime.now(UTC)
        now_iso = now.isoformat()
        with self._lock, self._connect() as conn:
            due = conn.execute(
                """
                SELECT id, owner_id FROM workflows
                WHERE status = 'active'
                  AND trigger_type IN ('interval', 'daily_time')
                  AND next_run_at IS NOT NULL
                  AND next_run_at <= ?;
                """,
                (now_iso,),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in due:
            try:
                res = self.execute_workflow(
                    workflow_id=row["id"],
                    owner_id=row["owner_id"],
                    trigger_source="scheduler",
                    respect_quiet_hours=True,
                    now_utc=now,
                )
                results.append(res)
            except HTTPException:
                continue
        return results

    # --- Approval Centre ---

    @staticmethod
    def _approval_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "risk_tier": row["risk_tier"],
            "action": row["action"],
            "target": row["target"],
            "arguments": json.loads(row["arguments_json"] or "{}"),
            "args_hash": row["args_hash"],
            "expected_impact": row["expected_impact"],
            "agent_id": row["agent_id"],
            "workflow_id": row["workflow_id"],
            "status": row["status"],
            "expires_at": row["expires_at"],
            "decided_by": row["decided_by"],
            "decided_at": row["decided_at"],
            "created_at": row["created_at"],
        }

    def create_approval_request(
        self,
        *,
        owner_id: str,
        risk_tier: str,
        action: str,
        target: str,
        arguments: dict[str, Any],
        expected_impact: str,
        agent_id: str,
        workflow_id: str | None = None,
        ttl_minutes: int = 30,
    ) -> dict[str, Any]:
        tier = risk_tier if risk_tier in VALID_RISK_TIERS else "sensitive"
        aid = uuid.uuid4().hex
        now = datetime.now(UTC)
        expires = (now + timedelta(minutes=max(1, min(ttl_minutes, 1440)))).isoformat()
        args_hash = compute_args_hash(action, target, arguments)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO approvals (
                    id, owner_id, risk_tier, action, target, arguments_json,
                    args_hash, expected_impact, agent_id, workflow_id, status,
                    expires_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?);
                """,
                (
                    aid,
                    owner_id,
                    tier,
                    action[:120],
                    target[:200],
                    json.dumps(arguments, sort_keys=True),
                    args_hash,
                    expected_impact[:500],
                    agent_id[:64],
                    workflow_id,
                    expires,
                    now.isoformat(),
                ),
            )
            row = conn.execute("SELECT * FROM approvals WHERE id = ?;", (aid,)).fetchone()
            assert row is not None
            return self._approval_row_to_dict(row)

    def list_approvals(
        self, owner_id: str = DEFAULT_OWNER_ID, status: str | None = None
    ) -> list[dict[str, Any]]:
        now_iso = utc_now_iso()
        with self._lock, self._connect() as conn:
            # Automatically expire overdue pending approvals
            conn.execute(
                """
                UPDATE approvals SET status = 'expired'
                WHERE owner_id = ? AND status = 'pending' AND expires_at < ?;
                """,
                (owner_id, now_iso),
            )
            if status:
                rows = conn.execute(
                    """
                    SELECT * FROM approvals WHERE owner_id = ? AND status = ?
                    ORDER BY created_at DESC;
                    """,
                    (owner_id, status),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM approvals WHERE owner_id = ? ORDER BY created_at DESC;",
                    (owner_id,),
                ).fetchall()
        return [self._approval_row_to_dict(r) for r in rows]

    def decide_approval(
        self,
        *,
        approval_id: str,
        owner_id: str,
        decision: str,
        actor: str,
        actor_type: str = "human",
        expected_args_hash: str | None = None,
    ) -> dict[str, Any]:
        """Record an irreversible, exact-argument-bound human approval decision."""
        if actor_type != "human" or actor.lower().startswith("nova_"):
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "AGENT_SELF_APPROVAL_BLOCKED",
                    "message": "AI agents cannot approve or reject sensitive actions.",
                },
            )

        clean_decision = "approved" if decision == "approved" else "rejected"
        now = datetime.now(UTC)

        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM approvals WHERE id = ? AND owner_id = ?;",
                (approval_id, owner_id),
            ).fetchone()
            if not row:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "APPROVAL_NOT_FOUND", "message": "Approval request not found."},
                )

            if row["status"] != "pending":
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "APPROVAL_REPLAY_BLOCKED",
                        "message": (
                            f"Approval already finalised as '{row['status']}'. "
                            "Single-use approval decisions cannot be replayed."
                        ),
                    },
                )

            if row["expires_at"] < now.isoformat():
                conn.execute(
                    "UPDATE approvals SET status = 'expired' WHERE id = ?;", (approval_id,)
                )
                raise HTTPException(
                    status_code=410,
                    detail={
                        "code": "APPROVAL_EXPIRED",
                        "message": "Approval request has expired and can no longer be approved.",
                    },
                )

            # Verify exact-argument binding
            stored_args = json.loads(row["arguments_json"] or "{}")
            recomputed = compute_args_hash(row["action"], row["target"], stored_args)
            if recomputed != row["args_hash"] or (
                expected_args_hash and expected_args_hash != row["args_hash"]
            ):
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "APPROVAL_ARGUMENT_MISMATCH",
                        "message": (
                            "Approval argument hash mismatch detected. Action arguments changed "
                            "after approval request creation."
                        ),
                    },
                )

            if clean_decision == "approved":
                self.assert_not_emergency_stopped()

            conn.execute(
                """
                UPDATE approvals
                SET status = ?, decided_by = ?, decided_at = ?
                WHERE id = ?;
                """,
                (clean_decision, actor, now.isoformat(), approval_id),
            )
            updated = conn.execute(
                "SELECT * FROM approvals WHERE id = ?;", (approval_id,)
            ).fetchone()
            assert updated is not None
            result = self._approval_row_to_dict(updated)

        # If this approval belonged to a paused workflow, execute it once now
        if clean_decision == "approved" and result["workflow_id"]:
            run = self.execute_workflow(
                workflow_id=result["workflow_id"],
                owner_id=owner_id,
                trigger_source="approval_resumed",
                respect_quiet_hours=False,
                bypass_approval_id=approval_id,
            )
            with self._lock, self._connect() as conn:
                conn.execute(
                    "UPDATE approvals SET status = 'executed' WHERE id = ?;", (approval_id,)
                )
            result["status"] = "executed"
            result["workflow_run"] = run

        return result


def parse_natural_language_workflow(description: str, timezone: str = "UTC") -> dict[str, Any]:
    """Translate a natural-language automation request into a validated workflow proposal."""
    raw = description.strip()
    low = raw.lower()
    trigger_type = "manual"
    schedule_value = ""

    time_match = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", low)
    if time_match:
        hour = int(time_match.group(1))
        minute = int(time_match.group(2) or "0")
        mer = time_match.group(3)
        if mer == "pm" and hour != 12:
            hour += 12
        elif mer == "am" and hour == 12:
            hour = 0
        trigger_type = "daily_time"
        schedule_value = f"{hour:02d}:{minute:02d}"
    elif "every" in low and "minute" in low:
        num = re.search(r"every\s+(\d+)\s+minute", low)
        trigger_type = "interval"
        schedule_value = num.group(1) if num else "30"
    elif "every" in low and "hour" in low:
        trigger_type = "interval"
        schedule_value = "60"
    elif any(k in low for k in ("when ", "if cpu", "if battery", "overdue")):
        trigger_type = "event"
        schedule_value = "condition_event"

    agents: list[str] = ["nova_auto"]
    tools: list[str] = []
    perms: list[str] = ["notify_user"]
    if any(k in low for k in ("calendar", "meeting", "email", "gmail", "inbox")):
        agents.append("nova_office")
        tools.extend(["calendar_read", "gmail_read"])
        perms.append("read_office")
    if any(k in low for k in ("task", "briefing", "remind", "agenda", "morning", "evening")):
        agents.append("nova_personal")
        tools.extend(["tasks_crud", "briefing_builder"])
        perms.append("read_tasks")
    if any(k in low for k in ("security", "log", "iso", "soc", "audit")):
        agents.append("nova_guard")
        tools.append("log_parser")
        perms.append("read_logs")
    if any(k in low for k in ("study", "flashcard", "quiz", "certification")):
        agents.append("nova_scholar")
        tools.append("flashcard_store")
    if any(k in low for k in ("cpu", "battery", "ram", "system")):
        agents.append("nova_system")
        tools.append("telemetry_read")

    approval_required = any(
        k in low for k in ("send email", "delete", "overwrite", "publish", "modify calendar")
    )
    title = raw[:64].rstrip(".") + ("..." if len(raw) > 64 else "")
    return {
        "name": title or "Custom NOVA Automation",
        "description": f"Generated from natural language: {raw[:240]}",
        "trigger_type": trigger_type,
        "schedule_value": schedule_value,
        "prompt_template": raw,
        "assigned_agents": list(dict.fromkeys(agents)),
        "approved_tools": list(dict.fromkeys(tools)) or ["briefing_builder"],
        "required_permissions": list(dict.fromkeys(perms)),
        "approval_required": approval_required,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
        "timezone": timezone,
        "requires_confirmation": True,
        "validation_note": (
            "Sensitive external action detected — human Approval Centre gate enabled automatically."
            if approval_required
            else "Validated read-only/internal workflow proposal. Review and click Save to enable."
        ),
    }
