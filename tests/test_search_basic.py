"""Unit tests for /search command (FTS5) - basic tests."""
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


class TestSearchBasic(unittest.TestCase):
    def setUp(self):
        self.conn = _make_test_conn()
        self.console = MagicMock()

    def tearDown(self):
        self.conn.close()

    def test_search_matches_user_message(self):
        """Test that search finds matches in user messages."""
        from cli_pkg.history import create_conversation, save_exchange
        from cli_pkg.history_search import search_conversations

        conv_id = create_conversation(self.conn, "Test Conversation")
        save_exchange(
            self.conn, conv_id,
            user_content="What is machine learning?",
            assistant_content="ML is a subset of AI.",
            persona=None,
            pii_masked=0,
            from_cache=0,
            latency_ms=1000,
            references=[],
        )

        rows = search_conversations(self.conn, "machine learning")
        # Both user and assistant messages may match
        self.assertGreaterEqual(len(rows), 1)
        # At least one should be a user message
        user_rows = [r for r in rows if r["role"] == "user"]
        self.assertGreaterEqual(len(user_rows), 1)
        # Snippet uses brackets for highlights, so check for the words
        self.assertIn("machine", user_rows[0]["snippet"].lower())
        self.assertIn("learning", user_rows[0]["snippet"].lower())

    def test_search_matches_assistant_message(self):
        """Test that search finds matches in assistant messages."""
        from cli_pkg.history import create_conversation, save_exchange
        from cli_pkg.history_search import search_conversations

        conv_id = create_conversation(self.conn, "Test Conversation")
        save_exchange(
            self.conn, conv_id,
            user_content="What is AI?",
            assistant_content="Artificial intelligence is the simulation of human intelligence.",
            persona="Acting as AI Expert",
            pii_masked=0,
            from_cache=0,
            latency_ms=1000,
            references=[],
        )

        rows = search_conversations(self.conn, "simulation of human")
        # Both user and assistant messages may match
        self.assertGreaterEqual(len(rows), 1)
        # At least one should be an assistant message
        assistant_rows = [r for r in rows if r["role"] == "assistant"]
        self.assertGreaterEqual(len(assistant_rows), 1)
        # Snippet uses brackets for highlights
        self.assertIn("simulation", assistant_rows[0]["snippet"].lower())
        self.assertIn("human", assistant_rows[0]["snippet"].lower())

    def test_search_snippet_returned(self):
        """Test that search returns a snippet."""
        from cli_pkg.history import create_conversation, save_exchange
        from cli_pkg.history_search import search_conversations

        conv_id = create_conversation(self.conn, "Test Conversation")
        save_exchange(
            self.conn, conv_id,
            user_content="What is the capital of France?",
            assistant_content="Paris is the capital city of France.",
            persona=None,
            pii_masked=0,
            from_cache=0,
            latency_ms=1000,
            references=[],
        )

        rows = search_conversations(self.conn, "capital of France")
        self.assertGreaterEqual(len(rows), 1)
        self.assertIsNotNone(rows[0]["snippet"])
        self.assertIn("capital", rows[0]["snippet"].lower())

    def test_empty_query_returns_empty(self):
        """Test that empty query returns empty list."""
        from cli_pkg.history_search import search_conversations

        rows = search_conversations(self.conn, "")
        self.assertEqual(rows, [])

        rows = search_conversations(self.conn, "   ")
        self.assertEqual(rows, [])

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