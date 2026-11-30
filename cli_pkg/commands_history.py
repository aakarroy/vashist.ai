"""Command handlers for conversation history: /history, /new, /rename, /delete-chat."""
from __future__ import annotations

import logging
from pathlib import Path

from rich import box
from rich.prompt import Confirm
from rich.table import Table
from rich.text import Text

from cli_pkg.history import (
    _connect,
    delete_conversation,
    find_conversation_by_prefix,
    init_db,
    list_conversations,
    rename_conversation,
)
from cli_pkg.history_persist import persist_exchange, reset_conversation_id
from cli_pkg.view_state import clear_view, get_active_view


def _get_conn():
    """Get a database connection, initializing if needed."""
    init_db()
    return _connect()


def _resolve_conv_id(prefix: str) -> str | None:
    """Resolve a conversation ID from a prefix. Returns None if not found or ambiguous."""
    conn = _get_conn()
    try:
        matches = find_conversation_by_prefix(conn, prefix)
    finally:
        conn.close()

    if not matches:
        return None
    if len(matches) > 1:
        return "ambiguous"
    return matches[0]["id"]


def cmd_history(console, _: str = "") -> None:
    """List past conversations."""
    conn = _get_conn()
    try:
        rows = list_conversations(conn)
    finally:
        conn.close()

    if not rows:
        console.print("[warn]No conversations yet.[/] Start chatting with [accent]/ask[/] or plain text.")
        return

    table = Table(box=box.ROUNDED, border_style="accent", header_style="accent", title="History")
    table.add_column("#", justify="right", style="muted")
    table.add_column("ID", style="muted")
    table.add_column("Title", overflow="fold")
    table.add_column("Last Updated", style="muted")
    table.add_column("Messages", justify="right")

    for i, row in enumerate(rows, 1):
        short_id = row["id"][:8]
        table.add_row(str(i), short_id, row["title"], row["updated_at"], str(row["message_count"]))

    console.print(table)
    console.print("[muted]Use /resume <id> to view a conversation.[/]")


def cmd_new(console, _: str = "") -> None:
    """Start a new conversation for the next question."""
    reset_conversation_id()
    # Leave any active view
    if get_active_view() is not None:
        clear_view()
        console.print("[muted]Left read-only view.[/]")
    console.print("[success]New conversation started.[/] Next question will create a new session.")


def cmd_rename(console, args: str) -> None:
    """Rename a conversation."""
    tokens = args.split(None, 1)
    if len(tokens) < 2:
        console.print("[warn]Usage:[/] /rename <id> <new title>")
        return

    prefix, new_title = tokens[0], tokens[1].strip()
    if not new_title:
        console.print("[warn]Title cannot be empty.[/]")
        return

    conv_id = _resolve_conv_id(prefix)
    if conv_id is None:
        console.print(f"[error]No conversation found with prefix '{prefix}'.[/]")
        return
    if conv_id == "ambiguous":
        console.print(f"[error]Prefix '{prefix}' matches multiple conversations. Use more characters.[/]")
        return

    conn = _get_conn()
    try:
        ok = rename_conversation(conn, conv_id, new_title)
    finally:
        conn.close()

    if ok:
        console.print(f"[success]Renamed conversation {conv_id[:8]} to '{new_title}'.[/]")
    else:
        console.print(f"[error]Conversation not found.[/]")


def cmd_delete_chat(console, args: str) -> None:
    """Delete a conversation with confirmation."""
    prefix = args.strip()
    if not prefix:
        console.print("[warn]Usage:[/] /delete-chat <id>")
        return

    conv_id = _resolve_conv_id(prefix)
    if conv_id is None:
        console.print(f"[error]No conversation found with prefix '{prefix}'.[/]")
        return
    if conv_id == "ambiguous":
        console.print(f"[error]Prefix '{prefix}' matches multiple conversations. Use more characters.[/]")
        return

    if not Confirm.ask(f"[warn]Delete conversation {conv_id[:8]}? This cannot be undone.[/]", console=console, default=False):
        console.print("[muted]Cancelled.[/]")
        return

    conn = _get_conn()
    try:
        ok = delete_conversation(conn, conv_id)
    finally:
        conn.close()

    if ok:
        # If we deleted the conversation that was in view, leave the view
        if get_active_view() == conv_id:
            clear_view()
            console.print("[muted]Left read-only view (deleted conversation was open).[/]")
        console.print(f"[success]Deleted conversation {conv_id[:8]}.[/]")
    else:
        console.print(f"[error]Conversation not found.[/]")