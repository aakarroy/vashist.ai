"""Unit tests for database migrations."""
from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


class TestMigrations(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.row_factory = sqlite3.Row

    def tearDown(self):
        self.conn.close()

    def test_migration_1_applies_and_sets_user_version(self):
        from cli_pkg.migrations import migrate
        migrate(self.conn)
        cursor = self.conn.cursor()
        cursor.execute("PRAGMA user_version")
        version = cursor.fetchone()[0]
        self.assertEqual(version, 1)

    def test_migration_1_creates_all_tables(self):
        from cli_pkg.migrations import migrate
        migrate(self.conn)
        cursor = self.conn.cursor()

        # Check tables exist
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {row[0] for row in cursor.fetchall()}
        expected = {"conversations", "messages", "message_references", "messages_fts"}
        for t in expected:
            self.assertIn(t, tables)

        # Check indexes exist
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index'")
        indexes = {row[0] for row in cursor.fetchall()}
        self.assertIn("idx_conversations_updated", indexes)
        self.assertIn("idx_messages_conversation", indexes)
        self.assertIn("idx_refs_message", indexes)

        # Check triggers exist
        cursor.execute("SELECT name FROM sqlite_master WHERE type='trigger'")
        triggers = {row[0] for row in cursor.fetchall()}
        self.assertIn("messages_ai", triggers)
        self.assertIn("messages_ad", triggers)
        self.assertIn("messages_au", triggers)


if __name__ == "__main__":
    unittest.main()