"""Persistence helpers for conversation history."""
from __future__ import annotations

import logging

from cli_pkg.history import _connect, create_conversation, init_db, save_exchange
from cli_pkg.view_state import get_active_view


# Module-level state for current conversation
_current_conversation_id: str | None = None


def _get_conn(db_path: str | None = None):
    """Get a database connection, initializing if needed."""
    init_db(db_path)
    return _connect(db_path)


def get_or_create_conversation_id(console, first_user_message: str, db_path: str | None = None) -> str:
    """Get the current conversation ID, creating one if needed.
    
    If there's an active resume view, return that conversation ID instead of creating a new one.
    """
    global _current_conversation_id
    
    # Check if there's an active resume view
    active_view = get_active_view()
    if active_view is not None:
        return active_view
    
    if _current_conversation_id is None:
        title = first_user_message[:60]
        conn = _get_conn(db_path)
        _current_conversation_id = create_conversation(conn, title)
        # Don't close here - let the caller manage the connection
    return _current_conversation_id


def reset_conversation_id() -> None:
    """Reset the current conversation ID (for /new command)."""
    global _current_conversation_id
    _current_conversation_id = None


def persist_exchange(
    console,
    query: str,
    answer_text: str = "",
    from_cache: bool = False,
    latency_ms: int | None = None,
    db_path: str | None = None,
    # Structured fields (new API)
    persona: str | None = None,
    answer: str | None = None,
    text_refs: list[tuple[str, int | None]] | None = None,
    image_refs: list[str] | None = None,
    warnings: list[str] | None = None,
    model: str = "qwen2.5:3b",
) -> None:
    """Persist a Q&A exchange to history using structured values.
    
    Can be called with either the old API (answer_text) or new API (structured fields).
    """
    try:
        # Build references list from structured fields
        references = []
        if text_refs:
            for path, page in text_refs:
                references.append({"kind": "text", "location": path, "page": page})
        if image_refs:
            for uri in image_refs:
                references.append({"kind": "image", "location": uri, "page": None})

        conn = _get_conn(db_path)
        try:
            conv_id = get_or_create_conversation_id(console, query, db_path)
            save_exchange(
                conn,
                conv_id,
                user_content=query,
                assistant_content=answer or "",
                persona=persona,
                pii_masked=1 if any(marker in query for marker in [
                    "[EMAIL REDACTED]", "[PHONE REDACTED]", "[SSN REDACTED]",
                    "[CARD REDACTED]", "[IP REDACTED]"
                ]) else 0,
                from_cache=1 if from_cache else 0,
                latency_ms=latency_ms,
                references=references,
            )
        finally:
            conn.close()
    except Exception as e:
        logging.exception("Failed to persist exchange to history")
        console.print("[warn]Could not save to history.[/]")