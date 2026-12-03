"""Per-conversation source scope helpers."""
from __future__ import annotations

from pathlib import Path

from cli_pkg.history import (
    attach_sources,
    detach_sources,
    list_conversation_sources,
    remove_source_from_all,
)
from cli_pkg.history_persist import (
    _get_conn,
    ensure_conversation_id,
    get_active_conversation_id,
)
from cli_pkg.inputs import ORIG_CWD, is_url


def get_active_scope(db_path: Path | str | None = None) -> list[str]:
    """Return attached sources for the active conversation, or [] if none active."""
    conv_id = get_active_conversation_id()
    if conv_id is None:
        return []
    conn = _get_conn(db_path)
    try:
        return list_conversation_sources(conn, conv_id)
    finally:
        conn.close()


def get_chat_scope(conv_id: str, db_path: Path | str | None = None) -> list[str]:
    """Return attached sources for a specific conversation ID."""
    conn = _get_conn(db_path)
    try:
        return list_conversation_sources(conn, conv_id)
    finally:
        conn.close()


def attach_to_active_chat(sources: list[str], db_path: Path | str | None = None) -> int:
    """Lazily create the active chat if needed and attach *sources* to it."""
    unique = list(dict.fromkeys(s for s in sources if s))
    if not unique:
        return 0
    conv_id = ensure_conversation_id(db_path, title="New chat")
    conn = _get_conn(db_path)
    try:
        return attach_sources(conn, conv_id, unique)
    finally:
        conn.close()


def detach_from_active_chat(sources: list[str], db_path: Path | str | None = None) -> int:
    """Detach *sources* from the active chat without creating a new chat."""
    unique = list(dict.fromkeys(s for s in sources if s))
    conv_id = get_active_conversation_id()
    if not unique or conv_id is None:
        return 0
    conn = _get_conn(db_path)
    try:
        return detach_sources(conn, conv_id, unique)
    finally:
        conn.close()


def remove_source_everywhere(source: str, db_path: Path | str | None = None) -> int:
    """Remove *source* from all conversations and return how many chats had it."""
    conn = _get_conn(db_path)
    try:
        return remove_source_from_all(conn, source)
    finally:
        conn.close()


def resolve_library_targets(tokens: list[str], registry: list[dict], console) -> list[str]:
    """Resolve #, URL, path or directory tokens against *registry* into source keys."""
    found: list[str] = []
    for raw_tok in tokens:
        tok = raw_tok.rstrip(",")
        if tok.isdigit():
            idx = int(tok) - 1
            if 0 <= idx < len(registry):
                found.append(registry[idx]["path"])
            else:
                console.print(f"[error]No source #{tok}[/]")
            continue
        if is_url(tok):
            matches = [s["path"] for s in registry if s["path"] == tok]
        else:
            p = Path(tok).expanduser()
            p = (p if p.is_absolute() else ORIG_CWD / p).resolve()
            matches = [
                s["path"] for s in registry
                if s["kind"] == "file" and (Path(s["path"]) == p or p in Path(s["path"]).parents)
            ]
        if not matches:
            console.print(f"[error]No matching source:[/] {tok}")
        found.extend(matches)
    return list(dict.fromkeys(found))
