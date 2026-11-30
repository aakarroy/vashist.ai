"""Input resolution: split args, detect URLs, expand paths/directories."""
from __future__ import annotations

import os
import shlex
from pathlib import Path

ORIG_CWD = Path.cwd()
SUPPORTED: frozenset[str] = frozenset({".pdf", ".pptx"})


def split_args(arg_str: str) -> list[str]:
    """Shell-split *arg_str*, stripping surrounding quotes from each token."""
    try:
        parts = shlex.split(arg_str, posix=(os.name != "nt"))
    except ValueError:
        parts = arg_str.split()
    return [p.strip("\"'") for p in parts]


def is_url(s: str) -> bool:
    """Return True if *s* looks like an http/https URL."""
    return s.lower().startswith(("http://", "https://"))


def resolve_inputs(tokens: list[str], console) -> list[tuple[str, str]]:
    """Expand *tokens* into [(kind, value)] where kind is 'file' or 'url'.

    Directories are walked recursively for supported file types.
    Unsupported or missing paths are reported via *console* and skipped.
    """
    found: list[tuple[str, str]] = []
    for tok in tokens:
        if is_url(tok):
            found.append(("url", tok))
            continue
        p = Path(tok).expanduser()
        if not p.is_absolute():
            p = ORIG_CWD / p
        p = p.resolve()
        if p.is_dir():
            files = sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in SUPPORTED)
            if not files:
                console.print(f"[warn]No PDF/PPTX files found in[/] [dir]{p}[/]")
            console.print(f"[info]Directory[/] [dir]{p}[/] [muted]({len(files)} supported files)[/]")
            found.extend(("file", str(f)) for f in files)
        elif p.is_file():
            if p.suffix.lower() in SUPPORTED:
                found.append(("file", str(p)))
            else:
                console.print(f"[warn]Unsupported file type (use .pdf / .pptx):[/] [file]{p}[/]")
        else:
            console.print(f"[error]Not found:[/] {tok}")
    return found
