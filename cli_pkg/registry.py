"""Sources registry: read/write sources.json."""
from __future__ import annotations

import json
from pathlib import Path

REGISTRY_FILE = Path(__file__).resolve().parent.parent / "sources.json"


def load_registry() -> list[dict]:
    """Return the list of indexed sources, or [] on error/missing file."""
    if REGISTRY_FILE.exists():
        try:
            return json.loads(REGISTRY_FILE.read_text(encoding="utf-8")).get("sources", [])
        except Exception:
            return []
    return []


def save_registry(sources: list[dict]) -> None:
    """Persist *sources* list to sources.json."""
    REGISTRY_FILE.write_text(json.dumps({"sources": sources}, indent=2), encoding="utf-8")
