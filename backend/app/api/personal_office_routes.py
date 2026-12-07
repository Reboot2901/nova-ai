"""Phase 5 NOVA Personal & NOVA Office API routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.integrations.google_workspace import (
    isolate_untrusted_email,
    list_integrations_status,
)
from app.security.auth import AuthenticatedUser, get_current_user
from app.services.personal_store import PersonalOfficeStore, parse_natural_task
from app.services.storage import NovaStorage

router = APIRouter(prefix="/api/v1", tags=["NOVA Personal & Office (Phase 5)"])


def get_personal(request: Request) -> PersonalOfficeStore:
    return request.app.state.personal


def get_storage(request: Request) -> NovaStorage:
    return request.app.state.storage


class SubtaskItem(BaseModel):
    id: str
    title: str = Field(min_length=1, max_length=120)
    done: bool = False


class CreateTaskPayload(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    category: str = Field(default="general", max_length=40)
    due_at: str | None = None
    recurrence: Literal["none", "daily", "weekdays", "weekly", "monthly"] = "none"
    subtasks: list[SubtaskItem] = Field(default_factory=list)


class UpdateTaskPayload(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    priority: Literal["low", "medium", "high", "critical"] | None = None
    category: str | None = Field(default=None, max_length=40)
    due_at: str | None = None
    recurrence: Literal["none", "daily", "weekdays", "weekly", "monthly"] | None = None
    subtasks: list[SubtaskItem] | None = None
    completed: bool | None = None


class NaturalTaskPayload(BaseModel):
    text: str = Field(min_length=2, max_length=240)
    auto_create: bool = True


class CreateReminderPayload(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    remind_at: str = Field(min_length=4, max_length=64)
    timezone: str = Field(default="UTC", max_length=64)
    notes: str = Field(default="", max_length=500)


class ReflectionPayload(BaseModel):
    date_iso: str | None = None
    wins: str = Field(default="", max_length=1500)
    blockers: str = Field(default="", max_length=1500)
    tomorrow_focus: str = Field(default="", max_length=1500)


class CalendarProposalPayload(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    start_iso: str = Field(min_length=8, max_length=64)
    end_iso: str = Field(min_length=8, max_length=64)
    attendees: list[str] = Field(default_factory=list, max_length=20)
    notes: str = Field(default="", max_length=1000)


class EmailDraftPayload(BaseModel):
    to: str = Field(min_length=3, max_length=200)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=6000)


class EmailSanitizePayload(BaseModel):
    sender: str = Field(min_length=1, max_length=200)
    subject: str = Field(default="", max_length=200)
    body: str = Field(min_length=1, max_length=10000)


@router.get("/tasks")
async def list_tasks(
    q: str | None = Query(default=None, max_length=120),
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    items = personal.list_tasks(owner_id=user.uid, q=q, status=status, priority=priority)
    return {
        "total": len(items),
        "completed_count": sum(1 for t in items if t["completed"]),
        "overdue_count": sum(1 for t in items if t["is_overdue"]),
        "items": items,
    }


@router.post("/tasks", status_code=201)
async def create_task(
    payload: CreateTaskPayload,
    personal: PersonalOfficeStore = Depends(get_personal),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    task = personal.create_task(
        owner_id=user.uid,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        category=payload.category,
        due_at=payload.due_at,
        recurrence=payload.recurrence,
        subtasks=[s.model_dump() for s in payload.subtasks],
    )
    storage.log_activity(
        action="task.created",
        detail=f"Created task '{task['title']}' ({task['priority']})",
        agent_id="nova_personal",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return task


@router.post("/tasks/parse", status_code=201)
async def parse_and_create_task(
    payload: NaturalTaskPayload,
    personal: PersonalOfficeStore = Depends(get_personal),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    parsed = parse_natural_task(payload.text)
    if not payload.auto_create:
        return {"parsed": parsed, "task": None}
    task = personal.create_task(owner_id=user.uid, **parsed)
    storage.log_activity(
        action="task.created_nl",
        detail=f"Parsed natural-language task '{task['title']}'",
        agent_id="nova_personal",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return {"parsed": parsed, "task": task}


@router.patch("/tasks/{task_id}")
async def update_task(
    task_id: str,
    payload: UpdateTaskPayload,
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    patch = payload.model_dump(exclude_unset=True)
    if "subtasks" in patch and patch["subtasks"] is not None:
        patch["subtasks"] = [
            s.model_dump() if hasattr(s, "model_dump") else s for s in patch["subtasks"]
        ]
    updated = personal.update_task(task_id, user.uid, patch)
    if not updated:
        raise HTTPException(
            status_code=404, detail={"code": "TASK_NOT_FOUND", "message": "Task not found."}
        )
    return updated


@router.delete("/tasks/{task_id}")
async def delete_task(
    task_id: str,
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    if not personal.delete_task(task_id, user.uid):
        raise HTTPException(
            status_code=404, detail={"code": "TASK_NOT_FOUND", "message": "Task not found."}
        )
    return {"deleted": True, "task_id": task_id}


@router.get("/reminders")
async def list_reminders(
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    items = personal.list_reminders(owner_id=user.uid)
    return {"total": len(items), "items": items}


@router.post("/reminders", status_code=201)
async def create_reminder(
    payload: CreateReminderPayload,
    personal: PersonalOfficeStore = Depends(get_personal),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    rem = personal.create_reminder(
        owner_id=user.uid,
        title=payload.title,
        remind_at=payload.remind_at,
        timezone=payload.timezone,
        notes=payload.notes,
    )
    storage.log_activity(
        action="reminder.created",
        detail=f"Scheduled reminder '{rem['title']}' at {rem['remind_at']}",
        agent_id="nova_personal",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return rem


@router.patch("/reminders/{reminder_id}")
async def update_reminder(
    reminder_id: str,
    status: Literal["pending", "completed", "dismissed"] = Query(...),
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    updated = personal.update_reminder_status(reminder_id, user.uid, status)
    if not updated:
        raise HTTPException(
            status_code=404, detail={"code": "REMINDER_NOT_FOUND", "message": "Reminder not found."}
        )
    return updated


@router.delete("/reminders/{reminder_id}")
async def delete_reminder(
    reminder_id: str,
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    if not personal.delete_reminder(reminder_id, user.uid):
        raise HTTPException(
            status_code=404, detail={"code": "REMINDER_NOT_FOUND", "message": "Reminder not found."}
        )
    return {"deleted": True, "reminder_id": reminder_id}


@router.get("/my-day/briefing")
async def my_day_briefing(
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    today_iso = datetime.now(UTC).date().isoformat()
    tasks = personal.list_tasks(owner_id=user.uid)
    active_tasks = [t for t in tasks if not t["completed"]]
    completed_tasks = [t for t in tasks if t["completed"]]
    overdue_tasks = [t for t in active_tasks if t["is_overdue"]]
    reminders = [r for r in personal.list_reminders(owner_id=user.uid) if r["status"] == "pending"]
    proposals = personal.list_proposals(owner_id=user.uid, kind="calendar_event")
    reflection = personal.get_reflection(user.uid, today_iso)

    completion_rate = round((len(completed_tasks) / len(tasks)) * 100, 1) if tasks else 0.0
    return {
        "date_iso": today_iso,
        "summary": {
            "active_tasks": len(active_tasks),
            "completed_tasks": len(completed_tasks),
            "overdue_tasks": len(overdue_tasks),
            "pending_reminders": len(reminders),
            "completion_rate_percent": completion_rate,
            "calendar_proposals": len(proposals),
        },
        "priority_tasks": active_tasks[:6],
        "pending_reminders": reminders[:6],
        "calendar_proposals": proposals[:5],
        "reflection": reflection,
    }


@router.put("/my-day/reflection")
async def save_reflection(
    payload: ReflectionPayload,
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    date_iso = payload.date_iso or datetime.now(UTC).date().isoformat()
    return personal.save_reflection(
        user.uid, date_iso, payload.wins, payload.blockers, payload.tomorrow_focus
    )


@router.get("/integrations")
async def get_integrations(
    request: Request,
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    companion_ok = await request.app.state.companion.ping()
    items = list_integrations_status(
        ai_configured=request.app.state.gemini.is_configured,
        firebase_configured=request.app.state.auth.is_firebase_ready,
        companion_connected=companion_ok,
        revoked_providers=personal.get_revoked_providers(user.uid),
    )
    return {"items": items}


@router.post("/integrations/{provider_id}/disconnect")
async def disconnect_integration(
    provider_id: str,
    personal: PersonalOfficeStore = Depends(get_personal),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    personal.mark_integration_revoked(user.uid, provider_id)
    storage.log_activity(
        action="integration.revoked",
        detail=f"Revoked/disconnected integration '{provider_id}'",
        status="info",
        agent_id="nova_office",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return {"revoked": True, "provider": provider_id}


@router.get("/office/calendar")
async def office_calendar(
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    proposals = personal.list_proposals(owner_id=user.uid, kind="calendar_event")
    return {
        "oauth_connected": False,
        "external_events": [],
        "proposals": proposals,
        "note": (
            "External Google Calendar events appear only after configuring GOOGLE_OAUTH_CLIENT_ID "
            "and authorising OAuth. Local event proposals require explicit approval."
        ),
    }


@router.post("/office/calendar/propose", status_code=201)
async def propose_calendar_event(
    payload: CalendarProposalPayload,
    personal: PersonalOfficeStore = Depends(get_personal),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    # Detect simple time overlap against existing approved/pending proposals
    existing = personal.list_proposals(owner_id=user.uid, kind="calendar_event")
    conflicts = [
        p["title"]
        for p in existing
        if p["status"] != "rejected"
        and p["payload"].get("start_iso", "") < payload.end_iso
        and payload.start_iso < p["payload"].get("end_iso", "")
    ]
    proposal = personal.create_proposal(
        owner_id=user.uid,
        kind="calendar_event",
        title=payload.title,
        payload={**payload.model_dump(), "conflicts": conflicts},
    )
    storage.log_activity(
        action="office.calendar_proposed",
        detail=f"Prepared calendar proposal '{payload.title}' (awaiting approval)",
        agent_id="nova_office",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return proposal


@router.post("/office/proposals/{proposal_id}/decision")
async def decide_office_proposal(
    proposal_id: str,
    decision: Literal["approved", "rejected"] = Query(...),
    personal: PersonalOfficeStore = Depends(get_personal),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    updated = personal.update_proposal_status(proposal_id, user.uid, decision)
    if not updated:
        raise HTTPException(
            status_code=404, detail={"code": "PROPOSAL_NOT_FOUND", "message": "Proposal not found."}
        )
    storage.log_activity(
        action=f"office.proposal_{decision}",
        detail=f"User marked {updated['kind']} '{updated['title']}' as {decision}",
        agent_id="nova_office",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return updated


@router.get("/office/email")
async def office_email(
    personal: PersonalOfficeStore = Depends(get_personal),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    drafts = personal.list_proposals(owner_id=user.uid, kind="email_draft")
    return {
        "oauth_connected": False,
        "unread_messages": [],
        "drafts": drafts,
        "note": (
            "External Gmail messages require GOOGLE_OAUTH_CLIENT_ID authorisation. "
            "Drafts are saved locally and never sent without explicit approval."
        ),
    }


@router.post("/office/email/draft", status_code=201)
async def create_email_draft(
    payload: EmailDraftPayload,
    personal: PersonalOfficeStore = Depends(get_personal),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    draft = personal.create_proposal(
        owner_id=user.uid,
        kind="email_draft",
        title=f"To {payload.to}: {payload.subject}",
        payload=payload.model_dump(),
    )
    storage.log_activity(
        action="office.email_drafted",
        detail=f"Saved approval-gated email draft '{payload.subject}'",
        agent_id="nova_office",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return draft


@router.post("/office/email/sanitize")
async def sanitize_email_content(
    payload: EmailSanitizePayload,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return isolate_untrusted_email(payload.subject, payload.sender, payload.body)
