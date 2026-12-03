"""Tests for cmd_ask streaming, cached answers, Ctrl+C, and error handling."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from tests.test_generation_helpers import (
    install_generation_mocks,
    make_mock_retriever,
    restore_generation_mocks,
)


class TestCommandsAskStream(unittest.TestCase):
    """Tests for cmd_ask streaming, cache hit, Ctrl+C, and mid-stream exceptions."""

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
        self.mock_retriever = make_mock_retriever()

    def tearDown(self):
        from cli_pkg.history_persist import reset_conversation_id

        reset_conversation_id()
        self.tmp_dir.cleanup()

    def _fetch_messages(self) -> list[sqlite3.Row]:
        if not self.db_path.exists():
            return []
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            return conn.execute("SELECT * FROM messages ORDER BY id").fetchall()
        finally:
            conn.close()

    def test_cmd_ask_streams_renders_and_saves_once(self):
        """cmd_ask with streamed answer renders and saves once (from_cache=0, int latency)."""
        import cli_pkg.commands_ask as ca
        from cli_pkg.engine import ENGINE
        from cli_pkg.scope import attach_to_active_chat

        attach_to_active_chat(["doc.pdf"], db_path=self.db_path)
        result = self.gen_mod.AnswerResult(
            persona="Expert", answer="Streamed answer.",
            text_refs=[("doc.pdf", 1)], image_refs=[], warnings=[],
        )
        events = [("persona", "Expert"), ("token", "Streamed "), ("token", "answer."), ("done", result)]
        console = MagicMock()

        with patch.object(ca, "load_registry", return_value=[{"path": "doc.pdf", "source_key_tagged": True}]), \
                patch.object(ca, "DB_PATH", self.db_path), \
                patch.object(ENGINE, "retriever", return_value=self.mock_retriever), \
                patch.object(self.gen_mod, "stream_answer", return_value=iter(events)) as mock_stream:
            ca.cmd_ask(console, "What is streaming?")

        mock_stream.assert_called_once_with(self.mock_retriever, "What is streaming?", sources=["doc.pdf"])
        self.assertIn("Acting as Expert", " ".join(str(c) for c in console.print.call_args_list))
        rows = self._fetch_messages()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["from_cache"], 0)
        self.assertIsInstance(rows[1]["latency_ms"], int)

    def test_cmd_ask_cached_answer_no_stream(self):
        """cmd_ask with scoped cached answer does not stream and saves from_cache=1."""
        import cli_pkg.commands_ask as ca
        from cli_pkg.engine import ENGINE
        from cli_pkg.scope import attach_to_active_chat

        attach_to_active_chat(["doc.pdf"], db_path=self.db_path)
        key = ENGINE.build_cache_key("What is testing?", ["doc.pdf"])
        self.gen_mod.cached.set(key, "Cached answer")
        console = MagicMock()
        with patch.object(ca, "load_registry", return_value=[{"path": "doc.pdf", "source_key_tagged": True}]), \
                patch.object(ca, "DB_PATH", self.db_path), \
                patch.object(self.gen_mod, "stream_answer") as mock_stream:
            ca.cmd_ask(console, "What is testing?")

        mock_stream.assert_not_called()
        rows = self._fetch_messages()
        self.assertEqual(rows[1]["content"], "Cached answer")
        self.assertEqual(rows[1]["from_cache"], 1)

    def test_cmd_ask_ctrl_c_cancels_without_saving_or_caching(self):
        """KeyboardInterrupt mid-stream prints Cancelled, saves nothing, caches nothing."""
        import cli_pkg.commands_ask as ca
        from cli_pkg.engine import ENGINE
        from cli_pkg.scope import attach_to_active_chat

        attach_to_active_chat(["doc.pdf"], db_path=self.db_path)

        def interrupted_stream(_ret, _q, sources=None):
            yield ("persona", "Expert")
            yield ("token", "First ")
            raise KeyboardInterrupt()

        console = MagicMock()
        with patch.object(ca, "load_registry", return_value=[{"path": "doc.pdf", "source_key_tagged": True}]), \
                patch.object(ca, "DB_PATH", self.db_path), \
                patch.object(ENGINE, "retriever", return_value=self.mock_retriever), \
                patch.object(self.gen_mod, "stream_answer", side_effect=interrupted_stream), \
                patch.object(self.gen_mod.cached, "set") as mock_cache_set:
            ca.cmd_ask(console, "CtrlC test query")

        self.assertIn("Cancelled", " ".join(str(c) for c in console.print.call_args_list))
        mock_cache_set.assert_not_called()
        self.assertEqual(self._fetch_messages(), [])

    def test_cmd_ask_mid_stream_exception_no_save_no_cache_no_query_in_logs(self):
        """Mid-stream exception prints short error, saves/caches nothing, logs no query text."""
        import cli_pkg.commands_ask as ca
        from cli_pkg.engine import ENGINE
        from cli_pkg.scope import attach_to_active_chat

        attach_to_active_chat(["doc.pdf"], db_path=self.db_path)
        distinctive_query = "DISTINCTIVE_ASK_QUERY_98765"

        def failing_stream(_ret, _q, sources=None):
            yield ("persona", "Expert")
            yield ("token", "Partial ")
            raise RuntimeError("Ollama connection lost")

        console = MagicMock()
        with patch.object(ca, "load_registry", return_value=[{"path": "doc.pdf", "source_key_tagged": True}]), \
                patch.object(ca, "DB_PATH", self.db_path), \
                patch.object(ENGINE, "retriever", return_value=self.mock_retriever), \
                patch.object(self.gen_mod, "stream_answer", side_effect=failing_stream), \
                patch.object(self.gen_mod.cached, "set") as mock_cache_set, \
                self.assertLogs(level="DEBUG") as cm:
            ca.cmd_ask(console, distinctive_query)

        printed = " ".join(str(c) for c in console.print.call_args_list)
        self.assertIn("Error:", printed)
        self.assertIn("RuntimeError", printed)
        mock_cache_set.assert_not_called()
        self.assertEqual(self._fetch_messages(), [])
        for record in cm.records:
            self.assertNotIn(distinctive_query, record.getMessage())
