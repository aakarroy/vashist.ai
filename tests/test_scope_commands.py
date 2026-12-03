"""Unit tests for /add, /sources, /scope, /remove, and /history commands."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class TestScopeCommands(unittest.TestCase):
    def setUp(self):
        from cli_pkg.history_persist import reset_conversation_id

        reset_conversation_id()
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test.db"
        self.reg_file = Path(self.tmp_dir.name) / "sources.json"
        self.pdf_a = Path(self.tmp_dir.name) / "a.pdf"
        self.pdf_b = Path(self.tmp_dir.name) / "b.pdf"
        self.pdf_a.write_bytes(b"%PDF-1.4 a")
        self.pdf_b.write_bytes(b"%PDF-1.4 b")

    def tearDown(self):
        from cli_pkg.history_persist import reset_conversation_id

        reset_conversation_id()
        self.tmp_dir.cleanup()

    def test_add_attaches_new_and_already_indexed_sources(self):
        """/add indexes new files, attaches them, and also attaches skipped already-indexed files."""
        import cli_pkg.commands_sources as cs
        import cli_pkg.history as hist
        import cli_pkg.registry as reg
        from cli_pkg.history_persist import reset_conversation_id
        from cli_pkg.scope import get_active_scope

        console = MagicMock()
        with patch.object(reg, "REGISTRY_FILE", self.reg_file), \
                patch.object(hist, "DB_PATH", self.db_path), \
                patch.object(cs.ENGINE, "ingest", return_value=["id1"]):
            cs.cmd_add(console, f'"{self.pdf_a}"')
            self.assertEqual(get_active_scope(), [str(self.pdf_a.resolve())])

            reset_conversation_id()
            self.assertEqual(get_active_scope(), [])
            cs.cmd_add(console, f'"{self.pdf_a}"')
            self.assertEqual(get_active_scope(), [str(self.pdf_a.resolve())])
            self.assertTrue(reg.load_registry()[0]["source_key_tagged"])

    def test_scope_add_remove_and_list(self):
        """/scope add, /scope, and /scope remove attach and detach library sources by # and URL."""
        import cli_pkg.commands_scope as csc
        import cli_pkg.history as hist
        import cli_pkg.registry as reg
        from cli_pkg.scope import get_active_scope

        reg_data = [
            {"kind": "file", "path": str(self.pdf_a), "mtime": 1.0, "ids": ["1"], "entries": 1, "added": "now"},
            {"kind": "url", "path": "https://example.com", "mtime": None, "ids": ["2"], "entries": 1, "added": "now"},
        ]
        reg.REGISTRY_FILE, orig_reg = self.reg_file, reg.REGISTRY_FILE
        try:
            reg.save_registry(reg_data)
            console = MagicMock()
            with patch.object(hist, "DB_PATH", self.db_path):
                csc.cmd_scope(console, "add 1 https://example.com")
                self.assertEqual(set(get_active_scope()), {str(self.pdf_a), "https://example.com"})

                console.reset_mock()
                csc.cmd_scope(console, "")
                self.assertTrue(console.print.called)

                csc.cmd_scope(console, "remove 1")
                self.assertEqual(get_active_scope(), ["https://example.com"])
        finally:
            reg.REGISTRY_FILE = orig_reg

    def test_remove_clears_every_scope_and_reports_chat_count(self):
        """/remove deletes from library and every conversation's scope, printing chat count."""
        import cli_pkg.commands_sources as cs
        import cli_pkg.history as hist
        import cli_pkg.registry as reg
        from cli_pkg.history import attach_sources, create_conversation, list_conversation_sources

        hist.init_db(self.db_path)
        conn = hist._connect(self.db_path)
        try:
            c1 = create_conversation(conn, "C1")
            c2 = create_conversation(conn, "C2")
            attach_sources(conn, c1, [str(self.pdf_a)])
            attach_sources(conn, c2, [str(self.pdf_a), str(self.pdf_b)])
        finally:
            conn.close()

        reg_data = [
            {"kind": "file", "path": str(self.pdf_a), "mtime": 1.0, "ids": ["id1"], "entries": 1, "added": "now"},
            {"kind": "file", "path": str(self.pdf_b), "mtime": 1.0, "ids": ["id2"], "entries": 1, "added": "now"},
        ]
        console = MagicMock()
        with patch.object(reg, "REGISTRY_FILE", self.reg_file), \
                patch.object(hist, "DB_PATH", self.db_path), \
                patch.object(cs.ENGINE, "delete"):
            reg.save_registry(reg_data)
            cs.cmd_remove(console, "1")
            remaining = [s["path"] for s in reg.load_registry()]
            self.assertEqual(remaining, [str(self.pdf_b)])

        printed = " ".join(str(c) for c in console.print.call_args_list)
        self.assertIn("2 chats", printed)
        conn = hist._connect(self.db_path)
        try:
            self.assertEqual(list_conversation_sources(conn, c1), [])
            self.assertEqual(list_conversation_sources(conn, c2), [str(self.pdf_b)])
        finally:
            conn.close()

    def test_sources_command_marks_in_chat_sources(self):
        """/sources adds an 'In chat' column marking attached sources."""
        import cli_pkg.commands_sources as cs
        import cli_pkg.history as hist
        import cli_pkg.registry as reg
        from cli_pkg.scope import attach_to_active_chat

        reg_data = [
            {"kind": "file", "path": str(self.pdf_a), "mtime": 1.0, "ids": ["1"], "entries": 1, "added": "now"},
            {"kind": "file", "path": str(self.pdf_b), "mtime": 1.0, "ids": ["2"], "entries": 1, "added": "now"},
        ]
        console = MagicMock()
        with patch.object(reg, "REGISTRY_FILE", self.reg_file), \
                patch.object(hist, "DB_PATH", self.db_path):
            reg.save_registry(reg_data)
            attach_to_active_chat([str(self.pdf_a)])
            cs.cmd_sources(console, "")

        table = console.print.call_args[0][0]
        headers = [col.header for col in table.columns]
        self.assertIn("In chat", headers)
        self.assertEqual(table.row_count, 2)


if __name__ == "__main__":
    unittest.main()
