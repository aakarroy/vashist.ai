"""Unit tests for /search command (FTS5) - advanced tests."""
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

from tests.test_search_helpers import _make_test_conn


class TestSearchAdvanced(unittest.TestCase):
    def setUp(self):
        self.conn = _make_test_conn()
        self.console = MagicMock()

    def tearDown(self):
        self.conn.close()

    def test_search_works_during_readonly_view(self):
        """Test that /search works during a read-only view without changing view state."""
        from cli_pkg.view_state import set_active_view, is_in_view, get_active_view
        from cli_pkg.history import create_conversation, save_exchange
        from cli_pkg.history_search import search_conversations

        # Create a conversation and set it as active view
        conv_id = create_conversation(self.conn, "Viewed Conversation")
        save_exchange(
            self.conn, conv_id,
            user_content="What is Rust?",
            assistant_content="Rust is a systems programming language.",
            persona=None,
            pii_masked=0,
            from_cache=0,
            latency_ms=1000,
            references=[],
        )

        set_active_view(conv_id)
        self.assertTrue(is_in_view())

        # Search should work
        rows = search_conversations(self.conn, "systems programming")
        self.assertEqual(len(rows), 1)

        # View state should be unchanged
        self.assertTrue(is_in_view())
        self.assertEqual(get_active_view(), conv_id)

    def test_hostile_inputs_no_raise(self):
        """Test that hostile inputs don't raise exceptions."""
        from cli_pkg.history_search import search_conversations

        hostile_inputs = [
            "c++",
            '"unbalanced',
            "a-b",
            "NEAR",
            "*",
            "",
            "test AND query",
            "test OR query",
            "test NEAR query",
            "test:colon",
            "test*wildcard",
            "test\"quote",
        ]

        for hostile_input in hostile_inputs:
            # Should not raise
            rows = search_conversations(self.conn, hostile_input)
            self.assertIsInstance(rows, list)

    def test_empty_query_returns_empty(self):
        """Test that empty query returns empty list."""
        from cli_pkg.history_search import search_conversations

        rows = search_conversations(self.conn, "")
        self.assertEqual(rows, [])

        rows = search_conversations(self.conn, "   ")
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()