"""Rich rendering helpers: answer panel, math styling, tables, banner."""
from __future__ import annotations

import re

from rich.markdown import Markdown
from rich.panel import Panel
from rich.segment import Segment
from rich.text import Text

from cli_pkg.math_render import render_math

_MATH_TAG_RE = re.compile(r"(\[math\].*?\[/math\])", re.DOTALL)


def rich_math_text(rendered: str, style: str = "answer") -> Text:
    """Build a Rich Text from *rendered* (with [math]...[/math] spans) safely."""
    out = Text(style=style)
    for part in _MATH_TAG_RE.split(rendered):
        if part.startswith("[math]") and part.endswith("[/math]"):
            out.append_text(Text.from_markup(part, style=style))
        elif part:
            out.append(part, style=style)
    return out


def _emit_math_segment(seg: Segment, parts: dict[str, str], token_re: re.Pattern, math_style):
    """Yield Segment slices replacing sentinels with styled math text."""
    for chunk in token_re.split(seg.text):
        if chunk in parts:
            yield Segment(parts[chunk], (seg.style + math_style) if seg.style else math_style)
        if chunk not in parts and chunk:
            yield Segment(chunk, seg.style, seg.control)


class _MathMarkdown:
    """Markdown renderable that applies theme 'math' style to [math]...[/math] spans."""

    def __init__(self, rendered: str) -> None:
        self.rendered = rendered

    def __rich_console__(self, console, options):
        parts: dict[str, str] = {}
        tag = "VASHISTMATH"
        while tag in self.rendered:
            tag += "X"

        def _repl(m: re.Match) -> str:
            key = f"{tag}{len(parts)}END"
            parts[key] = m.group(1).replace("\\[", "[")
            return key

        clean = re.sub(r"\[math\](.*?)\[/math\]", _repl, self.rendered, flags=re.DOTALL)
        clean = re.sub(
            rf"(?m)^  ({tag}\d+END)$",
            lambda m: f"\n\u00a0\u00a0{m.group(1)}\n",
            clean,
        )
        math_style = console.get_style("math")
        token_re = re.compile(rf"({tag}\d+END)")
        for seg in console.render(Markdown(clean), options):
            if tag not in seg.text:
                yield seg
                continue
            yield from _emit_math_segment(seg, parts, token_re, math_style)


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


def render_references(console, text_refs: list, image_refs: list) -> None:
    """Print deduplicated text and image references using named theme styles."""
    unique_texts = list(dict.fromkeys(text_refs or []))
    unique_images = list(dict.fromkeys(image_refs or []))
    if unique_texts:
        console.print("[accent]References[/]")
        for path, page in unique_texts:
            page_str = f" Page:{page}" if page is not None else ""
            console.print(f"  [refs]{path}{page_str}[/]")
    if unique_images:
        console.print("[accent]Visual references[/]")
        for uri in unique_images:
            console.print(f"  [refs]- Image Path: {uri}[/]")


def render_answer(console, text: str, query: str = "", cached: bool = False) -> None:
    """Render a parsed response with Rich Markdown and Unicode math styling."""
    persona, body, refs, visuals = _split_output(text)
    if query:
        console.print(Panel(Text(query, style="prompt"), title="[accent]Query[/]", border_style="prompt", padding=(0, 1)))
    if persona:
        console.print(Text(persona, style="persona"))
    display_body = render_math(body or "(empty response)")
    console.print(Panel(
        _MathMarkdown(display_body),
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


_BANNER_ART = r"""
██╗   ██╗ █████╗ ███████╗██╗  ██╗██╗███████╗████████╗
██║   ██║██╔══██╗██╔════╝██║  ██║██║██╔════╝╚══██╔══╝
██║   ██║███████║███████╗███████║██║███████╗   ██║
╚██╗ ██╔╝██╔══██║╚════██║██╔══██║██║╚════██║   ██║
 ╚████╔╝ ██║  ██║███████║██║  ██║██║███████║   ██║ 
  ╚═══╝  ╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝╚═╝╚══════╝   ╚═╝
""".strip("\n")


def banner(console, n: int) -> None:
    """Print the startup ASCII banner with source count."""
    sub = f"Local RAG study companion   |   {n} source{'s' if n != 1 else ''} indexed   |   /help"
    console.print(Text(_BANNER_ART, style="banner"))
    console.print(Text(sub, style="muted"))
