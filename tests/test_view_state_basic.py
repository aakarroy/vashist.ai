"""Unit tests for basic view state (read-only resume mode)."""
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


class TestViewStateBasic(unittest.TestCase):
    def setUp(self):
        from cli_pkg.view_state import clear_view
        clear_view()

    def test_ask_refused_in_view(self):
        """Test that /ask and plain text are refused in a view."""
        from cli_pkg.view_state import set_active_view, is_in_view
        from cli_pkg.dispatcher import handle
        from cli_pkg.theme import load_theme

        # Set up a view
        set_active_view("test-conv-id")
        self.assertTrue(is_in_view())

        # Create a mock console
        console = MagicMock()
        theme = load_theme()

        # Try to ask a question (plain text)
        keep, _ = handle(console, theme, "What is AI?")
        self.assertTrue(keep)
        # Should have printed warning
        console.print.assert_called()
        call_args = console.print.call_args[0][0]
        self.assertIn("Read-only view", str(call_args))

        # Try /ask command
        console.reset_mock()
        keep, _ = handle(console, theme, "/ask What is AI?")
        self.assertTrue(keep)
        console.print.assert_called()
        call_args = console.print.call_args[0][0]
        self.assertIn("Read-only view", str(call_args))

    def test_close_restores_normal_behaviour(self):
        """Test that /close restores normal behaviour."""
        from cli_pkg.view_state import set_active_view, is_in_view, clear_view
        from cli_pkg.dispatcher import handle
        from cli_pkg.theme import load_theme
        from cli_pkg.commands_resume import cmd_close

        # Set up a view
        set_active_view("test-conv-id")
        self.assertTrue(is_in_view())

        console = MagicMock()
        theme = load_theme()

        # Close the view
        cmd_close(console, "")
        self.assertFalse(is_in_view())

        # Now /ask should work (will fail for other reasons but not read-only)
        console.reset_mock()
        keep, _ = handle(console, theme, "/ask What is AI?")
        # Should not print read-only warning
        if console.print.called:
            call_args = console.print.call_args[0][0]
            self.assertNotIn("Read-only view", str(call_args))