"""Live streaming renderer using Rich status spinner and transient Live panel."""
from __future__ import annotations

from rich.live import Live
from rich.panel import Panel
from rich.text import Text

from cli_pkg.math_render import render_math
from cli_pkg.render import render_answer, render_references, rich_math_text


def _terminal_dims(console) -> tuple[int, int]:
    """Return safe (width, max_lines) for clipping the live streaming panel."""
    size = getattr(console, "size", None)
    w = getattr(size, "width", 80)
    h = getattr(size, "height", 24)
    width = w if isinstance(w, int) and w > 10 else 80
    height = h if isinstance(h, int) and h > 8 else 24
    return max(20, width - 6), max(1, height - 6)


def _build_live_panel(console, accumulated: str) -> Panel:
    """Build a height-clipped live answer panel with tolerant math conversion."""
    width, max_lines = _terminal_dims(console)
    styled = rich_math_text(render_math(accumulated), style="answer")
    wrapped = styled.wrap(console, width)
    clipped = Text("\n").join(wrapped[-max_lines:]) if len(wrapped) > max_lines else styled
    return Panel(clipped, border_style="answer_border", style="answer", padding=(1, 2))


def _stop_quietly(widget) -> None:
    """Stop a Rich status or Live instance if active."""
    if widget is not None:
        try:
            widget.stop()
        except Exception:
            pass


def _apply_event(console, event_type: str, content, state: dict) -> None:
    """Handle one event from stream_answer and mutate streaming *state*."""
    if event_type == "persona":
        console.print(Text(f"Acting as {content}", style="persona"))
        return
    if event_type == "done":
        state["result"] = content
        _stop_quietly(state["live"])
        _stop_quietly(state["status"])
        state["live"], state["status"] = None, None
        return
    if event_type != "token":
        return
    _stop_quietly(state["status"])
    state["status"] = None
    if state["live"] is None and getattr(console, "is_terminal", False):
        live = Live(
            _build_live_panel(console, ""),
            console=console,
            transient=True,
            vertical_overflow="crop",
            redirect_stdout=True,
            redirect_stderr=True,
            refresh_per_second=10,
        )
        live.start()
        state["live"] = live
    state["tokens"].append(content)
    if state["live"] is not None:
        state["live"].update(_build_live_panel(console, "".join(state["tokens"])))


def stream_answer(console, stream_generator, query: str = ""):
    """Stream events: spinner until first token, live panel, then final answer + refs."""
    if query:
        console.print(Panel(Text(query, style="prompt"), title="[accent]Query[/]", border_style="prompt", padding=(0, 1)))

    status = console.status("[accent]Thinking...[/]")
    status.start()
    state = {"status": status, "live": None, "tokens": [], "result": None}

    try:
        for event_type, content in stream_generator:
            _apply_event(console, event_type, content, state)
    finally:
        _stop_quietly(state["live"])
        _stop_quietly(state["status"])
        if hasattr(stream_generator, "close"):
            stream_generator.close()

    result = state["result"]
    if result is not None:
        render_answer(console, result.answer, query="", cached=False)
        render_references(console, result.text_refs, result.image_refs)
    return result
