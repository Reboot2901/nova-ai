"""User-scoped persistence repository for NOVA AI (Phases 1–3).

Every record is strictly scoped by `owner_id` (Firebase UID in authenticated mode,
or `local_operator` in single-user local dev mode). Existing Phase 1–2 SQLite
databases are migrated safely in place without losing conversations.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.models.schemas import (
    ActivityLogItem,
    AttachmentContext,
    ConversationDetail,
    ConversationSummary,
    MemoryCategory,
    MemoryRecord,
    MessageRecord,
    UserPreferences,
)

DEFAULT_OWNER_ID = "local_operator"


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class NovaStorage:
    """Thread-safe owner-scoped SQLite repository for NOVA AI."""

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

    def _table_columns(self, conn: sqlite3.Connection, table: str) -> set[str]:
        rows = conn.execute(f"PRAGMA table_info({table});").fetchall()
        return {str(r["name"]) for r in rows}

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL DEFAULT 'local_operator',
                    title TEXT NOT NULL,
                    model TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    model TEXT,
                    attachments_json TEXT NOT NULL DEFAULT '[]',
                    token_usage_json TEXT,
                    latency_ms INTEGER,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_messages_conversation_created
                    ON messages(conversation_id, created_at);

                CREATE TABLE IF NOT EXISTS user_preferences (
                    owner_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL DEFAULT 'local_operator',
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    status TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_activity_timestamp
                    ON activity_logs(timestamp DESC);

                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL,
                    source TEXT NOT NULL,
                    source_conversation_id TEXT,
                    confidence REAL NOT NULL DEFAULT 1.0,
                    embedding_model TEXT NOT NULL,
                    embedding_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    expires_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_memories_owner_updated
                    ON memories(owner_id, updated_at DESC);
                """
            )

            # Safe non-breaking migration for existing Phase 1–2 SQLite databases
            if "owner_id" not in self._table_columns(conn, "conversations"):
                conn.execute(
                    "ALTER TABLE conversations ADD COLUMN owner_id TEXT NOT NULL "
                    "DEFAULT 'local_operator';"
                )
            if "owner_id" not in self._table_columns(conn, "activity_logs"):
                conn.execute(
                    "ALTER TABLE activity_logs ADD COLUMN owner_id TEXT NOT NULL "
                    "DEFAULT 'local_operator';"
                )

            # Migrate legacy single-row `preferences` table if present
            legacy_exists = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='preferences';"
            ).fetchone()
            if legacy_exists:
                existing_new = conn.execute(
                    "SELECT COUNT(*) FROM user_preferences WHERE owner_id = ?;",
                    (DEFAULT_OWNER_ID,),
                ).fetchone()[0]
                if existing_new == 0:
                    legacy_row = conn.execute(
                        "SELECT payload_json, updated_at FROM preferences WHERE id = 1;"
                    ).fetchone()
                    if legacy_row:
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO user_preferences
                                (owner_id, payload_json, updated_at)
                            VALUES (?, ?, ?);
                            """,
                            (
                                DEFAULT_OWNER_ID,
                                legacy_row["payload_json"],
                                legacy_row["updated_at"],
                            ),
                        )

    def ping(self) -> bool:
        try:
            with self._lock, self._connect() as conn:
                conn.execute("SELECT 1;").fetchone()
            return True
        except sqlite3.Error:
            return False

    # --- Preferences ---

    def get_preferences(
        self,
        default_model: str | None = None,
        owner_id: str = DEFAULT_OWNER_ID,
    ) -> UserPreferences:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM user_preferences WHERE owner_id = ?;",
                (owner_id,),
            ).fetchone()
            if not row:
                return UserPreferences(preferred_model=default_model or "gemini-3.8-flash")
            try:
                return UserPreferences.model_validate_json(row["payload_json"])
            except Exception:
                return UserPreferences(preferred_model=default_model or "gemini-3.8-flash")

    def save_preferences(
        self,
        prefs: UserPreferences,
        owner_id: str = DEFAULT_OWNER_ID,
    ) -> UserPreferences:
        now = utc_now_iso()
        payload = prefs.model_dump_json()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_preferences (owner_id, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(owner_id) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at;
                """,
                (owner_id, payload, now),
            )
        return prefs

    # --- Conversations ---

    def create_conversation(
        self,
        title: str,
        model: str,
        owner_id: str = DEFAULT_OWNER_ID,
    ) -> ConversationSummary:
        conv_id = uuid.uuid4().hex
        now = utc_now_iso()
        clean_title = title.strip()[:120] or "New Conversation"
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO conversations (id, owner_id, title, model, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (conv_id, owner_id, clean_title, model, now, now),
            )
        return ConversationSummary(
            id=conv_id,
            title=clean_title,
            model=model,
            message_count=0,
            last_message_preview=None,
            created_at=now,
            updated_at=now,
        )

    def list_conversations(
        self,
        query: str | None = None,
        limit: int = 50,
        owner_id: str = DEFAULT_OWNER_ID,
    ) -> list[ConversationSummary]:
        with self._lock, self._connect() as conn:
            if query and query.strip():
                like = f"%{query.strip()}%"
                rows = conn.execute(
                    """
                    SELECT DISTINCT c.id, c.title, c.model, c.created_at, c.updated_at,
                        (SELECT COUNT(*) FROM messages m
                         WHERE m.conversation_id = c.id) AS msg_count,
                        (SELECT content FROM messages m2 WHERE m2.conversation_id = c.id
                         ORDER BY m2.created_at DESC LIMIT 1) AS last_msg
                    FROM conversations c
                    LEFT JOIN messages m ON m.conversation_id = c.id
                    WHERE c.owner_id = ? AND (c.title LIKE ? OR m.content LIKE ?)
                    ORDER BY c.updated_at DESC
                    LIMIT ?;
                    """,
                    (owner_id, like, like, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT c.id, c.title, c.model, c.created_at, c.updated_at,
                        (SELECT COUNT(*) FROM messages m
                         WHERE m.conversation_id = c.id) AS msg_count,
                        (SELECT content FROM messages m2 WHERE m2.conversation_id = c.id
                         ORDER BY m2.created_at DESC LIMIT 1) AS last_msg
                    FROM conversations c
                    WHERE c.owner_id = ?
                    ORDER BY c.updated_at DESC
                    LIMIT ?;
                    """,
                    (owner_id, limit),
                ).fetchall()

        results: list[ConversationSummary] = []
        for row in rows:
            preview = None
            if row["last_msg"]:
                preview = " ".join(str(row["last_msg"]).split())[:110]
            results.append(
                ConversationSummary(
                    id=row["id"],
                    title=row["title"],
                    model=row["model"],
                    message_count=int(row["msg_count"] or 0),
                    last_message_preview=preview,
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                )
            )
        return results

    def get_conversation(
        self,
        conversation_id: str,
        owner_id: str = DEFAULT_OWNER_ID,
    ) -> ConversationDetail | None:
        with self._lock, self._connect() as conn:
            conv = conn.execute(
                """
                SELECT id, title, model, created_at, updated_at
                FROM conversations
                WHERE id = ? AND owner_id = ?;
                """,
                (conversation_id, owner_id),
            ).fetchone()
            if not conv:
                return None

            msg_rows = conn.execute(
                """
                SELECT id, conversation_id, role, content, model, attachments_json,
                       token_usage_json, latency_ms, error, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at ASC, rowid ASC;
                """,
                (conversation_id,),
            ).fetchall()

        messages = [self._row_to_message(r) for r in msg_rows]
        return ConversationDetail(
            id=conv["id"],
            title=conv["title"],
            model=conv["model"],
            created_at=conv["created_at"],
            updated_at=conv["updated_at"],
            messages=messages,
        )

    def update_conversation(
        self,
        conversation_id: str,
        *,
        title: str | None = None,
        model: str | None = None,
        owner_id: str = DEFAULT_OWNER_ID,
    ) -> ConversationSummary | None:
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id, title, model, created_at, updated_at
                FROM conversations
                WHERE id = ? AND owner_id = ?;
                """,
                (conversation_id, owner_id),
            ).fetchone()
            if not existing:
                return None

            new_title = title.strip()[:120] if title is not None else existing["title"]
            new_model = model if model is not None else existing["model"]
            now = utc_now_iso()
            conn.execute(
                """
                UPDATE conversations
                SET title = ?, model = ?, updated_at = ?
                WHERE id = ? AND owner_id = ?;
                """,
                (new_title, new_model, now, conversation_id, owner_id),
            )
            msg_count = conn.execute(
                "SELECT COUNT(*) FROM messages WHERE conversation_id = ?;",
                (conversation_id,),
            ).fetchone()[0]
            last_row = conn.execute(
                """
                SELECT content FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC LIMIT 1;
                """,
                (conversation_id,),
            ).fetchone()

        preview = " ".join(str(last_row["content"]).split())[:110] if last_row else None
        return ConversationSummary(
            id=conversation_id,
            title=new_title,
            model=new_model,
            message_count=int(msg_count),
            last_message_preview=preview,
            created_at=existing["created_at"],
            updated_at=now,
        )

    def delete_conversation(
        self,
        conversation_id: str,
        owner_id: str = DEFAULT_OWNER_ID,
    ) -> bool:
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM conversations WHERE id = ? AND owner_id = ?;",
                (conversation_id, owner_id),
            )
            return cursor.rowcount > 0

    def delete_all_conversations(self, owner_id: str = DEFAULT_OWNER_ID) -> int:
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM conversations WHERE owner_id = ?;",
                (owner_id,),
            )
            return int(cursor.rowcount)

    def add_message(
        self,
        *,
        conversation_id: str,
        role: str,
        content: str,
        model: str | None = None,
        attachments: list[AttachmentContext] | None = None,
        token_usage: dict[str, int] | None = None,
        latency_ms: int | None = None,
        error: str | None = None,
    ) -> MessageRecord:
        msg_id = uuid.uuid4().hex
        now = utc_now_iso()
        attachments_payload = [a.model_dump() for a in (attachments or [])]
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, role, content, model,
                    attachments_json, token_usage_json, latency_ms, error, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    msg_id,
                    conversation_id,
                    role,
                    content,
                    model,
                    json.dumps(attachments_payload),
                    json.dumps(token_usage) if token_usage else None,
                    latency_ms,
                    error,
                    now,
                ),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?;",
                (now, conversation_id),
            )
        return MessageRecord(
            id=msg_id,
            conversation_id=conversation_id,
            role=role,  # type: ignore[arg-type]
            content=content,
            model=model,
            attachments=attachments or [],
            token_usage=token_usage,
            latency_ms=latency_ms,
            error=error,
            created_at=now,
        )

    def delete_message(
        self,
        conversation_id: str,
        message_id: str,
        owner_id: str = DEFAULT_OWNER_ID,
    ) -> bool:
        with self._lock, self._connect() as conn:
            owner_check = conn.execute(
                "SELECT 1 FROM conversations WHERE id = ? AND owner_id = ?;",
                (conversation_id, owner_id),
            ).fetchone()
            if not owner_check:
                return False
            cursor = conn.execute(
                "DELETE FROM messages WHERE id = ? AND conversation_id = ?;",
                (message_id, conversation_id),
            )
            if cursor.rowcount > 0:
                conn.execute(
                    "UPDATE conversations SET updated_at = ? WHERE id = ?;",
                    (utc_now_iso(), conversation_id),
                )
                return True
            return False

    def delete_last_assistant_message(
        self,
        conversation_id: str,
        owner_id: str = DEFAULT_OWNER_ID,
    ) -> bool:
        with self._lock, self._connect() as conn:
            owner_check = conn.execute(
                "SELECT 1 FROM conversations WHERE id = ? AND owner_id = ?;",
                (conversation_id, owner_id),
            ).fetchone()
            if not owner_check:
                return False
            last_msg = conn.execute(
                """
                SELECT id, role FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC, rowid DESC
                LIMIT 1;
                """,
                (conversation_id,),
            ).fetchone()
            if not last_msg or last_msg["role"] != "assistant":
                return False
            conn.execute("DELETE FROM messages WHERE id = ?;", (last_msg["id"],))
            return True

    def _row_to_message(self, row: sqlite3.Row) -> MessageRecord:
        raw_attachments = json.loads(row["attachments_json"] or "[]")
        attachments = [AttachmentContext.model_validate(item) for item in raw_attachments]
        token_usage = json.loads(row["token_usage_json"]) if row["token_usage_json"] else None
        return MessageRecord(
            id=row["id"],
            conversation_id=row["conversation_id"],
            role=row["role"],
            content=row["content"],
            model=row["model"],
            attachments=attachments,
            token_usage=token_usage,
            latency_ms=row["latency_ms"],
            error=row["error"],
            created_at=row["created_at"],
        )

    # --- NOVA Memory (Phase 3) ---

    def create_memory(
        self,
        *,
        owner_id: str,
        content: str,
        category: MemoryCategory,
        source: str,
        source_conversation_id: str | None,
        confidence: float,
        embedding_model: str,
        embedding: list[float],
        expires_at: str | None,
    ) -> MemoryRecord:
        mem_id = uuid.uuid4().hex
        now = utc_now_iso()
        clean_content = content.strip()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO memories (
                    id, owner_id, content, category, source, source_conversation_id,
                    confidence, embedding_model, embedding_json, created_at, updated_at, expires_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    mem_id,
                    owner_id,
                    clean_content,
                    category,
                    source,
                    source_conversation_id,
                    confidence,
                    embedding_model,
                    json.dumps(embedding),
                    now,
                    now,
                    expires_at,
                ),
            )
        return MemoryRecord(
            id=mem_id,
            owner_id=owner_id,
            content=clean_content,
            category=category,
            source=source,
            source_conversation_id=source_conversation_id,
            confidence=confidence,
            embedding_model=embedding_model,
            created_at=now,
            updated_at=now,
            expires_at=expires_at,
        )

    def _row_to_memory(self, row: sqlite3.Row) -> tuple[MemoryRecord, list[float]]:
        rec = MemoryRecord(
            id=row["id"],
            owner_id=row["owner_id"],
            content=row["content"],
            category=row["category"],
            source=row["source"],
            source_conversation_id=row["source_conversation_id"],
            confidence=float(row["confidence"]),
            embedding_model=row["embedding_model"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            expires_at=row["expires_at"],
        )
        vec = [float(x) for x in json.loads(row["embedding_json"] or "[]")]
        return rec, vec

    def list_memories_with_vectors(
        self,
        *,
        owner_id: str = DEFAULT_OWNER_ID,
        category: str | None = None,
    ) -> list[tuple[MemoryRecord, list[float]]]:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            # Automatically purge expired memories so deleted/expired entries never resurface
            conn.execute(
                """
                DELETE FROM memories
                WHERE owner_id = ? AND expires_at IS NOT NULL AND expires_at <= ?;
                """,
                (owner_id, now),
            )
            if category:
                rows = conn.execute(
                    """
                    SELECT * FROM memories
                    WHERE owner_id = ? AND category = ?
                    ORDER BY updated_at DESC;
                    """,
                    (owner_id, category),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM memories
                    WHERE owner_id = ?
                    ORDER BY updated_at DESC;
                    """,
                    (owner_id,),
                ).fetchall()
        return [self._row_to_memory(r) for r in rows]

    def get_memory(
        self, memory_id: str, owner_id: str = DEFAULT_OWNER_ID
    ) -> tuple[MemoryRecord, list[float]] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM memories WHERE id = ? AND owner_id = ?;",
                (memory_id, owner_id),
            ).fetchone()
            if not row:
                return None
            return self._row_to_memory(row)

    def update_memory(
        self,
        memory_id: str,
        *,
        owner_id: str,
        content: str | None = None,
        category: MemoryCategory | None = None,
        confidence: float | None = None,
        embedding_model: str | None = None,
        embedding: list[float] | None = None,
    ) -> MemoryRecord | None:
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM memories WHERE id = ? AND owner_id = ?;",
                (memory_id, owner_id),
            ).fetchone()
            if not existing:
                return None

            new_content = content.strip() if content is not None else existing["content"]
            new_category = category if category is not None else existing["category"]
            new_conf = confidence if confidence is not None else float(existing["confidence"])
            new_emb_model = embedding_model or existing["embedding_model"]
            new_emb_json = (
                json.dumps(embedding) if embedding is not None else existing["embedding_json"]
            )
            now = utc_now_iso()

            conn.execute(
                """
                UPDATE memories
                SET content = ?, category = ?, confidence = ?,
                    embedding_model = ?, embedding_json = ?, updated_at = ?
                WHERE id = ? AND owner_id = ?;
                """,
                (
                    new_content,
                    new_category,
                    new_conf,
                    new_emb_model,
                    new_emb_json,
                    now,
                    memory_id,
                    owner_id,
                ),
            )
            updated = conn.execute(
                "SELECT * FROM memories WHERE id = ? AND owner_id = ?;",
                (memory_id, owner_id),
            ).fetchone()
            assert updated is not None
            return self._row_to_memory(updated)[0]

    def delete_memory(self, memory_id: str, owner_id: str = DEFAULT_OWNER_ID) -> bool:
        """Hard-delete memory record and its stored embedding vector simultaneously."""
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM memories WHERE id = ? AND owner_id = ?;",
                (memory_id, owner_id),
            )
            return cursor.rowcount > 0

    def delete_all_memories(self, owner_id: str = DEFAULT_OWNER_ID) -> int:
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM memories WHERE owner_id = ?;",
                (owner_id,),
            )
            return int(cursor.rowcount)

    def count_memories(self, owner_id: str = DEFAULT_OWNER_ID) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM memories WHERE owner_id = ?;",
                (owner_id,),
            ).fetchone()
            return int(row[0] if row else 0)

    # --- Activity Audit Logs ---

    def log_activity(
        self,
        *,
        action: str,
        detail: str,
        status: str = "success",
        agent_id: str = "nova_core",
        actor: str = "local_user",
        owner_id: str = DEFAULT_OWNER_ID,
        metadata: dict | None = None,
    ) -> ActivityLogItem:
        entry = ActivityLogItem(
            id=uuid.uuid4().hex,
            timestamp=utc_now_iso(),
            actor=actor,
            agent_id=agent_id,
            action=action,
            status=status,  # type: ignore[arg-type]
            detail=detail,
            metadata=metadata or {},
        )
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO activity_logs (
                    id, owner_id, timestamp, actor, agent_id, action, status, detail, metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    entry.id,
                    owner_id,
                    entry.timestamp,
                    entry.actor,
                    entry.agent_id,
                    entry.action,
                    entry.status,
                    entry.detail,
                    json.dumps(entry.metadata),
                ),
            )
        return entry

    def list_activity(
        self, limit: int = 50, owner_id: str = DEFAULT_OWNER_ID
    ) -> tuple[list[ActivityLogItem], int]:
        with self._lock, self._connect() as conn:
            total = int(
                conn.execute(
                    "SELECT COUNT(*) FROM activity_logs WHERE owner_id = ?;",
                    (owner_id,),
                ).fetchone()[0]
            )
            rows = conn.execute(
                """
                SELECT id, timestamp, actor, agent_id, action, status, detail, metadata_json
                FROM activity_logs
                WHERE owner_id = ?
                ORDER BY timestamp DESC, rowid DESC
                LIMIT ?;
                """,
                (owner_id, limit),
            ).fetchall()
        items = [
            ActivityLogItem(
                id=r["id"],
                timestamp=r["timestamp"],
                actor=r["actor"],
                agent_id=r["agent_id"],
                action=r["action"],
                status=r["status"],
                detail=r["detail"],
                metadata=json.loads(r["metadata_json"] or "{}"),
            )
            for r in rows
        ]
        return items, total
