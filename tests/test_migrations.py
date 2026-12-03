"""Unit tests for database migrations (v1 -> v2) and source backfill."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class TestMigrations(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.row_factory = sqlite3.Row

    def tearDown(self):
        self.conn.close()

    def test_migration_2_applies_and_sets_user_version(self):
        """Fresh DB migrates from 0 to 2 and migrate() returns previous version."""
        from cli_pkg.migrations import migrate

        prev = migrate(self.conn)
        self.assertEqual(prev, 0)
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0], 2)
        self.assertEqual(migrate(self.conn), 2)

    def test_migration_2_creates_all_tables_and_indexes(self):
        """Fresh migration creates conversation_sources table and index."""
        from cli_pkg.migrations import migrate

        migrate(self.conn)
        tables = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        self.assertTrue({"conversations", "messages", "message_references", "messages_fts", "conversation_sources"}.issubset(tables))

        indexes = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        self.assertIn("idx_conv_sources_source", indexes)
        triggers = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()}
        self.assertTrue({"messages_ai", "messages_ad", "messages_au"}.issubset(triggers))

    def test_v1_to_v2_backfill_attaches_sources_and_is_idempotent(self):
        """Migrating a v1 DB with conversations backfills sources.json once without altering rows."""
        from cli_pkg.history import init_db
        from cli_pkg.migrations import MIGRATION_1_SQL

        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "v1.db"
            conn = sqlite3.connect(db_path)
            conn.executescript(MIGRATION_1_SQL)
            conn.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                ("c1", "Old chat", "2026-11-20T00:00:00+00:00", "2026-11-20T00:00:00+00:00"),
            )
            conn.execute(
                "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, 'user', ?, ?)",
                ("c1", "Hello", "2026-11-20T00:00:00+00:00"),
            )
            conn.commit()
            conn.close()

            fake_reg = [{"path": "/docs/a.pdf"}, {"path": "https://example.com"}]
            with patch("cli_pkg.registry.load_registry", return_value=fake_reg):
                self.assertEqual(init_db(db_path), 1)
                self.assertEqual(init_db(db_path), 2)

            check = sqlite3.connect(db_path)
            try:
                rows = [r[0] for r in check.execute("SELECT source FROM conversation_sources WHERE conversation_id = 'c1' ORDER BY source").fetchall()]
                self.assertEqual(rows, ["/docs/a.pdf", "https://example.com"])
                msg = check.execute("SELECT content FROM messages WHERE conversation_id = 'c1'").fetchone()[0]
                self.assertEqual(msg, "Hello")
            finally:
                check.close()

    def test_fresh_db_does_not_backfill_sources(self):
        """A fresh v0->v2 database never backfills sources.json."""
        from cli_pkg.history import create_conversation, init_db

        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "fresh.db"
            with patch("cli_pkg.registry.load_registry", return_value=[{"path": "/docs/a.pdf"}]):
                self.assertEqual(init_db(db_path), 0)
            conn = sqlite3.connect(db_path)
            try:
                create_conversation(conn, "Fresh chat")
                count = conn.execute("SELECT COUNT(*) FROM conversation_sources").fetchone()[0]
                self.assertEqual(count, 0)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()
