"""SQLite access layer for conversation history."""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent.parent / "vashist.db"


def _connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Create a connection with required pragmas."""
    path = db_path or DB_PATH
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | str | None = None) -> None:
    """Initialize the database and run migrations."""
    from cli_pkg.migrations import migrate
    conn = _connect(db_path)
    try:
        migrate(conn)
    finally:
        conn.close()


def _now_iso() -> str:
    """Return current UTC time as ISO 8601 string."""
    return datetime.now().__format__("%Y-%m-%d %H:%M:%S")


def create_conversation(
    conn: sqlite3.Connection,
    title: str,
) -> str:
    """Create a new conversation and return its UUID."""
    conv_id = str(uuid.uuid4())
    now = _now_iso()
    conn.execute(
        "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (conv_id, title, now, now),
    )
    conn.commit()
    return conv_id


def save_exchange(
    conn: sqlite3.Connection,
    conversation_id: str,
    user_content: str,
    assistant_content: str,
    persona: str | None,
    pii_masked: int,
    from_cache: int,
    latency_ms: int | None,
    references: list[dict[str, Any]],
) -> None:
    """Save a Q&A exchange (user + assistant messages + references) in one transaction."""
    now = _now_iso()
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO messages (conversation_id, role, content, pii_masked, created_at) VALUES (?, 'user', ?, ?, ?)",
        (conversation_id, user_content, pii_masked, now),
    )

    cursor.execute(
        "INSERT INTO messages (conversation_id, role, content, persona, from_cache, model, latency_ms, created_at) VALUES (?, 'assistant', ?, ?, ?, 'qwen2.5:3b', ?, ?)",
        (conversation_id, assistant_content, persona, from_cache, latency_ms, now),
    )
    assistant_msg_id = cursor.lastrowid

    for ref in references:
        cursor.execute(
            "INSERT INTO message_references (message_id, kind, location, page) VALUES (?, ?, ?, ?)",
            (assistant_msg_id, ref["kind"], ref["location"], ref.get("page")),
        )

    cursor.execute(
        "UPDATE conversations SET updated_at = ? WHERE id = ?",
        (now, conversation_id),
    )
    conn.commit()


def list_conversations(
    conn: sqlite3.Connection,
    limit: int = 50,
    offset: int = 0,
) -> list[sqlite3.Row]:
    """List non-archived conversations, most recent first."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT c.id, c.title, c.updated_at, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count FROM conversations c WHERE c.archived = 0 ORDER BY c.updated_at DESC, c.id DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )
    return cursor.fetchall()


def load_conversation(
    conn: sqlite3.Connection,
    conversation_id: str,
) -> list[sqlite3.Row] | None:
    """Load all messages for a conversation."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, role, content, persona, from_cache, model, latency_ms, pii_masked, created_at FROM messages WHERE conversation_id = ? ORDER BY id",
        (conversation_id,),
    )
    rows = cursor.fetchall()
    return rows if rows else None


def load_references(
    conn: sqlite3.Connection,
    conversation_id: str,
) -> list[sqlite3.Row]:
    """Load all references for a conversation."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT r.message_id, r.kind, r.location, r.page FROM message_references r JOIN messages m ON m.id = r.message_id WHERE m.conversation_id = ? ORDER BY r.id",
        (conversation_id,),
    )
    return cursor.fetchall()


def rename_conversation(
    conn: sqlite3.Connection,
    conversation_id: str,
    new_title: str,
) -> bool:
    """Rename a conversation. Returns True if found and updated."""
    now = _now_iso()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
        (new_title, now, conversation_id),
    )
    conn.commit()
    return cursor.rowcount > 0


def delete_conversation(
    conn: sqlite3.Connection,
    conversation_id: str,
) -> bool:
    """Delete a conversation (cascades to messages, references, FTS). Returns True if found."""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
    conn.commit()
    return cursor.rowcount > 0


def find_conversation_by_prefix(
    conn: sqlite3.Connection,
    prefix: str,
) -> list[sqlite3.Row]:
    """Find conversations whose ID starts with the given prefix."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, title FROM conversations WHERE id LIKE ? AND archived = 0",
        (prefix + "%",),
    )
    return cursor.fetchall()