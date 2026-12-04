"""Command handlers for /resume (continue a past conversation) and /close."""
from __future__ import annotations

from rich.panel import Panel
from rich.text import Text

from cli_pkg.commands_history import cmd_new
from cli_pkg.math_render import render_math
from cli_pkg.render import rich_math_text
from cli_pkg.history import (
    _connect,
    find_conversation_by_prefix,
    init_db,
    list_conversation_sources,
    load_conversation,
    load_references,
)
from cli_pkg.history_persist import set_active_conversation_id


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


def _render_conversation(console, conv_id: str, messages: list, references: list, sources: list[str]) -> None:
    """Render a resumed conversation header, attached sources, and earlier messages."""
    refs_by_msg: dict[int, list[dict]] = {}
    for ref in references:
        refs_by_msg.setdefault(ref["message_id"], []).append(ref)

    header = f"Conversation: {messages[0]['created_at']}  |  ID: {conv_id}  |  Sources: {len(sources)}"
    if sources:
        header += "\nAttached: " + ", ".join(sources)
    console.print(Panel(Text(header, style="muted"), border_style="accent", title="[accent]Resume[/]"))

    for msg in messages:
        if msg["role"] == "user":
            console.print(Panel(Text(msg["content"], style="prompt"), title="[prompt]You[/]", border_style="prompt", padding=(0, 1)))
            continue
        if msg["persona"]:
            console.print(Text(msg["persona"], style="persona"))
        subtitle = "[muted]cached[/]" if msg["from_cache"] else None
        rendered_body = rich_math_text(render_math(msg["content"]), style="answer")
        console.print(Panel(rendered_body, border_style="answer_border", style="answer", subtitle=subtitle, padding=(1, 2)))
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

    console.print("[muted]Resumed conversation. New questions append here; use /new or /close to start fresh.[/]")


def cmd_resume(console, args: str) -> None:
    """Make a past conversation active, print its messages, and continue from the prompt."""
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
        sources = list_conversation_sources(conn, conv_id)
    finally:
        conn.close()

    if not messages:
        console.print(f"[error]Conversation '{prefix}' not found.[/]")
        return

    set_active_conversation_id(conv_id)
    _render_conversation(console, conv_id, messages, references, sources)


def cmd_close(console, args: str = "") -> None:
    """Alias of /new: leave the current conversation and start a fresh one."""
    cmd_new(console, args)
