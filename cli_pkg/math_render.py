"""LaTeX-to-Unicode math conversion for display rendering."""
from __future__ import annotations

import re

import unicodeit
from rich.markup import escape

_MACRO_MAP = {
    "\\dots": "…", "\\qquad": "  ", "\\quad": " ", "\\,": " ", "\\:": " ", "\\;": " ", "\\!": "",
    "\\lvert": "|", "\\rvert": "|", "\\lVert": "‖", "\\rVert": "‖", "\\{": "{", "\\}": "}", "\\%": "%", "\\&": "&",
}
_FUNC_RE = re.compile(
    r"\\(softmax|sigmoid|relu|arcsin|arccos|arctan|sinh|cosh|tanh|log|ln|exp|sin|cos|tan|cot|sec|csc|max|min|sup|inf|lim|arg|det|dim|gcd|Pr)(?![A-Za-z])"
)
_LR_RE = re.compile(r"\\(?:left|right)(?![A-Za-z])\.?")
_FRAC_RE = re.compile(r"\\(?:d|t)?frac(?![A-Za-z])")
_TEXT_MACRO_RE = re.compile(r"\\(?:text|textbf|textit|operatorname)(?![A-Za-z])")
_INLINE_CODE_RE = re.compile(r"(`+)([^`\n]+?)\1")
_SINGLE_TOKEN_RE = re.compile(r"^[^\s+\-*/=<>^_,;:|&!()\[\]{}]+$")


def _read_braced(text: str, pos: int) -> tuple[str, int] | None:
    """Read a balanced {...} group starting at *pos*, or return None."""
    while pos < len(text) and text[pos] in " \t":
        pos += 1
    if pos >= len(text) or text[pos] != "{":
        return None
    depth, start = 0, pos + 1
    for i in range(pos, len(text)):
        depth += 1 if text[i] == "{" else (-1 if text[i] == "}" else 0)
        if depth == 0:
            return text[start:i], i + 1
    return None


def _wrap_part(part: str) -> str:
    """Wrap *part* in parentheses unless it is a single token."""
    s = part.strip()
    if not s or _SINGLE_TOKEN_RE.match(s) or (s.startswith("(") and s.endswith(")")):
        return s
    return f"({s})"


def _replace_fracs(expr: str) -> str:
    """Convert \\frac{a}{b}, \\dfrac{a}{b}, \\tfrac{a}{b} recursively."""
    out, i = [], 0
    while i < len(expr):
        m = _FRAC_RE.match(expr, i)
        first = _read_braced(expr, m.end()) if m else None
        second = _read_braced(expr, first[1]) if first else None
        if not second:
            out.append(expr[i])
            i += 1
            continue
        out.append(f"{_wrap_part(_convert_latex(first[0]))}/{_wrap_part(_convert_latex(second[0]))}")
        i = second[1]
    return "".join(out)


def _replace_sqrts(expr: str) -> str:
    """Convert \\sqrt{x} and \\sqrt[n]{x} recursively."""
    out, i = [], 0
    while i < len(expr):
        if not expr.startswith("\\sqrt", i) or (i + 5 < len(expr) and expr[i + 5].isalpha()):
            out.append(expr[i])
            i += 1
            continue
        pos, root_prefix = i + 5, ""
        if pos < len(expr) and expr[pos] == "[" and "]" in expr[pos + 1 :]:
            end_br = expr.find("]", pos + 1)
            root_prefix = unicodeit.replace(f"^{{{expr[pos + 1:end_br]}}}")
            pos = end_br + 1
        arg = _read_braced(expr, pos)
        if not arg:
            out.append(expr[i])
            i += 1
            continue
        out.append(f"{root_prefix}√{_wrap_part(_convert_latex(arg[0]))}")
        i = arg[1]
    return "".join(out)


def _stash(saved: list[str], val: str) -> str:
    """Store literal string in *saved* and return a placeholder."""
    saved.append(val)
    return f"\x01T{len(saved) - 1}\x01"

def _protect_text_macros(expr: str, saved: list[str]) -> str:
    """Replace \\text{...} and \\operatorname{...} with safe placeholders."""
    out, i = [], 0
    while i < len(expr):
        m = _TEXT_MACRO_RE.match(expr, i)
        arg = _read_braced(expr, m.end()) if m else None
        if not arg:
            out.append(expr[i])
            i += 1
            continue
        out.append(_stash(saved, arg[0]))
        i = arg[1]
    return "".join(out)

def _convert_latex(expr: str) -> str:
    """Convert one LaTeX math expression to Unicode."""
    saved: list[str] = []
    s = _LR_RE.sub("", expr.strip())
    s = _protect_text_macros(s, saved)
    s = _FUNC_RE.sub(lambda m: _stash(saved, m.group(1)), s)
    s = _replace_sqrts(_replace_fracs(s))
    for k, v in _MACRO_MAP.items():
        s = s.replace(k, v)
    s = unicodeit.replace(s)
    for idx, val in enumerate(saved):
        s = s.replace(f"\x01T{idx}\x01", val)
    return s.strip()


def _find_closing_dollar(text: str, start: int) -> int:
    """Find closing single '$' on the same line, or return -1."""
    i = start
    while i < len(text) and text[i] != "\n":
        if text[i] == "\\" and i + 1 < len(text):
            i += 2
            continue
        if text[i] == "$" and (i + 1 >= len(text) or text[i + 1] != "$"):
            if not text[i - 1].isspace() and (i + 1 >= len(text) or not text[i + 1].isdigit()):
                return i
        i += 1
    return -1


def _consume_skip(text: str, i: int, out: list[str]) -> int | None:
    """Consume fenced code, inline code, or [math] span if present at *i*."""
    if text.startswith(("```", "~~~"), i):
        c = text.find(text[i : i + 3], i + 3)
        end = len(text) if c == -1 else c + 3
    elif text[i] == "`":
        m = _INLINE_CODE_RE.match(text, i)
        end = m.end() if m else i + 1
    elif text.startswith("[math]", i):
        c = text.find("[/math]", i + 6)
        end = i + 6 if c == -1 else c + 7
    else:
        return None
    out.append(text[i:end])
    return end

def _format_display(out: list[str], text: str, end: int, converted: str) -> int:
    """Append converted display math on its own indented line and return next index."""
    while out and out[-1] in (" ", "\t"):
        out.pop()
    pre = "" if (not out or out[-1].endswith("\n")) else "\n"
    suf = "" if (end >= len(text) or text[end] == "\n") else "\n"
    out.append(f"{pre}  [math]{escape(converted)}[/math]{suf}")
    while suf and end < len(text) and text[end] in (" ", "\t"):
        end += 1
    return end


def _step_token(text: str, i: int, out: list[str]) -> int:
    """Consume one code, math, or literal token at *i* and return next index."""
    n = len(text)
    if (skipped := _consume_skip(text, i, out)) is not None:
        return skipped
    for open_d, close_d, is_disp in (("$$", "$$", True), ("\\[", "\\]", True), ("\\(", "\\)", False)):
        if text.startswith(open_d, i):
            close = text.find(close_d, i + len(open_d))
            if close == -1:
                out.append(text[i:])
                return n
            conv = _convert_latex(text[i + len(open_d) : close])
            end = close + len(close_d)
            if is_disp:
                return _format_display(out, text, end, conv)
            out.append(f"[math]{escape(conv)}[/math]")
            return end
    if text[i] == "$" and (i == 0 or text[i - 1] != "\\") and i + 1 < n and not text[i + 1].isspace():
        close = _find_closing_dollar(text, i + 1)
        if close != -1:
            out.append(f"[math]{escape(_convert_latex(text[i + 1 : close]))}[/math]")
            return close + 1
    out.append(text[i])
    return i + 1


def render_math(text: str) -> str:
    """Convert LaTeX math spans in *text* to Rich-safe Unicode math."""
    if not text:
        return text
    try:
        out: list[str] = []
        i, n = 0, len(text)
        while i < n:
            i = _step_token(text, i, out)
        return "".join(out)
    except Exception:
        return text
