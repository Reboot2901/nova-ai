"""Authenticated loopback client bridging NOVA Backend to Windows Desktop Companion (Phase 4)."""

from __future__ import annotations

from urllib.parse import urlparse

import httpx
from fastapi import HTTPException

from app.core.config import Settings

DEFAULT_COMPANION_TOKEN = "nova-local-companion-dev-token"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class SystemCompanionService:
    """Proxies authorised system monitoring and allowlisted actions to loopback companion."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._disconnected = False

    @property
    def base_url(self) -> str:
        url = (self.settings.nova_companion_url or "http://127.0.0.1:8765").rstrip("/")
        parsed = urlparse(url)
        if parsed.hostname not in LOOPBACK_HOSTS:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "COMPANION_NON_LOOPBACK_BLOCKED",
                    "message": "NOVA Desktop Companion URL must target a loopback interface.",
                },
            )
        return url

    @property
    def token(self) -> str:
        return (self.settings.nova_companion_token or DEFAULT_COMPANION_TOKEN).strip()

    @property
    def is_disconnected(self) -> bool:
        return self._disconnected

    def disconnect(self) -> None:
        self._disconnected = True

    def connect(self) -> None:
        self._disconnected = False

    def _headers(self) -> dict[str, str]:
        return {"X-Nova-Companion-Token": self.token, "Accept": "application/json"}

    async def ping(self) -> bool:
        if self._disconnected:
            return False
        try:
            async with httpx.AsyncClient(timeout=1.5, trust_env=False) as client:
                res = await client.get(f"{self.base_url}/health")
                return res.status_code == 200
        except Exception:
            return False

    async def _request(self, method: str, path: str, json_body: dict | None = None) -> dict:
        if self._disconnected:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "COMPANION_DISCONNECTED",
                    "message": (
                        "Desktop companion is disconnected by user. Reconnect in System Monitor."
                    ),
                },
            )
        try:
            async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
                res = await client.request(
                    method,
                    f"{self.base_url}{path}",
                    headers=self._headers(),
                    json=json_body,
                )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "COMPANION_OFFLINE",
                    "message": (
                        "NOVA Windows Desktop Companion is offline. Start it via "
                        "`scripts/start-companion.ps1` (http://127.0.0.1:8765)."
                    ),
                },
            ) from exc

        if res.status_code >= 400:
            try:
                detail = res.json().get("detail")
            except Exception:
                detail = {"code": f"COMPANION_HTTP_{res.status_code}", "message": res.text[:200]}
            raise HTTPException(status_code=res.status_code, detail=detail)
        return res.json()

    async def get_status(self) -> dict:
        if self._disconnected:
            return {
                "connected": False,
                "disconnected_by_user": True,
                "companion_url": self.base_url,
                "telemetry": None,
                "allowlisted_apps": [],
                "approved_roots": [],
            }
        try:
            telemetry = await self._request("GET", "/telemetry")
            apps = await self._request("GET", "/apps")
            roots = await self._request("GET", "/files/roots")
            return {
                "connected": True,
                "disconnected_by_user": False,
                "companion_url": self.base_url,
                "telemetry": telemetry,
                "allowlisted_apps": apps.get("apps", []),
                "approved_roots": roots.get("roots", []),
            }
        except HTTPException as exc:
            if exc.status_code == 503:
                return {
                    "connected": False,
                    "disconnected_by_user": False,
                    "companion_url": self.base_url,
                    "telemetry": None,
                    "allowlisted_apps": [],
                    "approved_roots": [],
                }
            raise

    async def launch_app(self, app_id: str, dry_run: bool = False) -> dict:
        return await self._request("POST", "/apps/launch", {"app_id": app_id, "dry_run": dry_run})

    async def list_files(self, path: str) -> dict:
        return await self._request("POST", "/files/list", {"path": path})

    async def search_files(self, query: str, root_path: str | None = None) -> dict:
        return await self._request(
            "POST", "/files/search", {"query": query, "root_path": root_path}
        )

    async def create_folder(self, parent_path: str, folder_name: str) -> dict:
        return await self._request(
            "POST", "/files/folder", {"parent_path": parent_path, "folder_name": folder_name}
        )

    async def detect_duplicates(self, path: str) -> dict:
        return await self._request("POST", "/files/duplicates", {"path": path})

    async def run_diagnostics(self) -> dict:
        return await self._request("GET", "/diagnostics")
