"""Unit tests for continuing resumed chats, /new, and /delete-chat."""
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


class TestContinueChatLifecycle(unittest.TestCase):
    def setUp(self):
        from cli_pkg.history_persist import reset_conversation_id
        reset_conversation_id()

    def tearDown(self):
        from cli_pkg.history_persist import reset_conversation_id
        reset_conversation_id()

    def test_resumed_conversation_receives_new_messages(self):
        """A resumed conversation becomes active and appends new exchanges with its scope."""
        import cli_pkg.history as hist
        from cli_pkg.history import attach_sources, create_conversation, load_conversation, save_exchange
        from cli_pkg.history_persist import persist_exchange, set_active_conversation_id
        from cli_pkg.scope import get_active_scope

        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "test.db"
            hist.init_db(db_path)
            conn = hist._connect(db_path)
            try:
                conv_id = create_conversation(conn, "Resumed Chat")
                save_exchange(conn, conv_id, "Q1", "A1", None, 0, 0, 50, [])
                attach_sources(conn, conv_id, ["doc1.pdf"])
            finally:
                conn.close()

            set_active_conversation_id(conv_id)
            with patch.object(hist, "DB_PATH", db_path):
                self.assertEqual(get_active_scope(db_path=db_path), ["doc1.pdf"])
                persist_exchange(MagicMock(), "Q2", answer="A2", db_path=db_path)

            conn = hist._connect(db_path)
            try:
                msgs = load_conversation(conn, conv_id)
                self.assertEqual([m["content"] for m in msgs], ["Q1", "A1", "Q2", "A2"])
                title = conn.execute("SELECT title FROM conversations WHERE id = ?", (conv_id,)).fetchone()[0]
                self.assertEqual(title, "Resumed Chat")
            finally:
                conn.close()

    def test_new_starts_separate_chat(self):
        """/new resets active conversation so the next question creates a separate chat."""
        import cli_pkg.history as hist
        from cli_pkg.commands_history import cmd_new
        from cli_pkg.history import attach_sources, create_conversation
        from cli_pkg.history_persist import get_active_conversation_id, persist_exchange, set_active_conversation_id
        from cli_pkg.scope import get_active_scope

        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "test.db"
            hist.init_db(db_path)
            conn = hist._connect(db_path)
            try:
                c1 = create_conversation(conn, "Chat 1")
                attach_sources(conn, c1, ["doc1.pdf"])
            finally:
                conn.close()

            set_active_conversation_id(c1)
            console = MagicMock()
            cmd_new(console, "")
            self.assertIsNone(get_active_conversation_id())
            self.assertEqual(get_active_scope(db_path=db_path), [])

            persist_exchange(console, "Fresh Q", answer="Fresh A", db_path=db_path)
            c2 = get_active_conversation_id()
            self.assertIsNotNone(c2)
            self.assertNotEqual(c2, c1)

    def test_delete_active_chat_clears_active_id(self):
        """/delete-chat on the active conversation deletes it and clears active ID."""
        import cli_pkg.commands_history as ch
        import cli_pkg.history as hist
        from cli_pkg.history import create_conversation
        from cli_pkg.history_persist import get_active_conversation_id, set_active_conversation_id

        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "test.db"
            hist.init_db(db_path)
            conn = hist._connect(db_path)
            try:
                conv_id = create_conversation(conn, "To Delete")
            finally:
                conn.close()

            set_active_conversation_id(conv_id)
            console = MagicMock()
            with patch.object(hist, "DB_PATH", db_path), \
                    patch.object(ch.Confirm, "ask", return_value=True):
                ch.cmd_delete_chat(console, conv_id[:8])

            self.assertIsNone(get_active_conversation_id())
            conn = hist._connect(db_path)
            try:
                row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
                self.assertIsNone(row)
            finally:
                conn.close()
