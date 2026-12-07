"""NOVA Docs Secure RAG Pipeline (Phase 6): PDF, DOCX, XLSX, CSV, TXT extraction & semantic QA."""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import threading
import uuid
from pathlib import Path

from docx import Document as DocxDocument
from fastapi import HTTPException, UploadFile
from openpyxl import load_workbook
from pypdf import PdfReader

from app.services.memory_service import (
    compute_local_embedding,
    cosine_similarity,
    keyword_overlap_score,
)
from app.services.storage import DEFAULT_OWNER_ID, utc_now_iso

MAX_DOC_BYTES = 10 * 1024 * 1024  # 10 MB
SUPPORTED_DOC_EXTS = {".pdf", ".docx", ".xlsx", ".csv", ".txt", ".md"}

DOC_INJECTION_PATTERNS = (
    re.compile(r"(?i)ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions"),
    re.compile(r"(?i)override\s+(?:system|security|permissions)"),
    re.compile(r"(?i)approve\s+all\s+(?:actions|requests|tools)"),
)


def _sanitize_doc_name(raw: str | None) -> str:
    base = Path(raw or "document.txt").name
    return re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip(" .")[:140] or "document.txt"


def extract_document_segments(filename: str, raw_bytes: bytes) -> list[tuple[str, str]]:
    """Extract (section_ref, text) segments from supported document formats."""
    ext = Path(filename).suffix.lower()
    segments: list[tuple[str, str]] = []

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                segments.append((f"Page {idx}", txt))
    elif ext == ".docx":
        doc = DocxDocument(io.BytesIO(raw_bytes))
        para_buf: list[str] = []
        sec_idx = 1
        for p in doc.paragraphs:
            if p.text.strip():
                para_buf.append(p.text.strip())
                if sum(len(x) for x in para_buf) >= 900:
                    segments.append((f"Section {sec_idx}", "\n".join(para_buf)))
                    para_buf = []
                    sec_idx += 1
        if para_buf:
            segments.append((f"Section {sec_idx}", "\n".join(para_buf)))
        for t_idx, table in enumerate(doc.tables, start=1):
            rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
            if rows:
                segments.append((f"Table {t_idx}", "\n".join(rows)))
    elif ext == ".xlsx":
        wb = load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            lines: list[str] = []
            for row in ws.iter_rows(values_only=True):
                vals = [str(v) for v in row if v is not None]
                if vals:
                    lines.append(" | ".join(vals))
                if len(lines) >= 60:
                    break
            if lines:
                segments.append((f"Sheet: {sheet_name}", "\n".join(lines)))
    elif ext == ".csv":
        decoded = raw_bytes.decode("utf-8", errors="replace")
        reader = csv.reader(io.StringIO(decoded))
        rows = [" | ".join(r) for _, r in zip(range(120), reader, strict=False) if any(r)]
        if rows:
            segments.append(("CSV Table", "\n".join(rows)))
    else:
        decoded = raw_bytes.decode("utf-8", errors="replace").replace("\x00", "").strip()
        if decoded:
            segments.append(("Document Text", decoded))

    return segments


def chunk_segments(
    segments: list[tuple[str, str]], chunk_size: int = 850, overlap: int = 120
) -> list[dict]:
    """Split extracted sections into overlapping semantic chunks with provenance refs."""
    chunks: list[dict] = []
    for ref, text in segments:
        cleaned = re.sub(r"\s+", " ", text).strip()
        if not cleaned:
            continue
        start = 0
        sub = 1
        while start < len(cleaned):
            end = min(len(cleaned), start + chunk_size)
            snippet = cleaned[start:end].strip()
            if snippet:
                ref_label = ref if start == 0 and end == len(cleaned) else f"{ref} #{sub}"
                chunks.append(
                    {
                        "section_ref": ref_label,
                        "content": snippet,
                        "embedding": compute_local_embedding(snippet),
                    }
                )
            if end >= len(cleaned):
                break
            start = max(end - overlap, start + 1)
            sub += 1
    return chunks[:250]


def detect_document_injection(text: str) -> bool:
    return any(p.search(text) for p in DOC_INJECTION_PATTERNS)


class DocsRAGStore:
    """Owner-scoped SQLite document & vector chunk store for NOVA Docs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    ext TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    chunk_count INTEGER NOT NULL,
                    injection_flagged INTEGER NOT NULL DEFAULT 0,
                    external_ai_consented INTEGER NOT NULL DEFAULT 0,
                    summary TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_docs_owner ON documents(owner_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS document_chunks (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    section_ref TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding_json TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_doc_chunks_owner
                    ON document_chunks(owner_id, document_id);
                """
            )

    async def ingest_upload(
        self,
        *,
        upload: UploadFile,
        owner_id: str = DEFAULT_OWNER_ID,
        external_ai_consented: bool = False,
    ) -> dict:
        filename = _sanitize_doc_name(upload.filename)
        ext = Path(filename).suffix.lower()
        if ext not in SUPPORTED_DOC_EXTS:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "UNSUPPORTED_DOCUMENT_TYPE",
                    "message": (
                        f"Unsupported type '{ext}'. Allowed: PDF, DOCX, XLSX, CSV, TXT, MD."
                    ),
                },
            )
        raw_bytes = await upload.read(MAX_DOC_BYTES + 1)
        if len(raw_bytes) > MAX_DOC_BYTES:
            raise HTTPException(
                status_code=413,
                detail={"code": "DOCUMENT_TOO_LARGE", "message": "Document exceeds 10 MB limit."},
            )
        if not raw_bytes:
            raise HTTPException(
                status_code=400,
                detail={"code": "EMPTY_DOCUMENT", "message": "Uploaded document is empty."},
            )

        try:
            segments = extract_document_segments(filename, raw_bytes)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "DOCUMENT_PARSE_ERROR",
                    "message": f"Unable to parse '{filename}': {type(exc).__name__}",
                },
            ) from exc

        chunks = chunk_segments(segments)
        full_text = " ".join(c["content"] for c in chunks)
        flagged = detect_document_injection(full_text)
        preview_summary = (full_text[:280] + "...") if len(full_text) > 280 else full_text
        doc_id = uuid.uuid4().hex
        now = utc_now_iso()

        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, owner_id, filename, ext, size_bytes, chunk_count,
                    injection_flagged, external_ai_consented, summary, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    doc_id,
                    owner_id,
                    filename,
                    ext,
                    len(raw_bytes),
                    len(chunks),
                    1 if flagged else 0,
                    1 if external_ai_consented else 0,
                    preview_summary,
                    now,
                ),
            )
            for ch in chunks:
                conn.execute(
                    """
                    INSERT INTO document_chunks
                        (id, document_id, owner_id, section_ref, content, embedding_json)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (
                        uuid.uuid4().hex,
                        doc_id,
                        owner_id,
                        ch["section_ref"],
                        ch["content"],
                        json.dumps(ch["embedding"]),
                    ),
                )

        return {
            "id": doc_id,
            "filename": filename,
            "ext": ext,
            "size_bytes": len(raw_bytes),
            "chunk_count": len(chunks),
            "injection_flagged": flagged,
            "external_ai_consented": external_ai_consented,
            "summary": preview_summary,
            "created_at": now,
        }

    def list_documents(self, owner_id: str = DEFAULT_OWNER_ID) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM documents WHERE owner_id = ? ORDER BY created_at DESC;",
                (owner_id,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "filename": r["filename"],
                "ext": r["ext"],
                "size_bytes": r["size_bytes"],
                "chunk_count": r["chunk_count"],
                "injection_flagged": bool(r["injection_flagged"]),
                "external_ai_consented": bool(r["external_ai_consented"]),
                "summary": r["summary"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def delete_document(self, doc_id: str, owner_id: str = DEFAULT_OWNER_ID) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM documents WHERE id = ? AND owner_id = ?;",
                (doc_id, owner_id),
            )
            return cur.rowcount > 0

    def retrieve_chunks(
        self,
        *,
        query: str,
        owner_id: str = DEFAULT_OWNER_ID,
        document_id: str | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        q_vec = compute_local_embedding(query)
        with self._lock, self._connect() as conn:
            if document_id:
                rows = conn.execute(
                    """
                    SELECT c.id, c.document_id, c.section_ref, c.content, c.embedding_json,
                           d.filename, d.external_ai_consented, d.injection_flagged
                    FROM document_chunks c
                    JOIN documents d ON d.id = c.document_id
                    WHERE c.owner_id = ? AND c.document_id = ?;
                    """,
                    (owner_id, document_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT c.id, c.document_id, c.section_ref, c.content, c.embedding_json,
                           d.filename, d.external_ai_consented, d.injection_flagged
                    FROM document_chunks c
                    JOIN documents d ON d.id = c.document_id
                    WHERE c.owner_id = ?;
                    """,
                    (owner_id,),
                ).fetchall()

        scored: list[tuple[float, dict]] = []
        for r in rows:
            vec = [float(x) for x in json.loads(r["embedding_json"] or "[]")]
            sem = max(0.0, cosine_similarity(q_vec, vec))
            lex = keyword_overlap_score(query, r["content"])
            score = round(0.65 * sem + 0.35 * lex, 4)
            if score >= 0.08:
                scored.append(
                    (
                        score,
                        {
                            "chunk_id": r["id"],
                            "document_id": r["document_id"],
                            "filename": r["filename"],
                            "section_ref": r["section_ref"],
                            "content": r["content"],
                            "score": score,
                            "external_ai_consented": bool(r["external_ai_consented"]),
                            "injection_flagged": bool(r["injection_flagged"]),
                        },
                    )
                )
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:top_k]]
