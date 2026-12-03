"""Command handler for /ask and plain-text queries."""
from __future__ import annotations

import logging
import time

from cli_pkg.engine import ENGINE
from cli_pkg.history import DB_PATH
from cli_pkg.history_persist import persist_exchange
from cli_pkg.registry import load_registry, save_registry
from cli_pkg.render import render_answer
from cli_pkg.scope import get_active_scope


def _ensure_backfill() -> None:
    """Run one-time source_key metadata backfill if registry has untagged sources."""
    registry = load_registry()
    if any(not s.get("source_key_tagged") for s in registry):
        if ENGINE.backfill_source_keys(registry):
            save_registry(registry)


def _run_stream(console, query: str, sources: list[str]) -> None:
    """Execute scoped streaming generation, render answer, and persist on done."""
    start_time = time.perf_counter()
    try:
        with console.status("[accent]Thinking...[/]"):
            for event_type, content in ENGINE.stream_answer(query, sources=sources):
                if event_type == "persona":
                    console.print(f"[persona]Acting as {content}[/]")
                elif event_type == "done":
                    latency_ms = int((time.perf_counter() - start_time) * 1000)
                    render_answer(console, content.answer, query=query)
                    persist_exchange(
                        console, query, content.answer,
                        from_cache=False, latency_ms=latency_ms, db_path=str(DB_PATH),
                        persona=content.persona, answer=content.answer,
                        text_refs=content.text_refs, image_refs=content.image_refs,
                        warnings=content.warnings, model="qwen2.5:3b",
                    )
                    return
    except KeyboardInterrupt:
        console.print("[warn]Cancelled.[/]")
    except Exception as e:
        logging.exception("Generation failed")
        console.print(f"[error]Error:[/] {type(e).__name__}: {e}")


def cmd_ask(console, query: str) -> None:
    """Mask PII, check scoped cache, run scoped generation, render and persist."""
    query = query.strip()
    if not query:
        console.print("[warn]Usage:[/] /ask <question>   (or just type your question)")
        return

    _ensure_backfill()
    sources = get_active_scope(db_path=DB_PATH)
    if not sources:
        console.print("[warn]No sources attached to this chat. Use /add or /scope add.[/]")

    from cache import cached
    from security import PIIDetector

    detector = PIIDetector()
    if detector.detect(query):
        console.print("[warn]PII detected in your query; masking before processing.[/]")
        query = detector.mask(query)

    hit = cached.get(ENGINE.build_cache_key(query, sources))
    if hit:
        render_answer(console, str(hit), query=query, cached=True)
        persist_exchange(console, query, answer_text=str(hit), from_cache=True, latency_ms=None, db_path=str(DB_PATH))
        return
    _run_stream(console, query, sources)
