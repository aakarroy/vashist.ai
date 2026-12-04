"""Persistence helpers and active conversation state."""
from __future__ import annotations

import logging
from pathlib import Path

from cli_pkg.history import (
    _connect,
    create_conversation,
    init_db,
    purge_empty_conversations,
    save_exchange,
)

_current_conversation_id: str | None = None


def _get_conn(db_path: Path | str | None = None):
    """Get a database connection, initializing and migrating if needed."""
    init_db(db_path)
    return _connect(db_path)


def get_active_conversation_id() -> str | None:
    """Return the active conversation ID, or None if no chat is active yet."""
    return _current_conversation_id


def set_active_conversation_id(conv_id: str | None) -> None:
    """Set the active conversation ID (used by /resume, /new, /delete-chat)."""
    global _current_conversation_id
    _current_conversation_id = conv_id


def reset_conversation_id() -> None:
    """Reset the active conversation ID (for /new and /close commands)."""
    set_active_conversation_id(None)


def ensure_conversation_id(
    db_path: Path | str | None = None,
    title: str = "New chat",
) -> str:
    """Return the active conversation ID, creating one lazily if needed."""
    global _current_conversation_id
    if _current_conversation_id is None:
        conn = _get_conn(db_path)
        try:
            _current_conversation_id = create_conversation(conn, title)
        finally:
            conn.close()
    return _current_conversation_id


def get_or_create_conversation_id(
    console,
    first_user_message: str,
    db_path: Path | str | None = None,
) -> str:
    """Get or lazily create the active conversation ID."""
    title = first_user_message[:60] if first_user_message else "New chat"
    return ensure_conversation_id(db_path, title=title)


def purge_empty_on_startup(db_path: Path | str | None = None) -> int:
    """Remove any empty conversations left over from prior sessions."""
    conn = _get_conn(db_path)
    try:
        return purge_empty_conversations(conn)
    finally:
        conn.close()


def _build_references(
    text_refs: list[tuple[str, int | None]] | None,
    image_refs: list[str] | None,
) -> list[dict]:
    """Convert structured text/image refs into deduplicated DB row dicts."""
    refs: list[dict] = []
    seen: set[tuple[str, str, int | None]] = set()
    for path, page in text_refs or []:
        key = ("text", path, page)
        if key not in seen:
            seen.add(key)
            refs.append({"kind": "text", "location": path, "page": page})
    for uri in image_refs or []:
        key = ("image", uri, None)
        if key not in seen:
            seen.add(key)
            refs.append({"kind": "image", "location": uri, "page": None})
    return refs


def persist_exchange(
    console,
    query: str,
    answer_text: str = "",
    from_cache: bool = False,
    latency_ms: int | None = None,
    db_path: Path | str | None = None,
    persona: str | None = None,
    answer: str | None = None,
    text_refs: list[tuple[str, int | None]] | None = None,
    image_refs: list[str] | None = None,
    warnings: list[str] | None = None,
    model: str = "qwen2.5:3b",
) -> None:
    """Persist a Q&A exchange to history using structured values."""
    pii_markers = (
        "[EMAIL REDACTED]", "[PHONE REDACTED]", "[SSN REDACTED]",
        "[CARD REDACTED]", "[IP REDACTED]",
    )
    try:
        refs = _build_references(text_refs, image_refs)
        conn = _get_conn(db_path)
        try:
            conv_id = get_or_create_conversation_id(console, query, db_path)
            save_exchange(
                conn,
                conv_id,
                user_content=query,
                assistant_content=answer if answer is not None else answer_text,
                persona=persona,
                pii_masked=1 if any(m in query for m in pii_markers) else 0,
                from_cache=1 if from_cache else 0,
                latency_ms=latency_ms,
                references=refs,
            )
        finally:
            conn.close()
    except Exception:
        logging.exception("Failed to persist exchange to history")
        console.print("[warn]Could not save to history.[/]")
