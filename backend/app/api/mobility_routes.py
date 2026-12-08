"""V2.0 Mobility, Device Pairing, Cross-Device Sync, Notifications & Security Events API."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.security.auth import AuthenticatedUser, get_current_user
from app.services.mobility_sync import MobilitySyncService
from app.services.storage import NovaStorage

router = APIRouter(prefix="/api/v1", tags=["NOVA Mobility, Sync & Security (V2.0)"])


def get_mobility(request: Request) -> MobilitySyncService:
    return request.app.state.mobility


def get_storage(request: Request) -> NovaStorage:
    return request.app.state.storage


class DevicePairRequest(BaseModel):
    device_name: str = Field(min_length=2, max_length=80)
    device_type: Literal["mobile_android", "mobile_ios", "mobile_pwa", "tablet", "desktop"] = (
        "mobile_pwa"
    )
    permissions: list[str] = Field(
        default_factory=lambda: ["read_status", "chat", "tasks", "approve_actions"]
    )
    ttl_seconds: int = Field(default=300, ge=30, le=600)


class DeviceVerifyRequest(BaseModel):
    pairing_code: str = Field(min_length=4, max_length=32)
    device_name: str | None = Field(default=None, max_length=80)


class DeviceRevokeRequest(BaseModel):
    device_id: str = Field(min_length=4, max_length=64)


class SyncPushRequest(BaseModel):
    device_id: str = Field(default="primary-web", max_length=64)
    events: list[dict[str, Any]] = Field(default_factory=list, max_length=50)


class NotificationCreateRequest(BaseModel):
    category: Literal[
        "meeting", "task", "workflow", "approval", "study", "system", "security", "device"
    ] = "system"
    priority: Literal["low", "normal", "high", "critical"] = "normal"
    title: str = Field(min_length=2, max_length=120)
    body: str = Field(min_length=2, max_length=600)
    action_module: str = Field(default="command-centre", max_length=40)


# --- Connected Devices & Secure Pairing ---


@router.get("/devices")
async def list_devices(
    mobility: MobilitySyncService = Depends(get_mobility),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    items = mobility.list_devices(owner_id=user.uid)
    active = sum(1 for d in items if d["status"] == "active")
    return {"total": len(items), "active_count": active, "items": items}


@router.get("/devices/status")
async def devices_status(
    request: Request,
    mobility: MobilitySyncService = Depends(get_mobility),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    companion = request.app.state.companion
    auto_engine = request.app.state.auto_engine
    companion_online = await companion.ping()
    items = mobility.list_devices(owner_id=user.uid)
    return {
        "desktop_companion": {
            "status": "online" if companion_online else "offline",
            "disconnected_by_user": companion.is_disconnected,
            "note": (
                "Local Windows companion reachable for approved remote desktop checks."
                if companion_online
                else "Desktop companion offline; desktop-dependent actions cannot run remotely."
            ),
        },
        "emergency_stop_active": auto_engine.is_emergency_stopped,
        "paired_devices_active": sum(1 for d in items if d["status"] == "active"),
        "paired_devices_total": len(items),
    }


@router.post("/devices/pair", status_code=201)
async def create_device_pairing(
    payload: DevicePairRequest,
    mobility: MobilitySyncService = Depends(get_mobility),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    res = mobility.create_pairing_code(
        owner_id=user.uid,
        device_name=payload.device_name,
        device_type=payload.device_type,
        permissions=payload.permissions,
        ttl_seconds=payload.ttl_seconds,
    )
    storage.log_activity(
        action="security.device_pairing_created",
        detail=(
            f"Issued single-use pairing code for '{payload.device_name}' ({payload.device_type})"
        ),
        status="info",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return res


@router.post("/devices/verify", status_code=201)
async def verify_device_pairing(
    payload: DeviceVerifyRequest,
    mobility: MobilitySyncService = Depends(get_mobility),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    dev = mobility.verify_pairing_code(
        owner_id=user.uid,
        pairing_code=payload.pairing_code,
        device_name_override=payload.device_name,
    )
    storage.log_activity(
        action="security.device_paired",
        detail=f"Paired authorised device '{dev['name']}' ({dev['id']})",
        status="success",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    mobility.create_notification(
        owner_id=user.uid,
        category="device",
        priority="normal",
        title="New Device Paired",
        body=f"Device '{dev['name']}' ({dev['device_type']}) was authorised on your NOVA account.",
        action_module="connected-devices",
    )
    return dev


@router.post("/devices/revoke")
async def revoke_device(
    payload: DeviceRevokeRequest,
    mobility: MobilitySyncService = Depends(get_mobility),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    revoked = mobility.revoke_device(owner_id=user.uid, device_id=payload.device_id)
    storage.log_activity(
        action="security.device_revoked",
        detail=f"Revoked device access for '{revoked['name']}' ({revoked['id']})",
        status="info",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    mobility.create_notification(
        owner_id=user.uid,
        category="security",
        priority="high",
        title="Device Access Revoked",
        body=f"Device '{revoked['name']}' can no longer synchronise or send remote commands.",
        action_module="connected-devices",
    )
    return revoked


# --- Cross-Device Synchronisation ---


@router.get("/sync/status")
async def sync_status(
    mobility: MobilitySyncService = Depends(get_mobility),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return mobility.get_sync_status(owner_id=user.uid)


@router.post("/sync/push")
async def sync_push(
    payload: SyncPushRequest,
    mobility: MobilitySyncService = Depends(get_mobility),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return mobility.push_sync_events(
        owner_id=user.uid,
        device_id=payload.device_id,
        events=payload.events,
    )


# --- Notifications ---


@router.get("/notifications")
async def list_notifications(
    limit: int = Query(default=40, ge=1, le=100),
    mobility: MobilitySyncService = Depends(get_mobility),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    items = mobility.list_notifications(owner_id=user.uid, limit=limit)
    unread = sum(1 for n in items if not n["is_read"])
    return {"total": len(items), "unread_count": unread, "items": items}


@router.post("/notifications", status_code=201)
async def create_notification(
    payload: NotificationCreateRequest,
    mobility: MobilitySyncService = Depends(get_mobility),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return mobility.create_notification(owner_id=user.uid, **payload.model_dump())


@router.post("/notifications/{notification_id}/read")
async def read_notification(
    notification_id: str,
    mobility: MobilitySyncService = Depends(get_mobility),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    if not mobility.mark_notification_read(notification_id, user.uid):
        raise HTTPException(
            status_code=404,
            detail={"code": "NOTIFICATION_NOT_FOUND", "message": "Notification not found."},
        )
    return {"read": True, "notification_id": notification_id}


@router.delete("/notifications/{notification_id}")
async def delete_notification(
    notification_id: str,
    mobility: MobilitySyncService = Depends(get_mobility),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    if not mobility.delete_notification(notification_id, user.uid):
        raise HTTPException(
            status_code=404,
            detail={"code": "NOTIFICATION_NOT_FOUND", "message": "Notification not found."},
        )
    return {"deleted": True, "notification_id": notification_id}


# --- Security Events Feed (Section 57) ---


@router.get("/security/events")
async def list_security_events(
    limit: int = Query(default=50, ge=1, le=200),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    all_items, _ = storage.list_activity(limit=200, owner_id=user.uid)
    sec_prefixes = ("security.", "guard.", "approval.", "voice.emergency_stop")
    filtered = [
        item.model_dump()
        for item in all_items
        if item.action.startswith(sec_prefixes) or item.status in ("blocked", "error")
    ][:limit]
    return {"total": len(filtered), "items": filtered}
