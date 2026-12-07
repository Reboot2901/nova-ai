"""Sandboxed file intelligence confined strictly to approved user directories."""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from pathlib import Path

from fastapi import HTTPException

MAX_SCAN_ENTRIES = 1500
MAX_READ_BYTES = 32_768


def get_approved_roots() -> list[Path]:
    raw = os.environ.get("NOVA_COMPANION_ALLOWED_DIRS", "").strip()
    if raw:
        roots = [Path(p.strip()).resolve() for p in raw.split(";") if p.strip()]
    else:
        home = Path.home()
        candidates = [
            home / "Documents",
            home / "OneDrive" / "Documents",
            home / "Downloads",
            home / "Desktop",
        ]
        roots = [p.resolve() for p in candidates if p.exists()]
    return roots


def resolve_safe_path(target: str, approved_roots: list[Path] | None = None) -> Path:
    """Validate and resolve a path, blocking any traversal outside approved directories."""
    roots = approved_roots if approved_roots is not None else get_approved_roots()
    if not target or not target.strip():
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_PATH", "message": "Path is required."},
        )

    try:
        resolved = Path(target).expanduser().resolve()
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_PATH", "message": "Malformed path."},
        ) from exc

    for root in roots:
        try:
            resolved.relative_to(root)
            return resolved
        except ValueError:
            continue

    raise HTTPException(
        status_code=403,
        detail={
            "code": "PATH_OUTSIDE_SANDBOX",
            "message": (
                "Access denied: path is outside NOVA's approved directories. "
                "Path traversal and system directories are blocked."
            ),
        },
    )


def list_directory(path_str: str, approved_roots: list[Path] | None = None) -> dict:
    resolved = resolve_safe_path(path_str, approved_roots)
    if not resolved.exists() or not resolved.is_dir():
        raise HTTPException(
            status_code=404,
            detail={"code": "FOLDER_NOT_FOUND", "message": "Approved directory not found."},
        )

    entries: list[dict] = []
    for item in sorted(resolved.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:200]:
        try:
            stat = item.stat()
            entries.append(
                {
                    "name": item.name,
                    "path": str(item),
                    "is_dir": item.is_dir(),
                    "size_bytes": 0 if item.is_dir() else int(stat.st_size),
                    "modified_ts": stat.st_mtime,
                }
            )
        except OSError:
            continue
    return {"path": str(resolved), "count": len(entries), "entries": entries}


def search_files(
    query: str,
    root_path: str | None = None,
    limit: int = 50,
    approved_roots: list[Path] | None = None,
) -> dict:
    needle = query.strip().lower()
    if len(needle) < 2:
        raise HTTPException(
            status_code=400,
            detail={"code": "QUERY_TOO_SHORT", "message": "Search query must be at least 2 chars."},
        )

    roots = (
        [resolve_safe_path(root_path, approved_roots)]
        if root_path
        else (approved_roots if approved_roots is not None else get_approved_roots())
    )
    matches: list[dict] = []
    scanned = 0

    for root in roots:
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            # Skip heavy VCS / dependency folders
            dirnames[:] = [
                d
                for d in dirnames
                if d not in (".git", "node_modules", ".venv", "__pycache__", "dist")
            ]
            for name in filenames + dirnames:
                scanned += 1
                if needle in name.lower():
                    full = Path(dirpath) / name
                    try:
                        stat = full.stat()
                        matches.append(
                            {
                                "name": name,
                                "path": str(full),
                                "is_dir": full.is_dir(),
                                "size_bytes": 0 if full.is_dir() else int(stat.st_size),
                            }
                        )
                    except OSError:
                        pass
                if len(matches) >= limit or scanned >= MAX_SCAN_ENTRIES:
                    break
            if len(matches) >= limit or scanned >= MAX_SCAN_ENTRIES:
                break

    return {"query": query, "scanned": scanned, "matches": matches}


def create_approved_folder(
    parent_path: str, folder_name: str, approved_roots: list[Path] | None = None
) -> dict:
    clean_name = folder_name.strip().replace("/", "").replace("\\", "")
    if not clean_name or clean_name in (".", ".."):
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_FOLDER_NAME", "message": "Invalid folder name."},
        )
    parent = resolve_safe_path(parent_path, approved_roots)
    target = resolve_safe_path(str(parent / clean_name), approved_roots)
    target.mkdir(parents=False, exist_ok=True)
    return {"created": True, "path": str(target)}


def detect_duplicate_files(
    folder_path: str, approved_roots: list[Path] | None = None
) -> dict:
    root = resolve_safe_path(folder_path, approved_roots)
    if not root.is_dir():
        raise HTTPException(
            status_code=404,
            detail={"code": "FOLDER_NOT_FOUND", "message": "Approved directory not found."},
        )

    by_size: dict[int, list[Path]] = defaultdict(list)
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames if d not in (".git", "node_modules", ".venv", "__pycache__")
        ]
        for fname in filenames:
            scanned += 1
            fp = Path(dirpath) / fname
            try:
                sz = fp.stat().st_size
                if 0 < sz <= 50 * 1024 * 1024:
                    by_size[sz].append(fp)
            except OSError:
                continue
            if scanned >= MAX_SCAN_ENTRIES:
                break
        if scanned >= MAX_SCAN_ENTRIES:
            break

    duplicates: list[dict] = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[str]] = defaultdict(list)
        for p in paths:
            try:
                h = hashlib.sha256()
                with p.open("rb") as fh:
                    for chunk in iter(lambda: fh.read(65536), b""):
                        h.update(chunk)
                by_hash[h.hexdigest()].append(str(p))
            except OSError:
                continue
        for digest, group in by_hash.items():
            if len(group) >= 2:
                duplicates.append({"sha256": digest[:16], "size_bytes": size, "files": group})

    return {"folder": str(root), "scanned_files": scanned, "duplicate_groups": duplicates[:30]}
