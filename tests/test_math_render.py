"""Unit tests for cli_pkg.math_render.render_math."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from cli_pkg.math_render import render_math


class TestMathRender(unittest.TestCase):
    """Converter table, safety, code-skip, currency, and idempotence tests."""

    def test_converter_table(self):
        """Standard LaTeX math constructs convert cleanly to Unicode."""
        cases = [
            (r"$\alpha + \beta$", "[math]α + β[/math]"),
            (r"$x^2$", "[math]x²[/math]"),
            (r"$x_i$", "[math]xᵢ[/math]"),
            (r"$\sum_{i=1}^{n} x_i$", "[math]∑ᵢ₌₁ⁿ xᵢ[/math]"),
            (r"$\frac{a}{b}$", "[math]a/b[/math]"),
            (r"$\frac{a+b}{c+d}$", "[math](a+b)/(c+d)[/math]"),
            (r"$\sqrt{x}$", "[math]√x[/math]"),
            (r"$\sqrt{x+1}$", "[math]√(x+1)[/math]"),
            (r"\(\alpha + \beta\)", "[math]α + β[/math]"),
            (r"$\text{if } x > 0$", "[math]if  x > 0[/math]"),
            (r"$\left(\frac{a}{b}\right)$", "[math](a/b)[/math]"),
            (r"$\log(x)$", "[math]log(x)[/math]"),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(render_math(raw), expected)

    def test_display_math_indented_own_line(self):
        """Display math ($$...$$ and \\[...\\]) renders on its own indented line."""
        self.assertEqual(render_math("Before $$E = mc^2$$ after"), "Before\n  [math]E = mc²[/math]\nafter")
        self.assertEqual(render_math(r"Check \[E = mc^2\] done"), "Check\n  [math]E = mc²[/math]\ndone")
        self.assertEqual(render_math("$$E = mc^2$$"), "  [math]E = mc²[/math]")

    def test_mixed_equations_and_currency_unchanged(self):
        """Mixed equations convert while currency strings remain literal."""
        mixed = r"Given $\alpha > 0$ and $\frac{a}{b}$, total is $y_i$."
        self.assertEqual(render_math(mixed), "Given [math]α > 0[/math] and [math]a/b[/math], total is [math]yᵢ[/math].")
        self.assertEqual(render_math("It costs $5 and $10 today."), "It costs $5 and $10 today.")
        self.assertEqual(render_math("Spaced $ 5 + 1 $ not math"), "Spaced $ 5 + 1 $ not math")
        self.assertEqual(render_math("Trailing space $x $ not math"), "Trailing space $x $ not math")

    def test_unclosed_and_unknown_macros_safe(self):
        """Unclosed math while streaming and unknown macros remain unchanged."""
        self.assertEqual(render_math(r"Streaming $\frac{a"), r"Streaming $\frac{a")
        self.assertEqual(render_math(r"Display $$x^2"), r"Display $$x^2")
        self.assertEqual(render_math(r"$\foo$"), r"[math]\foo[/math]")
        self.assertEqual(render_math(r"$[bold]x$"), r"[math]\[bold]x[/math]")
        self.assertEqual(render_math(r"$A[0, 1]$"), "[math]A[0, 1][/math]")

    def test_code_fences_and_inline_code_untouched(self):
        """Fenced code blocks and inline code spans containing math are untouched."""
        inline = "Use `$x^2$` for inline and $\\alpha$ for math."
        self.assertEqual(render_math(inline), "Use `$x^2$` for inline and [math]α[/math] for math.")
        fenced = "```python\nx = '$x^2$'\n```\nThen $\\beta$."
        self.assertEqual(render_math(fenced), "```python\nx = '$x^2$'\n```\nThen [math]β[/math].")
        unclosed_fence = "```\n$x^2$"
        self.assertEqual(render_math(unclosed_fence), unclosed_fence)

    def test_idempotence_empty_and_very_long_input(self):
        """render_math is idempotent and handles empty and very long strings."""
        self.assertEqual(render_math(""), "")
        sample = r"Value $\alpha + \frac{a+b}{c+d}$ and $$E = mc^2$$ costs $5."
        once = render_math(sample)
        self.assertEqual(render_math(once), once)

        big = ("Compute $\\alpha_i + \\frac{a}{b}$ and costs $5. " * 400)
        res = render_math(big)
        self.assertIn("[math]αᵢ + a/b[/math]", res)
        self.assertIn("costs $5.", res)
        self.assertEqual(render_math(res), res)


if __name__ == "__main__":
    unittest.main()
