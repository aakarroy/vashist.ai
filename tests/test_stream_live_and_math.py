"""Tests for live streaming order, clipping, raw-LaTeX storage, and math theme."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

from rich.console import Console
from rich.theme import Theme

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from tests.test_generation_helpers import install_generation_mocks, restore_generation_mocks


def _make_fake_widgets(timeline: list[str], updates: list[str]):
    """Build FakeStatus and FakeLive classes recording lifecycle events."""
    class _FakeStatus:
        def start(self):
            timeline.append("status_start")

        def stop(self):
            timeline.append("status_stop")

    class _FakeLive:
        def __init__(self, renderable, **_kwargs):
            self._renderable = renderable

        def start(self):
            timeline.append("live_start")

        def update(self, renderable):
            timeline.append("live_update")
            updates.append(str(renderable.renderable.plain))

        def stop(self):
            timeline.append("live_stop")

    return _FakeStatus, _FakeLive


class TestStreamLiveAndMath(unittest.TestCase):
    """Verify live update ordering, height clipping, raw storage, and math theme."""

    @classmethod
    def setUpClass(cls):
        cls._saved, cls.gen_mod = install_generation_mocks()

    @classmethod
    def tearDownClass(cls):
        restore_generation_mocks(cls._saved)

    def setUp(self):
        from cli_pkg.history_persist import reset_conversation_id

        reset_conversation_id()
        self.gen_mod.cached._cache.clear()
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test.db"

    def tearDown(self):
        from cli_pkg.history_persist import reset_conversation_id

        reset_conversation_id()
        self.tmp_dir.cleanup()

    def test_streaming_order_stops_spinner_updates_live_and_prints_final_once(self):
        """Spinner stops before Live starts; updates run before done; final prints once."""
        import cli_pkg.stream_render as sr
        from cli_pkg.theme import DEFAULT_THEME

        timeline, updates = [], []
        FakeStatus, FakeLive = _make_fake_widgets(timeline, updates)
        buf = StringIO()
        console = Console(file=buf, theme=Theme(DEFAULT_THEME), width=80, height=12, force_terminal=True)
        final_res = self.gen_mod.AnswerResult("Prof", "Validated $\\alpha + \\beta$", [("doc.pdf", 2)], [], [])

        def slow_gen():
            yield ("persona", "Prof")
            for tok in ("Line1\nLine2\nLine3\nLine4\n", "Line5\nLine6\nLine7\n", "Line8 $\\alpha$"):
                timeline.append("yield_token")
                yield ("token", tok)
            timeline.append("yield_done")
            yield ("done", final_res)

        with patch.object(console, "status", return_value=FakeStatus()), patch.object(sr, "Live", FakeLive):
            res = sr.stream_answer(console, slow_gen(), query="What?")

        self.assertEqual(res, final_res)
        self.assertLess(timeline.index("status_stop"), timeline.index("live_start"))
        self.assertLess(timeline.index("live_update"), timeline.index("yield_done"))
        self.assertEqual(len(updates), 3)
        self.assertLessEqual(len(updates[-1].splitlines()), 6)
        self.assertEqual(buf.getvalue().count("Validated α + β"), 1)
        self.assertIn("doc.pdf Page:2", buf.getvalue())

    def test_raw_latex_stored_in_db_and_cache_while_displayed_as_unicode(self):
        """DB and cache store raw LaTeX while display and /resume render Unicode math."""
        import cli_pkg.commands_ask as ca
        import cli_pkg.commands_resume as cr
        import cli_pkg.history as hist
        from cli_pkg.engine import ENGINE
        from cli_pkg.scope import attach_to_active_chat
        from cli_pkg.theme import DEFAULT_THEME

        raw_ans = r"Formula: $\alpha + \beta$ and $$\frac{a}{b}$$"
        attach_to_active_chat(["doc.pdf"], db_path=self.db_path)
        mock_ret = MagicMock()
        mock_ret.retrieve.return_value = {"texts": [{"content": "ctx", "metadata": {"source": "doc.pdf", "page": 1}}], "images": []}
        buf = StringIO()
        console = Console(file=buf, theme=Theme(DEFAULT_THEME), width=90, force_terminal=False)
        with patch.object(ca, "load_registry", return_value=[{"path": "doc.pdf", "source_key_tagged": True}]), \
                patch.object(ca, "DB_PATH", self.db_path), patch.object(ENGINE, "retriever", return_value=mock_ret), \
                patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [MagicMock(content='{"queries": ["q1", "q2"]}'), MagicMock(content="Prof")]
            mock_llm.stream.return_value = iter([MagicMock(content="Formula: $\\alpha + \\beta$ "), MagicMock(content=r"and $$\frac{a}{b}$$")])
            ca.cmd_ask(console, "Show formula")

        self.assertEqual(self.gen_mod.cached.get(ENGINE.build_cache_key("Show formula", ["doc.pdf"])), raw_ans)
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            conv_id = conn.execute("SELECT id FROM conversations").fetchone()["id"]
            self.assertEqual(conn.execute("SELECT content FROM messages WHERE role = 'assistant'").fetchone()["content"], raw_ans)
        finally:
            conn.close()

        self.assertIn("α + β", buf.getvalue())
        res_buf = StringIO()
        with patch.object(hist, "DB_PATH", self.db_path):
            cr.cmd_resume(Console(file=res_buf, theme=Theme(DEFAULT_THEME), width=90, force_terminal=False), conv_id[:8])
        self.assertIn("α + β", res_buf.getvalue())
        self.assertIn("a/b", res_buf.getvalue())

    def test_math_theme_key_exists_validates_and_changes_via_theme_cmd(self):
        """DEFAULT_THEME has valid 'math' key and /theme math updates and persists it."""
        import cli_pkg.theme as th
        from cli_pkg.dispatcher import cmd_theme

        self.assertIn("math", th.DEFAULT_THEME)
        self.assertTrue(th._valid(th.DEFAULT_THEME["math"]))
        tmp_theme = Path(self.tmp_dir.name) / "theme.json"
        with patch.object(th, "THEME_FILE", tmp_theme):
            updated = cmd_theme(MagicMock(), dict(th.DEFAULT_THEME), "math bold magenta")
            self.assertEqual(updated["math"], "bold magenta")
            self.assertEqual(th.load_theme()["math"], "bold magenta")

    def test_live_and_status_stop_cleanly_on_interrupt(self):
        """KeyboardInterrupt mid-stream stops Live without printing final answer."""
        import cli_pkg.stream_render as sr
        from cli_pkg.theme import DEFAULT_THEME

        timeline, updates = [], []
        FakeStatus, FakeLive = _make_fake_widgets(timeline, updates)
        buf = StringIO()
        console = Console(file=buf, theme=Theme(DEFAULT_THEME), width=80, height=12, force_terminal=True)

        def interrupted_gen():
            yield ("token", "partial")
            raise KeyboardInterrupt

        with patch.object(console, "status", return_value=FakeStatus()), patch.object(sr, "Live", FakeLive):
            with self.assertRaises(KeyboardInterrupt):
                sr.stream_answer(console, interrupted_gen())

        self.assertIn("status_stop", timeline)
        self.assertIn("live_stop", timeline)
        self.assertNotIn("partial", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
