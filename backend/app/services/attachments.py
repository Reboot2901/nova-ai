"""Phase 1 safe file attachment validator and plain-text preview extractor.

Full binary document intelligence (PDF, DOCX, XLSX chunking & RAG) is scheduled
for Phase 6 (NOVA Docs) and is explicitly labelled when such files are attached.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.models.schemas import AttachmentContext

MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_EXTRACTED_CHARS = 24_000

TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".json",
    ".csv",
    ".tsv",
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".html",
    ".css",
    ".yaml",
    ".yml",
    ".toml",
    ".xml",
    ".sql",
    ".log",
    ".ini",
    ".env.example",
}

PHASE_6_BINARY_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".xlsx",
    ".xls",
    ".pptx",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
}
ALLOWED_EXTENSIONS = TEXT_EXTENSIONS | PHASE_6_BINARY_EXTENSIONS


def sanitize_filename(raw_name: str | None) -> str:
    """Strip path segments and unsafe characters from uploaded filenames."""
    base = Path(raw_name or "attachment.txt").name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip(" .")
    return cleaned[:140] or "attachment.txt"


async def process_attachment(upload: UploadFile) -> AttachmentContext:
    """Validate an uploaded attachment and extract safe text context in Phase 1."""
    filename = sanitize_filename(upload.filename)
    ext = Path(filename).suffix.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "UNSUPPORTED_FILE_TYPE",
                "message": (
                    f"File type '{ext or 'unknown'}' is not permitted in Phase 1. "
                    "Supported text/code types: .txt, .md, .json, .csv, .py, .ts, .js, "
                    ".yaml, .log. Binary document types (.pdf, .docx, .xlsx) are accepted "
                    "as metadata previews pending Phase 6 NOVA Docs."
                ),
            },
        )

    raw_bytes = await upload.read(MAX_ATTACHMENT_BYTES + 1)
    size_bytes = len(raw_bytes)
    if size_bytes > MAX_ATTACHMENT_BYTES:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "ATTACHMENT_TOO_LARGE",
                "message": "Attachment exceeds the 5 MB Phase 1 limit.",
            },
        )

    mime_type = upload.content_type or "application/octet-stream"

    if ext in PHASE_6_BINARY_EXTENSIONS:
        return AttachmentContext(
            filename=filename,
            mime_type=mime_type,
            size_bytes=size_bytes,
            extracted_text=None,
            truncated=False,
            processing_status="phase_6_pending",
            note=(
                "Full binary document extraction, chunking, and RAG indexing for "
                f"{ext.upper()} files will be activated in Phase 6 (NOVA Docs). "
                "Only filename and metadata are attached in Phase 1."
            ),
        )

    decoded = raw_bytes.decode("utf-8", errors="replace").replace("\x00", "")
    truncated = len(decoded) > MAX_EXTRACTED_CHARS
    extracted = decoded[:MAX_EXTRACTED_CHARS]

    return AttachmentContext(
        filename=filename,
        mime_type=mime_type if mime_type != "application/octet-stream" else "text/plain",
        size_bytes=size_bytes,
        extracted_text=extracted,
        truncated=truncated,
        processing_status="ready",
        note=(
            "Text preview truncated to 24,000 characters for Phase 1 context."
            if truncated
            else "Plain-text context extracted for NOVA Core."
        ),
    )
