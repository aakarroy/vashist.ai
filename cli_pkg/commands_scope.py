"""Command handler for /scope - manage per-conversation sources."""
from __future__ import annotations

from rich import box
from rich.table import Table
from rich.text import Text

from cli_pkg.inputs import is_url, split_args
from cli_pkg.registry import load_registry
from cli_pkg.scope import (
    attach_to_active_chat,
    detach_from_active_chat,
    get_active_scope,
    resolve_library_targets,
)


def _render_scope(console, sources: list[str], registry: list[dict]) -> None:
    """Print the current chat's attached sources."""
    if not sources:
        console.print("[warn]No sources attached to this chat.[/] Use [accent]/add[/] or [accent]/scope add[/].")
        return
    index_by_path = {s["path"]: i for i, s in enumerate(registry, 1)}
    table = Table(box=box.ROUNDED, border_style="accent", header_style="accent", title="Chat Scope")
    table.add_column("Lib #", justify="right", style="muted")
    table.add_column("Source", overflow="fold")
    for src in sources:
        idx = str(index_by_path[src]) if src in index_by_path else "-"
        style = "url" if is_url(src) else "file"
        table.add_row(idx, Text(src, style=style))
    console.print(table)


def cmd_scope(console, args: str = "") -> None:
    """List, attach, or detach sources for the active conversation."""
    tokens = split_args(args)
    registry = load_registry()
    if not tokens:
        _render_scope(console, get_active_scope(), registry)
        return

    action = tokens[0].lower()
    rest = tokens[1:]
    if action not in ("add", "remove") or not rest:
        console.print("[warn]Usage:[/] /scope [add | remove] <# | path | url ...>")
        return

    targets = resolve_library_targets(rest, registry, console)
    if not targets:
        return
    if action == "add":
        added = attach_to_active_chat(targets)
        console.print(f"[success]Attached {len(targets)} source(s) to this chat[/] [muted]({added} new)[/]")
    else:
        removed = detach_from_active_chat(targets)
        console.print(f"[success]Detached {removed} source(s) from this chat.[/]")
