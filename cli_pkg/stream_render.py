"""Streaming rendering helpers for Rich Live panel."""
from __future__ import annotations

from rich.live import Live
from rich.panel import Panel
from rich.text import Text


def stream_answer(console, stream_generator, query: str = "") -> None:
    """Render streaming answer with Rich Live panel.
    
    Args:
        console: Rich console
        stream_generator: Generator yielding (event_type, content) tuples
        query: Original query for display
    """
    # Print query box if provided
    if query:
        console.print(Panel(
            Text(query, style="prompt"),
            title="[accent]Query[/]",
            border_style="prompt",
            padding=(0, 1),
        ))
    
    # Collect tokens for final rendering
    tokens = []
    persona = None
    result = None
    
    # First pass: collect all events
    events = list(stream_generator)
    
    for event_type, content in events:
        if event_type == "persona":
            persona = content
            console.print(Text(f"Acting as {content}", style="persona"))
        elif event_type == "token":
            tokens.append(content)
        elif event_type == "done":
            result = content
    
    # Render final answer with Live panel showing streaming effect
    if tokens:
        full_answer = "".join(tokens)
        with Live(Panel(
            Text(full_answer, style="answer"),
            border_style="answer_border",
            style="answer",
            padding=(1, 2),
        ), console=console, refresh_per_second=10) as live:
            # Simulate streaming by updating the panel
            for i in range(1, len(tokens) + 1):
                partial = "".join(tokens[:i])
                live.update(Panel(
                    Text(partial, style="answer"),
                    border_style="answer_border",
                    style="answer",
                    padding=(1, 2),
                ))
                import time
                time.sleep(0.02)  # Small delay for visual effect
    
    # Render final validated answer
    if result:
        from cli_pkg.render import render_answer
        render_answer(console, result.answer, query="", cached=False)
        if result.text_refs:
            console.print("[accent]References[/]")
            for path, page in result.text_refs:
                if page is not None:
                    console.print(f"  [refs]{path} Page:{page}[/]")
                else:
                    console.print(f"  [refs]{path}[/]")
        if result.image_refs:
            console.print("[accent]Visual references[/]")
            for uri in result.image_refs:
                console.print(f"  [refs]- Image Path: {uri}[/]")