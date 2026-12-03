"""Tests for persist_exchange with structured values using real SQLite database."""
from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class _UnclosableConnection:
    """Delegates all sqlite3.Connection operations while making .close() a no-op."""

    def __init__(self, conn: sqlite3.Connection):
        object.__setattr__(self, "_conn", conn)

    def close(self) -> None:
        pass

    def __getattr__(self, name: str):
        return getattr(self._conn, name)

    def __setattr__(self, name: str, value) -> None:
        setattr(self._conn, name, value)

    def __enter__(self):
        return self._conn.__enter__()

    def __exit__(self, exc_type, exc_val, exc_tb):
        return self._conn.__exit__(exc_type, exc_val, exc_tb)


class TestPersistStructured(unittest.TestCase):
    """Tests for persist_exchange with structured values using real SQLite database."""

    def setUp(self):
        self._raw_conn = sqlite3.connect(":memory:")
        self.conn = _UnclosableConnection(self._raw_conn)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.row_factory = sqlite3.Row
        from cli_pkg.migrations import migrate
        migrate(self.conn)
        self.console = MagicMock()

    def tearDown(self):
        self._raw_conn.close()

    def test_persist_exchange_structured_stores_masked_query(self):
        """persist_exchange stores the PII-masked query and raw email appears nowhere in DB."""
        import cli_pkg.history_persist as hp
        from cli_pkg.history_persist import persist_exchange, reset_conversation_id

        reset_conversation_id()
        with patch.object(hp, "_get_conn", return_value=self.conn):
            persist_exchange(
                self.console,
                query="What is my email [EMAIL REDACTED]?",
                from_cache=False,
                latency_ms=1000,
                db_path=":memory:",
                persona="Acting as Expert",
                answer="Answer body",
                text_refs=[("doc.pdf", 1)],
                image_refs=[],
                model="qwen2.5:3b",
            )

        cur = self.conn.cursor()
        row = cur.execute("SELECT content, pii_masked FROM messages WHERE role = 'user'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["pii_masked"], 1)
        self.assertIn("[EMAIL REDACTED]", row["content"])
        for table in ("conversations", "messages", "messages_fts"):
            col = "title" if table == "conversations" else "content"
            all_vals = [r[0] for r in cur.execute(f"SELECT {col} FROM {table}").fetchall()]
            self.assertFalse(any("test@example.com" in v for v in all_vals))

    def test_persist_exchange_structured_stores_persona_answer_refs(self):
        """persist_exchange stores persona, answer, from_cache=0, and text/image refs."""
        import cli_pkg.history_persist as hp
        from cli_pkg.history_persist import persist_exchange, reset_conversation_id

        reset_conversation_id()
        with patch.object(hp, "_get_conn", return_value=self.conn):
            persist_exchange(
                self.console,
                query="What is testing?",
                from_cache=False,
                latency_ms=1000,
                db_path=":memory:",
                persona="Acting as Expert",
                answer="Answer body",
                text_refs=[("doc.pdf", 1), ("doc2.pdf", None)],
                image_refs=["/tmp/img1.png"],
                model="qwen2.5:3b",
            )

        cur = self.conn.cursor()
        row = cur.execute("SELECT content, persona, from_cache FROM messages WHERE role = 'assistant'").fetchone()
        self.assertEqual(row["content"], "Answer body")
        self.assertEqual(row["persona"], "Acting as Expert")
        self.assertEqual(row["from_cache"], 0)

        refs = cur.execute("SELECT kind, location, page FROM message_references ORDER BY id").fetchall()
        self.assertEqual(len(refs), 3)
        text_refs = [r for r in refs if r["kind"] == "text"]
        self.assertEqual([(r["location"], r["page"]) for r in text_refs], [("doc.pdf", 1), ("doc2.pdf", None)])
        img_refs = [r for r in refs if r["kind"] == "image"]
        self.assertEqual([(r["location"], r["page"]) for r in img_refs], [("/tmp/img1.png", None)])

    def test_persist_exchange_cached_answer_saves_from_cache(self):
        """persist_exchange with cached answer_text saves content and from_cache=1."""
        import cli_pkg.history_persist as hp
        from cli_pkg.history_persist import persist_exchange, reset_conversation_id

        reset_conversation_id()
        with patch.object(hp, "_get_conn", return_value=self.conn):
            persist_exchange(
                self.console,
                query="What is testing?",
                answer_text="Cached answer",
                from_cache=True,
                latency_ms=None,
                db_path=":memory:",
            )

        cur = self.conn.cursor()
        row = cur.execute("SELECT content, from_cache FROM messages WHERE role = 'assistant'").fetchone()
        self.assertEqual(row["content"], "Cached answer")
        self.assertEqual(row["from_cache"], 1)

    def test_persist_exchange_structured_stores_latency_and_model(self):
        """persist_exchange stores integer latency_ms and model correctly."""
        import cli_pkg.history_persist as hp
        from cli_pkg.history_persist import persist_exchange, reset_conversation_id

        reset_conversation_id()
        with patch.object(hp, "_get_conn", return_value=self.conn):
            persist_exchange(
                self.console,
                query="What is testing?",
                from_cache=False,
                latency_ms=1234,
                db_path=":memory:",
                persona="Acting as Expert",
                answer="Answer body",
                text_refs=[],
                image_refs=[],
                model="qwen2.5:3b",
            )

        cur = self.conn.cursor()
        row = cur.execute("SELECT latency_ms, model, from_cache FROM messages WHERE role = 'assistant'").fetchone()
        self.assertIsInstance(row["latency_ms"], int)
        self.assertEqual(row["latency_ms"], 1234)
        self.assertEqual(row["model"], "qwen2.5:3b")
        self.assertEqual(row["from_cache"], 0)


if __name__ == "__main__":
    unittest.main()
