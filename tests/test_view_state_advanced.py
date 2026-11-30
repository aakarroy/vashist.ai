"""Unit tests for advanced view state (database operations)."""
from __future__ import annotations

import sqlite3
import unittest
from unittest.mock import MagicMock
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# Mock heavy dependencies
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
for _m in ["cache", "security", "generation", "embedding", "vector_storage",
           "retriever", "captioner", "chunking", "document_loader"]:
    sys.modules.setdefault(_m, MagicMock())


def _make_test_conn():
    """Create a fresh test connection with migrations applied."""
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.row_factory = sqlite3.Row
    from cli_pkg.migrations import migrate
    migrate(conn)
    return conn


class TestViewStateAdvanced(unittest.TestCase):
    def setUp(self):
        from cli_pkg.view_state import clear_view
        clear_view()

    def test_resumed_conversation_never_gets_new_messages(self):
        """Test that the resumed conversation never gets new messages."""
        from cli_pkg.view_state import set_active_view, get_active_view
        from cli_pkg.history_persist import get_or_create_conversation_id, reset_conversation_id
        from cli_pkg.history import create_conversation
        import sqlite3

        reset_conversation_id()

        # Create a test connection
        conn = sqlite3.connect(":memory:")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.row_factory = sqlite3.Row
        from cli_pkg.migrations import migrate
        migrate(conn)

        # Create a conversation and set it as active view
        conv_id = create_conversation(conn, "Test Conversation")
        from cli_pkg.view_state import set_active_view
        set_active_view(conv_id)

        # Mock console
        console = MagicMock()

        # Try to get_or_create_conversation_id - should return the active view's ID
        # but NOT create a new one or add messages to it
        import cli_pkg.history_persist as hp
        original_get_conn = hp._get_conn
        hp._get_conn = lambda db_path=None: conn

        try:
            # This should return the active view's conv_id, not create a new one
            returned_id = get_or_create_conversation_id(console, "New question", db_path=":memory:")
            self.assertEqual(returned_id, conv_id)

            # Verify no new conversation was created
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM conversations")
            count = cursor.fetchone()[0]
            self.assertEqual(count, 1)  # Only the original conversation
        finally:
            hp._get_conn = original_get_conn
            conn.close()

    def test_new_leaves_view(self):
        """Test that /new leaves the view."""
        from cli_pkg.view_state import set_active_view, is_in_view, get_active_view
        from cli_pkg.commands_history import cmd_new
        from cli_pkg.history_persist import reset_conversation_id

        reset_conversation_id()
        from cli_pkg.view_state import set_active_view
        set_active_view("test-conv-id")
        self.assertTrue(is_in_view())

        console = MagicMock()
        from cli_pkg.commands_history import cmd_new
        cmd_new(console, "")

        self.assertFalse(is_in_view())
        self.assertIsNone(get_active_view())
        console.print.assert_called()

    def test_delete_chat_leaves_view(self):
        """Test that /delete-chat on the open conversation leaves the view."""
        from cli_pkg.view_state import set_active_view, is_in_view, get_active_view
        from cli_pkg.commands_history import cmd_delete_chat
        from cli_pkg.history import create_conversation
        import sqlite3

        # Create a test connection
        conn = sqlite3.connect(":memory:")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.row_factory = sqlite3.Row
        from cli_pkg.migrations import migrate
        migrate(conn)

        conv_id = create_conversation(conn, "To Delete")
        from cli_pkg.view_state import set_active_view
        set_active_view(conv_id)
        self.assertTrue(is_in_view())

        # Mock _get_conn to return a NEW connection each time (so closing doesn't affect subsequent calls)
        import cli_pkg.commands_history as ch
        original_get_conn = ch._get_conn
        
        def mock_get_conn():
            new_conn = sqlite3.connect(":memory:")
            new_conn.execute("PRAGMA foreign_keys = ON")
            new_conn.execute("PRAGMA journal_mode = WAL")
            new_conn.row_factory = sqlite3.Row
            from cli_pkg.migrations import migrate
            migrate(new_conn)
            # Copy the conversation to the new connection
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,))
            conv_row = cursor.fetchone()
            if conv_row:
                new_cursor = new_conn.cursor()
                new_cursor.execute(
                    "INSERT INTO conversations (id, title, created_at, updated_at, archived) VALUES (?, ?, ?, ?, ?)",
                    (conv_row["id"], conv_row["title"], conv_row["created_at"], conv_row["updated_at"], conv_row["archived"])
                )
                new_conn.commit()
            return new_conn
        
        ch._get_conn = mock_get_conn

        console = MagicMock()
        # We need to mock Confirm.ask to return True
        import cli_pkg.commands_history as ch_module
        original_confirm = ch_module.Confirm.ask
        ch_module.Confirm.ask = lambda *args, **kwargs: True

        try:
            from cli_pkg.commands_history import cmd_delete_chat
            cmd_delete_chat(console, conv_id[:8])
            self.assertFalse(is_in_view())
            self.assertIsNone(get_active_view())
        finally:
            ch._get_conn = original_get_conn
            ch_module.Confirm.ask = original_confirm
            conn.close()