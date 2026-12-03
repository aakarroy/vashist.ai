"""SQLite access layer for conversation history and per-chat source scope."""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent.parent / "vashist.db"


def _connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Create a connection with foreign keys and WAL mode enabled."""
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | str | None = None) -> int:
    """Initialize the database, run migrations, and backfill v1->v2 sources."""
    from cli_pkg.migrations import migrate
    from cli_pkg.registry import load_registry

    conn = _connect(db_path)
    try:
        prev = migrate(conn)
        if prev == 1:
            backfill_conversation_sources(conn, [s["path"] for s in load_registry() if s.get("path")])
        return prev
    finally:
        conn.close()


def _now_iso() -> str:
    """Return current UTC time as an ISO 8601 string."""
    return datetime.now(timezone.utc).isoformat()


def backfill_conversation_sources(conn: sqlite3.Connection, sources: list[str]) -> None:
    """Idempotently attach *sources* to every existing conversation."""
    if not sources:
        return
    now = _now_iso()
    for src in sources:
        conn.execute(
            "INSERT OR IGNORE INTO conversation_sources (conversation_id, source, added_at) "
            "SELECT id, ?, ? FROM conversations",
            (src, now),
        )
    conn.commit()


def create_conversation(conn: sqlite3.Connection, title: str) -> str:
    """Create a new conversation and return its UUID."""
    conv_id, now = str(uuid.uuid4()), _now_iso()
    conn.execute("INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)", (conv_id, title, now, now))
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
    now, cur = _now_iso(), conn.cursor()
    cur.execute(
        "INSERT INTO messages (conversation_id, role, content, pii_masked, created_at) VALUES (?, 'user', ?, ?, ?)",
        (conversation_id, user_content, pii_masked, now),
    )
    cur.execute(
        "INSERT INTO messages (conversation_id, role, content, persona, from_cache, model, latency_ms, created_at) "
        "VALUES (?, 'assistant', ?, ?, ?, 'qwen2.5:3b', ?, ?)",
        (conversation_id, assistant_content, persona, from_cache, latency_ms, now),
    )
    msg_id = cur.lastrowid
    for ref in references:
        cur.execute(
            "INSERT INTO message_references (message_id, kind, location, page) VALUES (?, ?, ?, ?)",
            (msg_id, ref["kind"], ref["location"], ref.get("page")),
        )
    cur.execute("UPDATE conversations SET title = ? WHERE id = ? AND title = 'New chat'", (user_content[:60], conversation_id))
    cur.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
    conn.commit()


def list_conversations(conn: sqlite3.Connection, limit: int = 50, offset: int = 0) -> list[sqlite3.Row]:
    """List non-archived conversations that have messages, with message and source counts."""
    return conn.execute(
        "SELECT c.id, c.title, c.updated_at, "
        "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count, "
        "(SELECT COUNT(*) FROM conversation_sources s WHERE s.conversation_id = c.id) AS source_count "
        "FROM conversations c WHERE c.archived = 0 "
        "AND EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id) "
        "ORDER BY c.updated_at DESC, c.id DESC LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()


def load_conversation(conn: sqlite3.Connection, conversation_id: str) -> list[sqlite3.Row] | None:
    """Load all messages for a conversation."""
    rows = conn.execute(
        "SELECT id, role, content, persona, from_cache, model, latency_ms, pii_masked, created_at "
        "FROM messages WHERE conversation_id = ? ORDER BY id",
        (conversation_id,),
    ).fetchall()
    return rows if rows else None


def load_references(conn: sqlite3.Connection, conversation_id: str) -> list[sqlite3.Row]:
    """Load all references for a conversation."""
    return conn.execute(
        "SELECT r.message_id, r.kind, r.location, r.page FROM message_references r "
        "JOIN messages m ON m.id = r.message_id WHERE m.conversation_id = ? ORDER BY r.id",
        (conversation_id,),
    ).fetchall()


def rename_conversation(conn: sqlite3.Connection, conversation_id: str, new_title: str) -> bool:
    """Rename a conversation. Returns True if found and updated."""
    cur = conn.execute("UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?", (new_title, _now_iso(), conversation_id))
    conn.commit()
    return cur.rowcount > 0


def delete_conversation(conn: sqlite3.Connection, conversation_id: str) -> bool:
    """Delete a conversation (cascades to messages, references, sources, FTS)."""
    cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
    conn.commit()
    return cur.rowcount > 0


def find_conversation_by_prefix(conn: sqlite3.Connection, prefix: str) -> list[sqlite3.Row]:
    """Find non-archived conversations whose ID starts with the given prefix."""
    return conn.execute("SELECT id, title FROM conversations WHERE id LIKE ? AND archived = 0", (prefix + "%",)).fetchall()


def attach_sources(conn: sqlite3.Connection, conversation_id: str, sources: list[str]) -> int:
    """Attach library sources to a conversation; returns newly inserted count."""
    now, added = _now_iso(), 0
    for src in sources:
        cur = conn.execute("INSERT OR IGNORE INTO conversation_sources (conversation_id, source, added_at) VALUES (?, ?, ?)", (conversation_id, src, now))
        added += cur.rowcount
    conn.commit()
    return added


def detach_sources(conn: sqlite3.Connection, conversation_id: str, sources: list[str]) -> int:
    """Detach sources from a conversation; returns removed row count."""
    removed = 0
    for src in sources:
        cur = conn.execute("DELETE FROM conversation_sources WHERE conversation_id = ? AND source = ?", (conversation_id, src))
        removed += cur.rowcount
    conn.commit()
    return removed


def list_conversation_sources(conn: sqlite3.Connection, conversation_id: str) -> list[str]:
    """Return ordered list of source keys attached to a conversation."""
    rows = conn.execute("SELECT source FROM conversation_sources WHERE conversation_id = ? ORDER BY added_at, source", (conversation_id,)).fetchall()
    return [r["source"] for r in rows]


def remove_source_from_all(conn: sqlite3.Connection, source: str) -> int:
    """Remove a library source from every conversation and return how many chats had it."""
    count = conn.execute("SELECT COUNT(*) FROM conversation_sources WHERE source = ?", (source,)).fetchone()[0]
    conn.execute("DELETE FROM conversation_sources WHERE source = ?", (source,))
    conn.commit()
    return int(count)


def purge_empty_conversations(conn: sqlite3.Connection) -> int:
    """Delete conversations with zero messages; returns deleted row count."""
    cur = conn.execute("DELETE FROM conversations WHERE NOT EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = conversations.id)")
    conn.commit()
    return cur.rowcount
