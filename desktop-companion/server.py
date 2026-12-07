"""NOVA AI Windows Desktop Companion — loopback-only FastAPI microservice (Phase 4)."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi import Depends, FastAPI
from pydantic import BaseModel, Field

COMPANION_DIR = Path(__file__).resolve().parent
if str(COMPANION_DIR) not in sys.path:
    sys.path.insert(0, str(COMPANION_DIR))

from monitoring.telemetry import collect_system_telemetry  # noqa: E402
from security.auth import verify_companion_request  # noqa: E402
from tools.app_launcher import launch_allowlisted_app, list_allowlisted_apps  # noqa: E402
from tools.diagnostics import run_safe_diagnostics  # noqa: E402
from tools.file_intel import (  # noqa: E402
    create_approved_folder,
    detect_duplicate_files,
    get_approved_roots,
    list_directory,
    search_files,
)

app = FastAPI(
    title="NOVA Desktop Companion (Loopback Only)",
    version="1.0.0-phase4",
)


class AppLaunchRequest(BaseModel):
    app_id: str = Field(min_length=1, max_length=40)
    dry_run: bool = False


class PathRequest(BaseModel):
    path: str = Field(min_length=1, max_length=500)


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=120)
    root_path: str | None = Field(default=None, max_length=500)
    limit: int = Field(default=40, ge=1, le=100)


class FolderCreateRequest(BaseModel):
    parent_path: str = Field(min_length=1, max_length=500)
    folder_name: str = Field(min_length=1, max_length=120)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "NOVA Desktop Companion", "loopback_only": True}


@app.get("/telemetry", dependencies=[Depends(verify_companion_request)])
async def telemetry() -> dict:
    return collect_system_telemetry()


@app.get("/apps", dependencies=[Depends(verify_companion_request)])
async def apps() -> dict:
    return {"apps": list_allowlisted_apps()}


@app.post("/apps/launch", dependencies=[Depends(verify_companion_request)])
async def launch_app(payload: AppLaunchRequest) -> dict:
    return launch_allowlisted_app(payload.app_id, dry_run=payload.dry_run)


@app.get("/files/roots", dependencies=[Depends(verify_companion_request)])
async def file_roots() -> dict:
    return {"roots": [str(r) for r in get_approved_roots()]}


@app.post("/files/list", dependencies=[Depends(verify_companion_request)])
async def files_list(payload: PathRequest) -> dict:
    return list_directory(payload.path)


@app.post("/files/search", dependencies=[Depends(verify_companion_request)])
async def files_search(payload: SearchRequest) -> dict:
    return search_files(payload.query, root_path=payload.root_path, limit=payload.limit)


@app.post("/files/folder", dependencies=[Depends(verify_companion_request)])
async def files_create_folder(payload: FolderCreateRequest) -> dict:
    return create_approved_folder(payload.parent_path, payload.folder_name)


@app.post("/files/duplicates", dependencies=[Depends(verify_companion_request)])
async def files_duplicates(payload: PathRequest) -> dict:
    return detect_duplicate_files(payload.path)


@app.get("/diagnostics", dependencies=[Depends(verify_companion_request)])
async def diagnostics() -> dict:
    return run_safe_diagnostics()
