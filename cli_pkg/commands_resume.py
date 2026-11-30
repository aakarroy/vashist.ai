"""Command handler for /resume - view past conversation read-only, and /close to leave view."""
from __future__ import annotations

from rich.panel import Panel
from rich.text import Text

from cli_pkg.history import _connect, init_db, load_conversation, load_references
from cli_pkg.view_state import get_active_view, is_in_view, set_active_view


def _get_conn():
    """Get a database connection, initializing if needed."""
    init_db()
    return _connect()


def _resolve_conv_id(prefix: str) -> str | None:
    """Resolve a conversation ID from a prefix. Returns None if not found or ambiguous."""
    from cli_pkg.history import find_conversation_by_prefix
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


def _render_conversation(console, conv_id: str, messages: list, references: list) -> None:
    """Render a conversation in read-only view."""
    # Group references by message_id
    refs_by_msg: dict[int, list[dict]] = {}
    for ref in references:
        refs_by_msg.setdefault(ref["message_id"], []).append(ref)

    console.print(Panel(
        Text(f"Conversation: {messages[0]['created_at']}  |  ID: {conv_id}", style="muted"),
        border_style="accent",
        title="[accent]Resume[/]",
    ))

    for msg in messages:
        if msg["role"] == "user":
            console.print(Panel(
                Text(msg["content"], style="prompt"),
                title="[prompt]You[/]",
                border_style="prompt",
                padding=(0, 1),
            ))
        else:
            if msg["persona"]:
                console.print(Text(msg["persona"], style="persona"))
            subtitle = "[muted]cached[/]" if msg["from_cache"] else None
            console.print(Panel(
                Text(msg["content"], style="answer"),
                border_style="answer_border",
                style="answer",
                subtitle=subtitle,
                padding=(1, 2),
            ))
            # Show references for this assistant message
            msg_refs = refs_by_msg.get(msg["id"], [])
            text_refs = [r for r in msg_refs if r["kind"] == "text"]
            image_refs = [r for r in msg_refs if r["kind"] == "image"]
            if text_refs:
                console.print("[accent]References[/]")
                for r in text_refs:
                    page_str = f" Page:{r['page']}" if r["page"] is not None else ""
                    console.print(f"  [refs]{r['location']}{page_str}[/]")
            if image_refs:
                console.print("[accent]Visual references[/]")
                for r in image_refs:
                    console.print(f"  [refs]{r['location']}[/]")

    console.print("[muted]Read-only view. Use /close to leave, /new to start fresh, or /resume <other-id> to switch.[/]")


def cmd_resume(console, args: str) -> None:
    """Show a past conversation read-only."""
    prefix = args.strip()
    if not prefix:
        console.print("[warn]Usage:[/] /resume <id>")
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
        messages = load_conversation(conn, conv_id)
        references = load_references(conn, conv_id)
    finally:
        conn.close()

    if not messages:
        console.print(f"[error]Conversation '{prefix}' not found.[/]")
        return

    # Set the active view
    set_active_view(conv_id)
    _render_conversation(console, conv_id, messages, references)


def cmd_close(console, _: str = "") -> None:
    """Leave the current read-only resume view."""
    if not is_in_view():
        console.print("[muted]No active view to close.[/]")
        return
    set_active_view(None)
    console.print("[success]Left read-only view.[/]")