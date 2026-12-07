"""Strict allowlisted Windows application launcher (zero arbitrary shell execution)."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass

from fastapi import HTTPException


@dataclass(frozen=True)
class AllowedApp:
    id: str
    label: str
    description: str
    candidates: tuple[tuple[str, ...], ...]


ALLOWLISTED_APPS: dict[str, AllowedApp] = {
    "vscode": AllowedApp(
        id="vscode",
        label="Visual Studio Code",
        description="Code editor",
        candidates=(
            ("code",),
            (
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
            ),
        ),
    ),
    "calculator": AllowedApp(
        id="calculator",
        label="Calculator",
        description="Windows Calculator",
        candidates=(("calc.exe",),),
    ),
    "notepad": AllowedApp(
        id="notepad",
        label="Notepad",
        description="Windows text editor",
        candidates=(("notepad.exe",),),
    ),
    "explorer": AllowedApp(
        id="explorer",
        label="File Explorer",
        description="Windows File Explorer",
        candidates=(("explorer.exe",),),
    ),
    "browser": AllowedApp(
        id="browser",
        label="Web Browser",
        description="Microsoft Edge or Google Chrome",
        candidates=(
            (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",),
            (r"C:\Program Files\Google\Chrome\Application\chrome.exe",),
        ),
    ),
    "settings": AllowedApp(
        id="settings",
        label="Windows Settings",
        description="System Settings",
        candidates=(("explorer.exe", "ms-settings:"),),
    ),
    "spotify": AllowedApp(
        id="spotify",
        label="Spotify",
        description="Music player",
        candidates=((os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe"),),),
    ),
}


def list_allowlisted_apps() -> list[dict]:
    return [
        {"id": app.id, "label": app.label, "description": app.description}
        for app in ALLOWLISTED_APPS.values()
    ]


def launch_allowlisted_app(app_id: str, *, dry_run: bool = False) -> dict:
    """Launch only a strictly allowlisted application without shell=True."""
    key = app_id.strip().lower()
    entry = ALLOWLISTED_APPS.get(key)
    if not entry:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "APP_NOT_ALLOWLISTED",
                "message": (
                    f"Application '{app_id}' is not in NOVA's allowlist. "
                    f"Allowed apps: {', '.join(sorted(ALLOWLISTED_APPS.keys()))}."
                ),
            },
        )

    resolved_cmd: list[str] | None = None
    for candidate in entry.candidates:
        exe = candidate[0]
        if os.path.isabs(exe) and os.path.exists(exe):
            resolved_cmd = list(candidate)
            break
        found = shutil.which(exe)
        if found:
            resolved_cmd = [found, *candidate[1:]]
            break

    if not resolved_cmd:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "APP_NOT_INSTALLED",
                "message": f"Allowlisted app '{entry.label}' was not found on this Windows device.",
            },
        )

    if dry_run:
        return {"launched": False, "dry_run": True, "app_id": entry.id, "label": entry.label}

    try:
        subprocess.Popen(
            resolved_cmd,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "APP_LAUNCH_FAILED",
                "message": f"Failed to launch {entry.label}: {type(exc).__name__}",
            },
        ) from exc

    return {"launched": True, "app_id": entry.id, "label": entry.label}
