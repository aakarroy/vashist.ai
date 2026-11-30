"""Tests for persist_exchange with structured values."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import sys
SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# All mocking is done in conftest.py - DO NOT override here

    def tearDown(self):
        self.conn.close()

    def test_persist_exchange_structured_stores_masked_query(self):
        """persist_exchange with structured values stores the PII-masked query."""
        from cli_pkg.history_persist import persist_exchange, reset_conversation_id

        reset_conversation_id()

        # Mock _get_conn to return our test connection
        import cli_pkg.history_persist as hp
        original_get_conn = hp._get_conn
        hp._get_conn = lambda db_path=None: self.conn

        try:
            persist_exchange(
                self.console,
                query="What is my email test@example.com?",
                answer_text="Acting as Expert\n\nAnswer body\n\n=== Associated References ===\ndoc.pdf Page:1",
                from_cache=False,
                latency_ms=1000,
                db_path=":memory:",
                persona="Acting as Expert",
                answer="Answer body",
                text_refs=[("doc.pdf", 1)],
                image_refs=[],
                warnings=[],
                model="qwen2.5:3b",
            )

            # Check the stored query is masked
            cursor = self.conn.cursor()
            cursor.execute("SELECT content FROM messages WHERE role = 'user'")
            row = cursor.fetchone()
            self.assertIsNotNone(row)
            self.assertIn("[EMAIL REDACTED]", row["content"])
            self.assertNotIn("test@example.com", row["content"])
        finally:
            hp._get_conn = original_get_conn

    def test_persist_exchange_structured_stores_persona_answer_refs(self):
        """persist_exchange stores persona, answer, text_refs, image_refs correctly."""
        from cli_pkg.history_persist import persist_exchange, reset_conversation_id

        reset_conversation_id()

        import cli_pkg.history_persist as hp
        original_get_conn = hp._get_conn
        hp._get_conn = lambda db_path=None: self.conn

        try:
            persist_exchange(
                self.console,
                query="What is testing?",
                answer_text="",
                from_cache=False,
                latency_ms=1000,
                db_path=":memory:",
                persona="Acting as Expert",
                answer="Answer body",
                text_refs=[("doc.pdf", 1), ("doc2.pdf", None)],
                image_refs=["/tmp/img1.png"],
                warnings=[],
                model="qwen2.5:3b",
            )

            # Check assistant message
            cursor = self.conn.cursor()
            cursor.execute("SELECT content, persona FROM messages WHERE role = 'assistant'")
            row = cursor.fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["content"], "Answer body")
            self.assertEqual(row["persona"], "Acting as Expert")

            # Check references
            cursor.execute("SELECT kind, location, page FROM message_references")
            refs = cursor.fetchall()
            self.assertEqual(len(refs), 3)
            # Text refs
            text_refs = [r for r in refs if r["kind"] == "text"]
            self.assertEqual(len(text_refs), 2)
            self.assertEqual(text_refs[0]["location"], "doc.pdf")
            self.assertEqual(text_refs[0]["page"], 1)
            self.assertEqual(text_refs[1]["location"], "doc2.pdf")
            self.assertIsNone(text_refs[1]["page"])
            # Image refs
            img_refs = [r for r in refs if r["kind"] == "image"]
            self.assertEqual(len(img_refs), 1)
            self.assertEqual(img_refs[0]["location"], "/tmp/img1.png")
            self.assertIsNone(img_refs[0]["page"])
        finally:
            hp._get_conn = original_get_conn

    def test_persist_exchange_cached_answer_saves_from_cache(self):
        """persist_exchange with cached answer saves with from_cache = 1."""
        from cli_pkg.history_persist import persist_exchange, reset_conversation_id

        reset_conversation_id()

        import cli_pkg.history_persist as hp
        original_get_conn = hp._get_conn
        hp._get_conn = lambda db_path=None: self.conn

        try:
            persist_exchange(
                self.console,
                query="What is testing?",
                answer_text="",
                from_cache=True,
                latency_ms=None,
                db_path=":memory:",
                persona="Acting as Expert",
                answer="Cached answer",
                text_refs=[("doc.pdf", 1)],
                image_refs=[],
                warnings=[],
                model="qwen2.5:3b",
            )

            cursor = self.conn.cursor()
            cursor.execute("SELECT from_cache FROM messages WHERE role = 'assistant'")
            row = cursor.fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["from_cache"], 1)
        finally:
            hp._get_conn = original_get_conn

    def test_persist_exchange_structured_stores_latency_and_model(self):
        """persist_exchange stores latency_ms and model correctly."""
        from cli_pkg.history_persist import persist_exchange, reset_conversation_id

        reset_conversation_id()

        import cli_pkg.history_persist as hp
        original_get_conn = hp._get_conn
        hp._get_conn = lambda db_path=None: self.conn

        try:
            persist_exchange(
                self.console,
                query="What is testing?",
                answer_text="",
                from_cache=False,
                latency_ms=1234,
                db_path=":memory:",
                persona="Acting as Expert",
                answer="Answer body",
                text_refs=[],
                image_refs=[],
                warnings=[],
                model="qwen2.5:3b",
            )

            cursor = self.conn.cursor()
            cursor.execute("SELECT latency_ms, model FROM messages WHERE role = 'assistant'")
            row = cursor.fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["latency_ms"], 1234)
            self.assertEqual(row["model"], "qwen2.5:3b")
        finally:
            hp._get_conn = original_get_conn


if __name__ == "__main__":
    unittest.main()