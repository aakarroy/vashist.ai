"""Tests for cmd_ask empty-scope handling and scope-isolated caching."""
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

from tests.test_generation_helpers import install_generation_mocks, restore_generation_mocks


class TestCommandsAskScope(unittest.TestCase):
    """Tests for empty-scope fallback and cross-scope cache isolation in cmd_ask."""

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

    def _fetch_messages(self) -> list[sqlite3.Row]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            return conn.execute("SELECT * FROM messages ORDER BY id").fetchall()
        finally:
            conn.close()

    def test_cmd_ask_empty_scope_skips_retrieval_and_prints_hint(self):
        """Empty scope prints hint, skips vector retrieval, and uses no-context fallback."""
        import cli_pkg.commands_ask as ca
        from cli_pkg.engine import ENGINE

        console = MagicMock()
        with patch.object(ca, "load_registry", return_value=[]), \
                patch.object(ca, "DB_PATH", self.db_path), \
                patch.object(ENGINE, "retriever") as mock_ret_fn, \
                patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.stream.return_value = iter([MagicMock(content="Fallback answer.")])
            ca.cmd_ask(console, "What is testing?")

        mock_ret_fn.assert_not_called()
        printed = " ".join(str(c) for c in console.print.call_args_list)
        self.assertIn("No sources attached to this chat", printed)
        self.assertEqual(self._fetch_messages()[1]["content"], "Fallback answer.")

    def test_cmd_ask_cache_isolated_across_scopes(self):
        """A chat without source A never receives an answer cached from a chat with source A."""
        import cli_pkg.commands_ask as ca
        from cli_pkg.engine import ENGINE
        from cli_pkg.history_persist import reset_conversation_id
        from cli_pkg.scope import attach_to_active_chat

        attach_to_active_chat(["a.pdf"], db_path=self.db_path)
        key_a = ENGINE.build_cache_key("Same question", ["a.pdf"])
        self.gen_mod.cached.set(key_a, "Answer from A")

        reset_conversation_id()
        console = MagicMock()
        with patch.object(ca, "load_registry", return_value=[{"path": "a.pdf", "source_key_tagged": True}]), \
                patch.object(ca, "DB_PATH", self.db_path), \
                patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.stream.return_value = iter([MagicMock(content="Unscoped fallback")])
            ca.cmd_ask(console, "Same question")

        rows = self._fetch_messages()
        self.assertEqual(rows[-1]["content"], "Unscoped fallback")
        self.assertEqual(rows[-1]["from_cache"], 0)
