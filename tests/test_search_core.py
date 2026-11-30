"""Unit tests for /search command (FTS5) - core tests."""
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


class TestSearchCore(unittest.TestCase):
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
        # Both user and assistant messages may match
        self.assertGreaterEqual(len(rows), 1)
        self.assertIsNotNone(rows[0]["snippet"])
        self.assertIn("capital", rows[0]["snippet"].lower())

    def test_deleted_conversations_excluded(self):
        """Test that deleted conversations don't appear in search results."""
        from cli_pkg.history import create_conversation, save_exchange, delete_conversation
        from cli_pkg.history_search import search_conversations

        conv_id = create_conversation(self.conn, "To Delete")
        save_exchange(
            self.conn, conv_id,
            user_content="What is Python?",
            assistant_content="Python is a programming language.",
            persona=None,
            pii_masked=0,
            from_cache=0,
            latency_ms=1000,
            references=[],
        )

        # Verify it exists before deletion
        rows = search_conversations(self.conn, "programming language")
        self.assertEqual(len(rows), 1)

        # Delete the conversation
        delete_conversation(self.conn, conv_id)

        # Verify it's gone from search
        rows = search_conversations(self.conn, "programming language")
        self.assertEqual(len(rows), 0)

    def test_archived_conversations_excluded(self):
        """Test that archived conversations don't appear in search results."""
        from cli_pkg.history import create_conversation, save_exchange
        from cli_pkg.history_search import search_conversations

        conv_id = create_conversation(self.conn, "Archived Chat")
        save_exchange(
            self.conn, conv_id,
            user_content="What is Java?",
            assistant_content="Java is an object-oriented language.",
            persona=None,
            pii_masked=0,
            from_cache=0,
            latency_ms=1000,
            references=[],
        )

        # Archive the conversation
        cursor = self.conn.cursor()
        cursor.execute("UPDATE conversations SET archived = 1 WHERE id = ?", (conv_id,))
        self.conn.commit()

        # Verify it's excluded from search
        rows = search_conversations(self.conn, "object-oriented")
        self.assertEqual(len(rows), 0)


if __name__ == "__main__":
    unittest.main()