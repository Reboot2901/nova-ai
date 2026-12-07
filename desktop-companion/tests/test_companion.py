"""Automated tests for NOVA Desktop Companion (Phase 4)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

COMPANION_DIR = Path(__file__).resolve().parents[1]
if str(COMPANION_DIR) not in sys.path:
    sys.path.insert(0, str(COMPANION_DIR))

from security.auth import DEFAULT_LOCAL_TOKEN  # noqa: E402
from server import app  # noqa: E402

AUTH_HEADERS = {"X-Nova-Companion-Token": DEFAULT_LOCAL_TOKEN}


def test_companion_rejects_unauthenticated_requests() -> None:
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/telemetry").status_code == 401
        bad = client.get("/telemetry", headers={"X-Nova-Companion-Token": "wrong"})
        assert bad.status_code == 401


def test_companion_real_telemetry_and_diagnostics() -> None:
    with TestClient(app) as client:
        res = client.get("/telemetry", headers=AUTH_HEADERS)
        assert res.status_code == 200
        body = res.json()
        assert 0.0 <= body["cpu"]["percent"] <= 100.0
        assert body["memory"]["total_gb"] > 0
        assert len(body["disks"]) >= 1
        assert body["uptime_seconds"] >= 0

        diag = client.get("/diagnostics", headers=AUTH_HEADERS)
        assert diag.status_code == 200
        assert len(diag.json()["findings"]) >= 1


def test_companion_app_allowlist_blocks_unauthorised_commands() -> None:
    with TestClient(app) as client:
        blocked = client.post(
            "/apps/launch",
            json={"app_id": "powershell.exe -c whoami", "dry_run": True},
            headers=AUTH_HEADERS,
        )
        assert blocked.status_code == 403
        assert blocked.json()["detail"]["code"] == "APP_NOT_ALLOWLISTED"

        ok = client.post(
            "/apps/launch",
            json={"app_id": "notepad", "dry_run": True},
            headers=AUTH_HEADERS,
        )
        assert ok.status_code == 200
        assert ok.json()["app_id"] == "notepad"


def test_companion_file_sandbox_blocks_traversal_and_finds_duplicates(tmp_path: Path) -> None:
    old_env = os.environ.get("NOVA_COMPANION_ALLOWED_DIRS")
    os.environ["NOVA_COMPANION_ALLOWED_DIRS"] = str(tmp_path)
    try:
        (tmp_path / "a.txt").write_text("identical-payload-content", encoding="utf-8")
        (tmp_path / "b.txt").write_text("identical-payload-content", encoding="utf-8")

        with TestClient(app) as client:
            # Traversal outside sandbox rejected
            traversal = client.post(
                "/files/list",
                json={"path": str(tmp_path / ".." / "..")},
                headers=AUTH_HEADERS,
            )
            assert traversal.status_code == 403
            assert traversal.json()["detail"]["code"] == "PATH_OUTSIDE_SANDBOX"

            # Valid list + duplicate detection works
            listed = client.post("/files/list", json={"path": str(tmp_path)}, headers=AUTH_HEADERS)
            assert listed.status_code == 200
            assert listed.json()["count"] == 2

            dups = client.post(
                "/files/duplicates", json={"path": str(tmp_path)}, headers=AUTH_HEADERS
            )
            assert dups.status_code == 200
            assert len(dups.json()["duplicate_groups"]) == 1

            created = client.post(
                "/files/folder",
                json={"parent_path": str(tmp_path), "folder_name": "organized"},
                headers=AUTH_HEADERS,
            )
            assert created.status_code == 200
            assert (tmp_path / "organized").is_dir()
    finally:
        if old_env is None:
            os.environ.pop("NOVA_COMPANION_ALLOWED_DIRS", None)
        else:
            os.environ["NOVA_COMPANION_ALLOWED_DIRS"] = old_env
