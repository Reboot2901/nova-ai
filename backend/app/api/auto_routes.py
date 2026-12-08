"""Phase 7 API routes: NOVA Auto workflows, Approval Centre, and Global Emergency Stop."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.security.auth import AuthenticatedUser, get_current_user
from app.services.auto_engine import (
    WORKFLOW_TEMPLATES,
    AutoApprovalEngine,
    parse_natural_language_workflow,
)
from app.services.storage import NovaStorage

router = APIRouter(prefix="/api/v1", tags=["NOVA Auto & Approvals (Phase 7)"])


def get_auto_engine(request: Request) -> AutoApprovalEngine:
    return request.app.state.auto_engine


def get_storage(request: Request) -> NovaStorage:
    return request.app.state.storage


class WorkflowCreatePayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    trigger_type: Literal[
        "manual", "interval", "daily_time", "event", "webhook", "conditional"
    ] = "manual"
    schedule_value: str = Field(default="", max_length=40)
    prompt_template: str = Field(min_length=3, max_length=2000)
    assigned_agents: list[str] = Field(default_factory=lambda: ["nova_auto"])
    approved_tools: list[str] = Field(default_factory=list)
    required_permissions: list[str] = Field(default_factory=list)
    approval_required: bool = False
    max_steps: int = Field(default=5, ge=1, le=10)
    max_retries: int = Field(default=2, ge=0, le=3)
    quiet_hours_start: str | None = Field(default="22:00", max_length=10)
    quiet_hours_end: str | None = Field(default="07:00", max_length=10)
    timezone: str = Field(default="UTC", max_length=64)


class WorkflowStatusPatch(BaseModel):
    status: Literal["active", "paused"]


class WorkflowRunOptions(BaseModel):
    respect_quiet_hours: bool = True


class ApprovalCreatePayload(BaseModel):
    risk_tier: Literal["read_only", "low_impact", "sensitive"] = "sensitive"
    action: str = Field(min_length=2, max_length=120)
    target: str = Field(min_length=1, max_length=200)
    arguments: dict[str, Any] = Field(default_factory=dict)
    expected_impact: str = Field(min_length=4, max_length=500)
    agent_id: str = Field(default="nova_auto", max_length=64)
    ttl_minutes: int = Field(default=30, ge=1, le=1440)


class ApprovalDecisionPayload(BaseModel):
    approval_id: str = Field(min_length=4, max_length=64)
    decision: Literal["approved", "rejected"]
    expected_args_hash: str | None = Field(default=None, max_length=128)
    actor_type: Literal["human", "agent"] = "human"


class EmergencyStopPayload(BaseModel):
    reason: str = Field(default="Manual operator emergency stop", max_length=300)


class NaturalLanguageWorkflowPayload(BaseModel):
    description: str = Field(min_length=5, max_length=1000)
    timezone: str = Field(default="UTC", max_length=64)


# --- Workflows ---


@router.get("/workflows/templates")
async def list_workflow_templates(
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return {"items": list(WORKFLOW_TEMPLATES)}


@router.get("/workflows")
async def list_workflows(
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    items = engine.list_workflows(owner_id=user.uid)
    return {"total": len(items), "items": items}


@router.post("/workflows", status_code=201)
async def create_workflow(
    payload: WorkflowCreatePayload,
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    wf = engine.create_workflow(owner_id=user.uid, **payload.model_dump())
    storage.log_activity(
        action="auto.workflow_created",
        detail=f"Created workflow '{wf['name']}' (trigger={wf['trigger_type']})",
        agent_id="nova_auto",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return wf


@router.patch("/workflows/{workflow_id}")
async def update_workflow(
    workflow_id: str,
    payload: WorkflowStatusPatch,
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    wf = engine.update_workflow_status(workflow_id, user.uid, payload.status)
    if not wf:
        raise HTTPException(
            status_code=404, detail={"code": "WORKFLOW_NOT_FOUND", "message": "Workflow not found."}
        )
    storage.log_activity(
        action="auto.workflow_updated",
        detail=f"Set workflow '{wf['name']}' status to {wf['status']}",
        agent_id="nova_auto",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return wf


@router.delete("/workflows/{workflow_id}")
async def delete_workflow(
    workflow_id: str,
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    if not engine.delete_workflow(workflow_id, user.uid):
        raise HTTPException(
            status_code=404, detail={"code": "WORKFLOW_NOT_FOUND", "message": "Workflow not found."}
        )
    return {"deleted": True, "workflow_id": workflow_id}


@router.post("/workflows/{workflow_id}/run")
async def run_workflow_now(
    workflow_id: str,
    options: WorkflowRunOptions | None = None,
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    respect_quiet = options.respect_quiet_hours if options else False
    run = engine.execute_workflow(
        workflow_id=workflow_id,
        owner_id=user.uid,
        trigger_source="manual",
        respect_quiet_hours=respect_quiet,
    )
    storage.log_activity(
        action="auto.workflow_run",
        detail=f"Workflow {workflow_id[:8]} finished with status '{run['status']}'",
        status="info" if run["status"] == "awaiting_approval" else "success",
        agent_id="nova_auto",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return run


@router.post("/workflows/test")
async def dry_run_workflow(
    payload: WorkflowCreatePayload,
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Dry-run mode previewing planned actions without executing external modifications."""
    return engine.dry_run_workflow(
        name=payload.name,
        trigger_type=payload.trigger_type,
        schedule_value=payload.schedule_value,
        prompt_template=payload.prompt_template,
        assigned_agents=payload.assigned_agents,
        approved_tools=payload.approved_tools,
        approval_required=payload.approval_required,
        quiet_hours_start=payload.quiet_hours_start,
        quiet_hours_end=payload.quiet_hours_end,
        timezone=payload.timezone,
    )


@router.post("/workflows/from-nl")
async def natural_language_workflow(
    payload: NaturalLanguageWorkflowPayload,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Translate conversational automation description into a validated workflow proposal."""
    return parse_natural_language_workflow(payload.description, timezone=payload.timezone)


@router.post("/workflows/{workflow_id}/pause")
async def pause_workflow(
    workflow_id: str,
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    wf = engine.update_workflow_status(workflow_id, user.uid, "paused")
    if not wf:
        raise HTTPException(
            status_code=404, detail={"code": "WORKFLOW_NOT_FOUND", "message": "Workflow not found."}
        )
    return wf


@router.post("/workflows/{workflow_id}/cancel")
async def cancel_workflow(
    workflow_id: str,
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    cancelled = engine.cancel_workflow_runs(workflow_id, user.uid)
    return {"cancelled_runs": cancelled, "workflow_id": workflow_id}


@router.post("/workflows/{workflow_id}/webhook")
async def trigger_workflow_webhook(
    workflow_id: str,
    request: Request,
    x_nova_signature: str = Header(default=""),
    x_nova_timestamp: str = Header(default=""),
    x_nova_nonce: str = Header(default=""),
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    raw_body = await request.body()
    return engine.verify_and_trigger_webhook(
        workflow_id=workflow_id,
        owner_id=user.uid,
        raw_body=raw_body,
        signature=x_nova_signature,
        timestamp=x_nova_timestamp,
        nonce=x_nova_nonce,
    )


@router.get("/workflow-runs")
async def list_workflow_runs_v2(
    limit: int = Query(default=30, ge=1, le=100),
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    items = engine.list_workflow_runs(owner_id=user.uid, limit=limit)
    return {"total": len(items), "items": items}


@router.get("/workflows/runs")
async def list_workflow_runs(
    limit: int = Query(default=30, ge=1, le=100),
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    items = engine.list_workflow_runs(owner_id=user.uid, limit=limit)
    return {"total": len(items), "items": items}


# --- Approval Centre ---


@router.get("/approvals")
async def list_approvals(
    status: str | None = Query(default=None),
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    items = engine.list_approvals(owner_id=user.uid, status=status)
    pending_count = sum(1 for item in items if item["status"] == "pending")
    return {"total": len(items), "pending_count": pending_count, "items": items}


@router.post("/approvals", status_code=201)
async def create_approval(
    payload: ApprovalCreatePayload,
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    item = engine.create_approval_request(owner_id=user.uid, **payload.model_dump())
    storage.log_activity(
        action="approval.requested",
        detail=f"Queued {item['risk_tier']} approval for {item['action']} -> {item['target']}",
        status="info",
        agent_id=item["agent_id"],
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return item


@router.post("/approvals/decision")
async def decide_approval(
    payload: ApprovalDecisionPayload,
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    actor = user.email or user.uid
    result = engine.decide_approval(
        approval_id=payload.approval_id,
        owner_id=user.uid,
        decision=payload.decision,
        actor=actor,
        actor_type=payload.actor_type,
        expected_args_hash=payload.expected_args_hash,
    )
    storage.log_activity(
        action="approval.decided",
        detail=f"Approval {payload.approval_id[:8]} marked '{result['status']}' by {actor}",
        status="success" if payload.decision == "approved" else "info",
        agent_id="nova_core",
        actor=actor,
        owner_id=user.uid,
    )
    return result


# --- Global Emergency Stop ---


@router.get("/emergency-stop")
async def get_emergency_stop(
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return engine.get_emergency_stop_state()


@router.post("/emergency-stop")
async def activate_emergency_stop(
    payload: EmergencyStopPayload | None = None,
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    actor = user.email or user.uid
    reason = payload.reason if payload else "Manual operator emergency stop"
    state = engine.trigger_emergency_stop(actor=actor, reason=reason)
    storage.log_activity(
        action="security.emergency_stop_activated",
        detail=f"Global Emergency Stop activated by {actor}: {reason}",
        status="error",
        agent_id="nova_core",
        actor=actor,
        owner_id=user.uid,
    )
    return state


@router.post("/emergency-stop/resume")
async def resume_emergency_stop(
    engine: AutoApprovalEngine = Depends(get_auto_engine),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    actor = user.email or user.uid
    state = engine.resume_from_emergency_stop(actor=actor)
    storage.log_activity(
        action="security.emergency_stop_resumed",
        detail=f"Global Emergency Stop manually cleared by {actor}",
        status="success",
        agent_id="nova_core",
        actor=actor,
        owner_id=user.uid,
    )
    return state
