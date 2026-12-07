"""Phase 4 NOVA System API routes (/api/v1/system/*) proxying to loopback Windows companion."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.security.auth import AuthenticatedUser, get_current_user
from app.services.storage import NovaStorage
from app.services.system_companion import SystemCompanionService

router = APIRouter(prefix="/api/v1/system", tags=["NOVA System (Phase 4)"])


def get_companion(request: Request) -> SystemCompanionService:
    return request.app.state.companion


def get_storage(request: Request) -> NovaStorage:
    return request.app.state.storage


class LaunchAppPayload(BaseModel):
    app_id: str = Field(min_length=1, max_length=40)
    dry_run: bool = False


class FilePathPayload(BaseModel):
    path: str = Field(min_length=1, max_length=500)


class FileSearchPayload(BaseModel):
    query: str = Field(min_length=2, max_length=120)
    root_path: str | None = Field(default=None, max_length=500)


class CreateFolderPayload(BaseModel):
    parent_path: str = Field(min_length=1, max_length=500)
    folder_name: str = Field(min_length=1, max_length=120)


@router.get("/status")
async def system_status(
    companion: SystemCompanionService = Depends(get_companion),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return await companion.get_status()


@router.post("/companion/disconnect")
async def disconnect_companion(
    companion: SystemCompanionService = Depends(get_companion),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    companion.disconnect()
    storage.log_activity(
        action="system.companion_disconnected",
        detail="User disconnected NOVA Desktop Companion",
        status="info",
        agent_id="nova_system",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return {"connected": False, "disconnected_by_user": True}


@router.post("/companion/connect")
async def connect_companion(
    companion: SystemCompanionService = Depends(get_companion),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    companion.connect()
    reachable = await companion.ping()
    storage.log_activity(
        action="system.companion_reconnected",
        detail=f"Reconnected NOVA Desktop Companion (reachable={reachable})",
        status="success" if reachable else "info",
        agent_id="nova_system",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return {"connected": reachable, "disconnected_by_user": False}


@router.post("/apps/launch")
async def launch_app(
    payload: LaunchAppPayload,
    request: Request,
    companion: SystemCompanionService = Depends(get_companion),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    auto_engine = getattr(request.app.state, "auto_engine", None)
    if auto_engine:
        auto_engine.assert_not_emergency_stopped()
    result = await companion.launch_app(payload.app_id, dry_run=payload.dry_run)
    storage.log_activity(
        action="system.app_launched",
        detail=f"Launched allowlisted app '{payload.app_id}' (dry_run={payload.dry_run})",
        status="success",
        agent_id="nova_system",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"app_id": payload.app_id, "dry_run": payload.dry_run},
    )
    return result


@router.post("/files/list")
async def list_files(
    payload: FilePathPayload,
    companion: SystemCompanionService = Depends(get_companion),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return await companion.list_files(payload.path)


@router.post("/files/search")
async def search_files(
    payload: FileSearchPayload,
    companion: SystemCompanionService = Depends(get_companion),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    res = await companion.search_files(payload.query, root_path=payload.root_path)
    matches = res.get("matches", [])
    storage.log_activity(
        action="system.files_searched",
        detail=f"Searched approved folders for '{payload.query}' ({len(matches)} matches)",
        agent_id="nova_system",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return res


@router.post("/files/folder")
async def create_folder(
    payload: CreateFolderPayload,
    companion: SystemCompanionService = Depends(get_companion),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    res = await companion.create_folder(payload.parent_path, payload.folder_name)
    storage.log_activity(
        action="system.folder_created",
        detail=f"Created folder '{payload.folder_name}' inside approved root",
        agent_id="nova_system",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return res


@router.post("/files/duplicates")
async def detect_duplicates(
    payload: FilePathPayload,
    companion: SystemCompanionService = Depends(get_companion),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return await companion.detect_duplicates(payload.path)


@router.get("/diagnostics")
async def diagnostics(
    companion: SystemCompanionService = Depends(get_companion),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    res = await companion.run_diagnostics()
    storage.log_activity(
        action="system.diagnostics_run",
        detail=f"Ran safe Windows diagnostics ({len(res.get('findings', []))} findings)",
        agent_id="nova_system",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return res
