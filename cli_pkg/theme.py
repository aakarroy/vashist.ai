"""Theme loading, saving and validation for Vashist AI CLI."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from rich.style import Style
from rich.theme import Theme

THEME_FILE = Path(__file__).resolve().parent.parent / "theme.json"

DEFAULT_THEME: dict[str, str] = {
    "banner": "bold red",
    "accent": "bold #22D3EE",
    "prompt": "bold #22D3EE",
    "success": "bold #22C55E",
    "error": "bold #EF4444",
    "warn": "#F59E0B",
    "info": "#38BDF8",
    "file": "#A78BFA",
    "url": "underline #38BDF8",
    "dir": "#F59E0B",
    "answer": "#E5E7EB",
    "answer_border": "#7C3AED",
    "persona": "italic #F472B6",
    "refs": "#34D399",
    "math": "italic #67E8F9",
    "muted": "dim",
}


def _valid(style: str) -> bool:
    """Return True if *style* is a valid Rich style string."""
    try:
        Style.parse(style)
        return True
    except Exception:
        return False


def load_theme() -> dict[str, str]:
    """Load theme from theme.json, falling back to defaults for invalid entries."""
    theme = dict(DEFAULT_THEME)
    if THEME_FILE.exists():
        try:
            user = json.loads(THEME_FILE.read_text(encoding="utf-8"))
            theme.update({k: v for k, v in user.items() if k in theme and _valid(v)})
        except Exception:
            pass
    return theme


def save_theme(theme: dict[str, str]) -> None:
    """Persist theme overrides to theme.json."""
    THEME_FILE.write_text(json.dumps(theme, indent=2), encoding="utf-8")
