"""Rich rendering helpers: answer panel, tables, banner."""
from __future__ import annotations

from rich import box
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


def _split_output(text: str) -> tuple[str | None, str, list[str], list[str]]:
    """Parse generation() stdout into (persona, body, refs, visuals)."""
    visual_marker = "=== Associated Visual References ==="
    ref_marker = "=== Associated References ==="
    visuals: list[str] = []
    refs: list[str] = []
    body = text
    if visual_marker in body:
        body, vis = body.split(visual_marker, 1)
        visuals = [ln.strip() for ln in vis.strip().splitlines() if ln.strip()]
    if ref_marker in body:
        body, rf = body.split(ref_marker, 1)
        refs = [ln.strip() for ln in rf.strip().splitlines() if ln.strip()]
    body = body.strip()
    persona = None
    lines = body.splitlines()
    if lines and lines[0].lower().startswith("acting as"):
        persona = lines[0].strip()
        body = "\n".join(lines[1:]).strip()
    return persona, body, refs, visuals


def render_answer(console, text: str, query: str = "", cached: bool = False) -> None:
    """Render a parsed generation() response with Rich styling."""
    persona, body, refs, visuals = _split_output(text)
    
    # Print query in a box
    if query:
        console.print(Panel(
            Text(query, style="prompt"),
            title="[accent]Query[/]",
            border_style="prompt",
            padding=(0, 1),
        ))
    
    if persona:
        console.print(Text(persona, style="persona"))
    console.print(Panel(
        Markdown(body or "(empty response)"),
        border_style="answer_border",
        style="answer",
        subtitle="[muted]cached[/]" if cached else None,
        padding=(1, 2),
    ))
    if refs:
        console.print("[accent]References[/]")
        for r in refs:
            console.print(f"  [refs]{r}[/]")
    if visuals:
        console.print("[accent]Visual references[/]")
        for v in visuals:
            console.print(f"  [refs]{v}[/]")


def banner(console, n: int) -> None:
    """Print the startup banner with source count."""
    title = Text("VASHIST AI", style="banner")
    sub = Text(
        f"Local RAG study companion   |   {n} source{'s' if n != 1 else ''} indexed   |   /help",
        style="muted",
    )
    console.print(Panel(Text.assemble(title, "\n", sub), border_style="banner", padding=(0, 2)))
