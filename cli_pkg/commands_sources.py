"""Command handlers for /add, /sources and /remove."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from rich import box
from rich.prompt import Confirm
from rich.table import Table
from rich.text import Text

from cli_pkg.engine import ENGINE
from cli_pkg.inputs import is_url, resolve_inputs, split_args
from cli_pkg.registry import load_registry, save_registry
from cli_pkg.scope import attach_to_active_chat, get_active_scope, remove_source_everywhere


def _ingest_with_cpu_fallback(console, value: str, label: str, name: str) -> list[str] | None:
    """Run ENGINE.ingest, prompting for CPU mode if no GPU is available."""
    try:
        with console.status(f"[accent]Ingesting[/] {name}"):
            return ENGINE.ingest(value)
    except ENGINE.CPUOnlyError:
        console.print("[warn]No GPU detected. Captioning will run on CPU and be significantly slower.[/]")
        if not Confirm.ask("Proceed on CPU anyway?", console=console, default=False):
            console.print("[muted]Ingestion cancelled.[/]")
            return None
        with console.status(f"[accent]Ingesting[/] {name} [warn](CPU mode)[/]"):
            return ENGINE.ingest(value, allow_cpu=True)


def cmd_add(console, args: str) -> None:
    """Index files, directories or URLs and attach them to the active chat."""
    tokens = split_args(args)
    if not tokens:
        console.print("[warn]Usage:[/] /add <file | directory | url> [more ...]")
        return
    items = resolve_inputs(tokens, console)
    if not items:
        return

    registry = load_registry()
    by_path = {s["path"]: s for s in registry}
    added = skipped = failed = 0
    to_attach: list[str] = []

    for kind, value in items:
        mtime = Path(value).stat().st_mtime if kind == "file" else None
        existing = by_path.get(value)
        label = f"[{'file' if kind == 'file' else 'url'}]{value}[/]"
        if existing and (kind == "url" or existing.get("mtime") == mtime):
            console.print(f"[muted]Skipped (already indexed)[/] {label}")
            skipped += 1
            to_attach.append(value)
            continue
        if existing:
            console.print(f"[warn]Changed on disk, re-indexing[/] {label}")
            ENGINE.delete(existing["ids"])
            registry.remove(existing)
        try:
            name = Path(value).name if kind == "file" else value
            ids = _ingest_with_cpu_fallback(console, value, label, name)
        except Exception as e:
            logging.exception("Ingestion failed for %s", value)
            console.print(f"[error]Failed[/] {label} [muted]{type(e).__name__}: {e}[/]")
            failed += 1
            continue
        if ids is None:
            failed += 1
            continue
        if not ids:
            console.print(f"[warn]Nothing extracted from[/] {label}")
            failed += 1
            continue
        entry = {
            "kind": kind, "path": value, "mtime": mtime, "ids": ids,
            "entries": len(ids), "added": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "source_key_tagged": True,
        }
        registry.append(entry)
        by_path[value] = entry
        save_registry(registry)
        console.print(f"[success]Indexed[/] {label} [muted]({len(ids)} entries)[/]")
        added += 1
        to_attach.append(value)

    if to_attach:
        attach_to_active_chat(to_attach)
        console.print(f"[info]Attached {len(dict.fromkeys(to_attach))} source(s) to current chat.[/]")
    console.print(f"[accent]Done:[/] {added} added, {skipped} skipped, {failed} failed")


def cmd_sources(console, _: str = "") -> None:
    """List all indexed sources with a marker for whether each is in this chat."""
    registry = load_registry()
    if not registry:
        console.print("[warn]No sources yet.[/] Use [accent]/add <path | directory | url>[/]")
        return
    active = set(get_active_scope())
    table = Table(box=box.ROUNDED, border_style="accent", header_style="accent", title="Sources")
    table.add_column("#", justify="right", style="muted")
    table.add_column("In chat", justify="center")
    table.add_column("Type")
    table.add_column("Source", overflow="fold")
    table.add_column("Entries", justify="right")
    table.add_column("Added", style="muted")
    for i, s in enumerate(registry, 1):
        style = "url" if s["kind"] == "url" else "file"
        in_chat = Text("yes", style="success") if s["path"] in active else Text("-", style="muted")
        table.add_row(str(i), in_chat, s["kind"].upper(), Text(s["path"], style=style), str(s["entries"]), s["added"])
    console.print(table)


def _match_remove_targets(tokens: list[str], registry: list[dict], console) -> list[dict]:
    """Resolve /remove tokens against *registry*."""
    from cli_pkg.inputs import ORIG_CWD

    targets: list[dict] = []
    for raw_tok in tokens:
        tok = raw_tok.rstrip(",")
        if tok.isdigit():
            idx = int(tok) - 1
            if 0 <= idx < len(registry):
                targets.append(registry[idx])
            else:
                console.print(f"[error]No source #{tok}[/]")
            continue
        if is_url(tok):
            matches = [s for s in registry if s["path"] == tok]
        else:
            p = Path(tok).expanduser()
            p = (p if p.is_absolute() else ORIG_CWD / p).resolve()
            matches = [
                s for s in registry if s["kind"] == "file"
                and (Path(s["path"]) == p or p in Path(s["path"]).parents)
            ]
        if not matches:
            console.print(f"[error]No matching source:[/] {tok}")
        targets.extend(matches)
    return targets


def cmd_remove(console, args: str) -> None:
    """Delete sources from the library, Chroma store, and every chat's scope."""
    tokens = split_args(args)
    if not tokens:
        console.print("[warn]Usage:[/] /remove <# | path | url | directory | all>")
        return
    registry = load_registry()
    if tokens[0].lower() == "all":
        if not registry:
            console.print("[warn]No sources to remove.[/]")
            return
        if not Confirm.ask(f"[warn]Remove all {len(registry)} sources?[/]", console=console):
            return
        targets = list(registry)
    else:
        targets = _match_remove_targets(tokens, registry, console)

    seen: set[str] = set()
    unique = [t for t in targets if not (t["path"] in seen or seen.add(t["path"]))]
    for t in unique:
        ENGINE.delete(t["ids"])
        registry.remove(t)
        chats = remove_source_everywhere(t["path"])
        style = "url" if t["kind"] == "url" else "file"
        suffix = "chat" if chats == 1 else "chats"
        console.print(f"[success]Removed[/] [{style}]{t['path']}[/] [muted]({t['entries']} entries, detached from {chats} {suffix})[/]")
    if unique:
        save_registry(registry)
