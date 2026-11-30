"""Command handler for /search - full-text search across conversation history."""
from __future__ import annotations

from rich import box
from rich.table import Table
from rich.text import Text

from cli_pkg.history import _connect, init_db
from cli_pkg.history_search import search_conversations


def _get_conn():
    """Get a database connection, initializing if needed."""
    init_db()
    return _connect()


def cmd_search(console, args: str) -> None:
    """Search conversation history using FTS5."""
    query = args.strip()
    if not query:
        console.print("[warn]Usage:[/] /search <text>")
        return

    conn = _get_conn()
    try:
        rows = search_conversations(conn, query)
    finally:
        conn.close()

    if not rows:
        console.print(f"[muted]No results for '[/][accent]{query}[/][muted]'. Try different terms.[/]")
        return

    table = Table(box=box.ROUNDED, border_style="accent", header_style="accent", title=f"Search Results for '[accent]{query}[/]'")
    table.add_column("#", justify="right", style="muted")
    table.add_column("ID", style="muted")
    table.add_column("Title", overflow="fold")
    table.add_column("Role", style="accent")
    table.add_column("Snippet", overflow="fold")

    for i, row in enumerate(rows, 1):
        short_id = row["conversation_id"][:8]
        role_style = "prompt" if row["role"] == "user" else "answer"
        table.add_row(
            str(i),
            short_id,
            row["title"],
            Text(row["role"], style=role_style),
            row["snippet"],
        )

    console.print(table)
    console.print("[muted]Use /resume <id> to view a conversation.[/]")