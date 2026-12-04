"""Hermetic tests for shared-console logging, live non-terminal fallback, and reference dedupe."""
from __future__ import annotations

import logging
import sqlite3
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from rich.console import Console
from rich.live import Live
from rich.text import Text
from rich.theme import Theme

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from cli_pkg.history_persist import persist_exchange, reset_conversation_id
from cli_pkg.logging_setup import configure_logging
from cli_pkg.render import render_references
from cli_pkg.theme import DEFAULT_THEME


class TestLoggingAndRefs(unittest.TestCase):
    """Verify log routing, mid-stream logging, non-terminal streaming, and ref dedupe."""

    def setUp(self):
        reset_conversation_id()
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.log_path = Path(self.tmp_dir.name) / "test.log"
        self.db_path = Path(self.tmp_dir.name) / "test.db"

    def tearDown(self):
        reset_conversation_id()
        root = logging.getLogger()
        for h in list(root.handlers):
            h.close()
        root.handlers.clear()
        self.tmp_dir.cleanup()

    def test_configure_logging_filters_httpx_keeps_app_logs_and_writes_both_to_file(self):
        """httpx INFO is dropped from console, app INFO appears once, and file gets both."""
        console = Console(record=True, width=100, theme=Theme(DEFAULT_THEME))
        configure_logging(console, "INFO", self.log_path)
        with Live(Text("working"), console=console, transient=True):
            logging.getLogger("httpx").info("HTTP Request: POST http://127.0.0.1:11434/api/chat")
            logging.getLogger("vashist.test").info("Indexing chunk batch")

        out = console.export_text()
        self.assertNotIn("HTTP Request:", out)
        self.assertEqual(out.count("Indexing chunk batch"), 1)
        file_text = self.log_path.read_text(encoding="utf-8")
        self.assertIn("HTTP Request:", file_text)
        self.assertIn("Indexing chunk batch", file_text)

    def test_streaming_with_mid_stream_log_prints_answer_once_without_partial_panel(self):
        """Log emitted mid-stream does not duplicate the answer or leave partial panels."""
        import cli_pkg.stream_render as sr

        buf = StringIO()
        console = Console(file=buf, theme=Theme(DEFAULT_THEME), width=80, height=12, force_terminal=True)
        configure_logging(console, "INFO", self.log_path)
        res = SimpleNamespace(persona="Prof", answer="Final complete answer.", text_refs=[], image_refs=[])

        def gen():
            yield ("token", "PARTIAL_ONLY ")
            logging.getLogger("vashist.stream").info("mid-stream notice")
            yield ("token", "REST")
            yield ("done", res)

        out_res = sr.stream_answer(console, gen())
        self.assertEqual(out_res, res)
        text = buf.getvalue()
        self.assertEqual(text.count("Final complete answer."), 1)
        self.assertNotIn("PARTIAL_ONLY", text)

    def test_non_terminal_console_skips_live_and_prints_answer_once(self):
        """When console.is_terminal is False, Live is never started and answer prints once."""
        import cli_pkg.stream_render as sr

        buf = StringIO()
        console = Console(file=buf, theme=Theme(DEFAULT_THEME), width=80, force_terminal=False)
        res = SimpleNamespace(persona="Prof", answer="Piped answer.", text_refs=[], image_refs=[])

        def gen():
            yield ("token", "Piped ")
            yield ("token", "answer.")
            yield ("done", res)

        with patch.object(sr, "Live", side_effect=AssertionError("Live must not start")):
            sr.stream_answer(console, gen())
        self.assertEqual(buf.getvalue().count("Piped answer."), 1)

    def test_dedupe_five_identical_url_references_display_and_db(self):
        """Five identical URL references render once and persist as one DB row."""
        url = "https://example.com/lemonade"
        buf = StringIO()
        console = Console(file=buf, theme=Theme(DEFAULT_THEME), width=100, force_terminal=False)
        render_references(console, [(url, None)] * 5, [])
        self.assertEqual(buf.getvalue().count(url), 1)

        persist_exchange(
            console, "q", answer="a", db_path=self.db_path,
            text_refs=[(url, None)] * 5, image_refs=[],
        )
        conn = sqlite3.connect(self.db_path)
        try:
            rows = conn.execute("SELECT location, page FROM message_references").fetchall()
        finally:
            conn.close()
        self.assertEqual(rows, [(url, None)])

    def test_dedupe_same_url_different_pages_keeps_both(self):
        """Same URL with different pages keeps both in first-seen order."""
        url = "https://example.com/guide"
        refs = [(url, 1), (url, 2), (url, 1)]
        buf = StringIO()
        console = Console(file=buf, theme=Theme(DEFAULT_THEME), width=100, force_terminal=False)
        render_references(console, refs, [])
        out = buf.getvalue()
        self.assertIn("Page:1", out)
        self.assertIn("Page:2", out)
        self.assertEqual(out.count(url), 2)

        persist_exchange(console, "q", answer="a", db_path=self.db_path, text_refs=refs, image_refs=[])
        conn = sqlite3.connect(self.db_path)
        try:
            rows = conn.execute("SELECT location, page FROM message_references ORDER BY id").fetchall()
        finally:
            conn.close()
        self.assertEqual(rows, [(url, 1), (url, 2)])


if __name__ == "__main__":
    unittest.main()
