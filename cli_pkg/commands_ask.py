"""Command handler for /ask and plain-text queries."""
from __future__ import annotations

import contextlib
import io
import logging
import time

from cli_pkg.engine import ENGINE
from cli_pkg.registry import load_registry
from cli_pkg.render import render_answer
from cli_pkg.commands_history import persist_exchange, reset_conversation_id
from cli_pkg.history import DB_PATH
from cli_pkg.view_state import is_in_view


def cmd_ask(console, query: str) -> None:
    """Mask PII, check cache, run generation and render the answer with streaming."""
    query = query.strip()
    if not query:
        console.print("[warn]Usage:[/] /ask <question>   (or just type your question)")
        return
    if not load_registry():
        console.print("[warn]No sources indexed.[/] Use [accent]/add[/] first.")
        return

    # Check read-only view
    if is_in_view():
        console.print("[warn]Read-only view. Use /close to leave.[/]")
        return

    from cache import cached
    from security import PIIDetector

    detector = PIIDetector()
    if detector.detect(query):
        console.print("[warn]PII detected in your query; masking before processing.[/]")
        query = detector.mask(query)

    hit = cached.get(query)
    if hit:
        render_answer(console, str(hit), query=query, cached=True)
        persist_exchange(console, query, answer_text=str(hit), from_cache=True, latency_ms=None, db_path=str(DB_PATH))
        return

    from generation import stream_answer

    start_time = time.perf_counter()
    try:
        with console.status("[accent]Thinking...[/]"):
            # Stream the answer
            for event in stream_answer(ENGINE.retriever(), query):
                event_type, content = event
                if event_type == "persona":
                    console.print(f"[persona]Acting as {content}[/]")
                elif event_type == "token":
                    # For streaming, we'll collect and render at the end
                    pass
                elif event_type == "done":
                    result = content
                    latency_ms = int((time.perf_counter() - start_time) * 1000)
                    # Render the final answer
                    render_answer(console, result.answer, query=query)
                    # Persist with structured fields
                    persist_exchange(
                        console, query, result.answer,
                        from_cache=False, latency_ms=latency_ms, db_path=str(DB_PATH),
                        persona=result.persona, answer=result.answer,
                        text_refs=result.text_refs, image_refs=result.image_refs,
                        warnings=result.warnings, model="qwen2.5:3b"
                    )
                    return
    except KeyboardInterrupt:
        console.print("[warn]Cancelled.[/]")
        return
    except Exception as e:
        logging.exception("Generation failed")
        console.print(f"[error]Error:[/] {type(e).__name__}: {e}")
        return
