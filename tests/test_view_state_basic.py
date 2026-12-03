"""Unit tests for continue-chat /resume, /close alias, and unknown/ambiguous IDs."""
from __future__ import annotations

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

for _mod in [
    "chromadb", "ollama", "torch", "transformers", "tqdm",
    "langchain", "langchain_community", "langchain_core",
    "langchain_ollama", "langchain_text_splitters",
    "unstructured", "fitz", "pptx", "PIL", "requests", "pydantic_settings",
]:
    sys.modules.setdefault(_mod, MagicMock())
    for _sub in ["document_loaders", "document_loaders.PyMuPDFLoader"]:
        sys.modules.setdefault(f"{_mod}.{_sub}", MagicMock())

sys.modules.setdefault("config", MagicMock(get_settings=MagicMock(return_value=MagicMock(
    jina_api_key="", log_level="INFO", cache_ttl_seconds=300, log_file_name="logs.log"
))))
for _m in ["cache", "security", "embedding", "vector_storage",
           "retriever", "captioner", "chunking", "document_loader", "reranker"]:
    sys.modules.setdefault(_m, MagicMock())


class TestResumeAndClose(unittest.TestCase):
    def setUp(self):
        from cli_pkg.history_persist import reset_conversation_id
        reset_conversation_id()

    def tearDown(self):
        from cli_pkg.history_persist import reset_conversation_id
        reset_conversation_id()

    def test_resume_makes_chat_active_and_keeps_active_on_unknown_or_ambiguous(self):
        """/resume sets active chat and prints messages; unknown/ambiguous IDs keep current chat."""
        import cli_pkg.commands_resume as cr
        import cli_pkg.history as hist
        from cli_pkg.history import attach_sources, create_conversation, save_exchange
        from cli_pkg.history_persist import get_active_conversation_id, set_active_conversation_id
        from cli_pkg.theme import DEFAULT_THEME

        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "test.db"
            hist.init_db(db_path)
            conn = hist._connect(db_path)
            try:
                c1 = create_conversation(conn, "Chat One")
                save_exchange(conn, c1, "First Q", "First A", None, 0, 0, 100, [])
                attach_sources(conn, c1, ["docA.pdf"])
                c2 = create_conversation(conn, "Chat Two")
                save_exchange(conn, c2, "Second Q", "Second A", None, 0, 0, 100, [])
            finally:
                conn.close()

            buf = StringIO()
            console = Console(file=buf, theme=Theme(DEFAULT_THEME), width=120, force_terminal=False)
            with patch.object(hist, "DB_PATH", db_path):
                cr.cmd_resume(console, c1[:8])
                self.assertEqual(get_active_conversation_id(), c1)
                output = buf.getvalue()
                self.assertIn("First Q", output)
                self.assertIn("First A", output)
                self.assertIn("docA.pdf", output)

                cr.cmd_resume(console, "nonexistent")
                self.assertEqual(get_active_conversation_id(), c1)

                set_active_conversation_id(c2)
                with patch.object(cr, "_resolve_conv_id", return_value="ambiguous"):
                    cr.cmd_resume(console, "ab")
                self.assertEqual(get_active_conversation_id(), c2)

    def test_close_aliases_new_and_clears_active_chat(self):
        """/close aliases /new and leaves the current conversation."""
        from cli_pkg.dispatcher import handle
        from cli_pkg.history_persist import get_active_conversation_id, set_active_conversation_id
        from cli_pkg.theme import DEFAULT_THEME

        set_active_conversation_id("active-conv-123")
        console = MagicMock()
        keep, _ = handle(console, dict(DEFAULT_THEME), "/close")
        self.assertTrue(keep)
        self.assertIsNone(get_active_conversation_id())
