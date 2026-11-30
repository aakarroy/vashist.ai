"""View state management for read-only resume mode."""
from __future__ import annotations

# Module-level state for the active resume view
_active_view_conv_id: str | None = None


def get_active_view() -> str | None:
    """Get the currently active resume view conversation ID."""
    return _active_view_conv_id


def set_active_view(conv_id: str | None) -> None:
    """Set the active resume view conversation ID."""
    global _active_view_conv_id
    _active_view_conv_id = conv_id


def is_in_view() -> bool:
    """Check if we're currently in a resume view."""
    return _active_view_conv_id is not None


def clear_view() -> None:
    """Clear the active resume view."""
    global _active_view_conv_id
    _active_view_conv_id = None