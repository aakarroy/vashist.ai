"""Unit tests for core history functions."""
from __future__ import annotations

import sqlite3
import time
import unittest
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


class TestHistory(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.row_factory = sqlite3.Row
        from cli_pkg.migrations import migrate
        migrate(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_create_conversation(self):
        from cli_pkg.history import create_conversation
        conv_id = create_conversation(self.conn, "Test Conversation")
        self.assertIsInstance(conv_id, str)
        self.assertEqual(len(conv_id), 36)  # UUID4 length

        cursor = self.conn.cursor()
        cursor.execute("SELECT title, archived FROM conversations WHERE id = ?", (conv_id,))
        row = cursor.fetchone()
        self.assertEqual(row["title"], "Test Conversation")
        self.assertEqual(row["archived"], 0)

    def test_save_and_load_exchange_roundtrip(self):
        from cli_pkg.history import create_conversation, save_exchange, load_conversation, load_references

        conv_id = create_conversation(self.conn, "Test")
        save_exchange(
            self.conn,
            conv_id,
            user_content="What is AI?",
            assistant_content="AI is artificial intelligence.",
            persona="Acting as an AI Expert",
            pii_masked=0,
            from_cache=0,
            latency_ms=1500,
            references=[
                {"kind": "text", "location": "doc.pdf", "page": 1},
                {"kind": "image", "location": "/tmp/img.png", "page": None},
            ],
        )

        messages = load_conversation(self.conn, conv_id)
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["role"], "user")
        self.assertEqual(messages[0]["content"], "What is AI?")
        self.assertEqual(messages[1]["role"], "assistant")
        self.assertEqual(messages[1]["content"], "AI is artificial intelligence.")
        self.assertEqual(messages[1]["persona"], "Acting as an AI Expert")
        self.assertEqual(messages[1]["from_cache"], 0)
        self.assertEqual(messages[1]["latency_ms"], 1500)

        refs = load_references(self.conn, conv_id)
        self.assertEqual(len(refs), 2)
        self.assertEqual(refs[0]["kind"], "text")
        self.assertEqual(refs[0]["location"], "doc.pdf")
        self.assertEqual(refs[0]["page"], 1)
        self.assertEqual(refs[1]["kind"], "image")
        self.assertEqual(refs[1]["location"], "/tmp/img.png")

    def test_list_conversations_order_and_message_counts(self):
        from cli_pkg.history import create_conversation, save_exchange, list_conversations

        # Create two conversations with a small delay to ensure different timestamps
        conv1 = create_conversation(self.conn, "First")
        time.sleep(0.1)  # Ensure different timestamps
        conv2 = create_conversation(self.conn, "Second")

        # Add messages to first (this updates conv1's updated_at)
        save_exchange(self.conn, conv1, "Q1", "A1", None, 0, 0, None, [])
        save_exchange(self.conn, conv1, "Q2", "A2", None, 0, 0, None, [])

        self.conn.execute(
            "UPDATE conversations SET updated_at = datetime(updated_at, '-1 second') WHERE id = ?",
            (conv1,),
        )
        self.conn.commit()
        # Add messages to second (this updates conv2's updated_at, making it most recent)
        save_exchange(self.conn, conv2, "Q3", "A3", None, 0, 0, None, [])

        rows = list_conversations(self.conn)
        self.assertEqual(len(rows), 2)
        # Most recent first (conv2 was updated last)
        self.assertEqual(rows[0]["id"], conv2)
        self.assertEqual(rows[0]["message_count"], 2)  # 1 exchange = 2 messages
        self.assertEqual(rows[1]["id"], conv1)
        self.assertEqual(rows[1]["message_count"], 4)  # 2 exchanges = 4 messages

    def test_rename_conversation(self):
        from cli_pkg.history import create_conversation, rename_conversation

        conv_id = create_conversation(self.conn, "Old Title")
        ok = rename_conversation(self.conn, conv_id, "New Title")
        self.assertTrue(ok)

        cursor = self.conn.cursor()
        cursor.execute("SELECT title FROM conversations WHERE id = ?", (conv_id,))
        self.assertEqual(cursor.fetchone()["title"], "New Title")

    def test_delete_conversation_cascades(self):
        from cli_pkg.history import create_conversation, save_exchange, delete_conversation, load_conversation, load_references

        conv_id = create_conversation(self.conn, "To Delete")
        save_exchange(self.conn, conv_id, "Q", "A", None, 0, 0, None, [{"kind": "text", "location": "doc.pdf", "page": 1}])

        ok = delete_conversation(self.conn, conv_id)
        self.assertTrue(ok)

        # Conversation gone
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,))
        self.assertIsNone(cursor.fetchone())

        # Messages gone (cascade)
        cursor.execute("SELECT * FROM messages WHERE conversation_id = ?", (conv_id,))
        self.assertEqual(len(cursor.fetchall()), 0)

        # References gone (cascade)
        cursor.execute("SELECT * FROM message_references WHERE message_id IN (SELECT id FROM messages WHERE conversation_id = ?)", (conv_id,))
        self.assertEqual(len(cursor.fetchall()), 0)

    def test_fts_stays_in_sync_after_insert_and_delete(self):
        from cli_pkg.history import create_conversation, save_exchange, delete_conversation

        conv_id = create_conversation(self.conn, "FTS Test")
        save_exchange(self.conn, conv_id, "What is machine learning?", "ML is a subset of AI.", None, 0, 0, None, [])

        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM messages_fts WHERE content MATCH 'machine learning'")
        self.assertEqual(len(cursor.fetchall()), 1)

        delete_conversation(self.conn, conv_id)
        cursor.execute("SELECT * FROM messages_fts WHERE content MATCH 'machine learning'")
        self.assertEqual(len(cursor.fetchall()), 0)

    def test_pii_masked_query_stored(self):
        from cli_pkg.history import create_conversation, save_exchange, load_conversation

        conv_id = create_conversation(self.conn, "PII Test")
        save_exchange(
            self.conn,
            conv_id,
            user_content="My email is [EMAIL REDACTED] and phone is [PHONE REDACTED]",
            assistant_content="Answer",
            persona=None,
            pii_masked=1,
            from_cache=0,
            latency_ms=None,
            references=[],
        )

        messages = load_conversation(self.conn, conv_id)
        user_msg = messages[0]
        self.assertEqual(user_msg["pii_masked"], 1)
        self.assertIn("[EMAIL REDACTED]", user_msg["content"])
        self.assertIn("[PHONE REDACTED]", user_msg["content"])
        # Raw email/phone should NOT be in the stored content
        self.assertNotIn("@", user_msg["content"])
        self.assertNotIn("555-", user_msg["content"])


if __name__ == "__main__":
    unittest.main()