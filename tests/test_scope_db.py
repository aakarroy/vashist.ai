"""Unit tests for lazy chats, title updates, startup purge, /history, and cascade."""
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


class TestScopeDatabase(unittest.TestCase):
    def setUp(self):
        from cli_pkg.history_persist import reset_conversation_id

        reset_conversation_id()
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test.db"

    def tearDown(self):
        from cli_pkg.history_persist import reset_conversation_id

        reset_conversation_id()
        self.tmp_dir.cleanup()

    def test_lazy_chat_created_with_new_chat_title_and_updated_on_first_question(self):
        """Attaching a source creates 'New chat'; first question renames it to first 60 chars."""
        import cli_pkg.history as hist
        from cli_pkg.history_persist import get_active_conversation_id, persist_exchange
        from cli_pkg.scope import attach_to_active_chat

        attach_to_active_chat(["doc1.pdf"], db_path=self.db_path)
        conv_id = get_active_conversation_id()
        self.assertIsNotNone(conv_id)

        conn = hist._connect(self.db_path)
        try:
            row = conn.execute("SELECT title FROM conversations WHERE id = ?", (conv_id,)).fetchone()
            self.assertEqual(row["title"], "New chat")
        finally:
            conn.close()

        long_q = "A" * 80
        persist_exchange(MagicMock(), long_q, answer="Reply", db_path=self.db_path)
        conn = hist._connect(self.db_path)
        try:
            row = conn.execute("SELECT title FROM conversations WHERE id = ?", (conv_id,)).fetchone()
            self.assertEqual(row["title"], "A" * 60)
        finally:
            conn.close()

    def test_purge_empty_on_startup_removes_zero_message_chats_only(self):
        """purge_empty_on_startup deletes 0-message chats and keeps non-empty ones."""
        import cli_pkg.history as hist
        from cli_pkg.history import create_conversation, save_exchange
        from cli_pkg.history_persist import purge_empty_on_startup

        hist.init_db(self.db_path)
        conn = hist._connect(self.db_path)
        try:
            empty_id = create_conversation(conn, "New chat")
            kept_id = create_conversation(conn, "Kept chat")
            save_exchange(conn, kept_id, "Q", "A", None, 0, 0, 10, [])
        finally:
            conn.close()

        deleted = purge_empty_on_startup(db_path=self.db_path)
        self.assertEqual(deleted, 1)

        conn = hist._connect(self.db_path)
        try:
            ids = [r[0] for r in conn.execute("SELECT id FROM conversations").fetchall()]
            self.assertEqual(ids, [kept_id])
            self.assertNotIn(empty_id, ids)
        finally:
            conn.close()

    def test_history_hides_empty_chats_and_shows_source_counts(self):
        """list_conversations excludes 0-message chats and returns source_count."""
        import cli_pkg.history as hist
        from cli_pkg.history import attach_sources, create_conversation, list_conversations, save_exchange

        hist.init_db(self.db_path)
        conn = hist._connect(self.db_path)
        try:
            create_conversation(conn, "Empty chat")
            c2 = create_conversation(conn, "Populated chat")
            save_exchange(conn, c2, "Q", "A", None, 0, 0, 10, [])
            attach_sources(conn, c2, ["a.pdf", "b.pdf"])

            rows = list_conversations(conn)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["id"], c2)
            self.assertEqual(rows[0]["message_count"], 2)
            self.assertEqual(rows[0]["source_count"], 2)
        finally:
            conn.close()

    def test_delete_conversation_cascades_conversation_sources(self):
        """Deleting a conversation cascades to its conversation_sources rows."""
        import cli_pkg.history as hist
        from cli_pkg.history import attach_sources, create_conversation, delete_conversation

        hist.init_db(self.db_path)
        conn = hist._connect(self.db_path)
        try:
            c1 = create_conversation(conn, "Chat")
            attach_sources(conn, c1, ["a.pdf", "b.pdf"])
            self.assertTrue(delete_conversation(conn, c1))
            left = conn.execute("SELECT COUNT(*) FROM conversation_sources WHERE conversation_id = ?", (c1,)).fetchone()[0]
            self.assertEqual(left, 0)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
