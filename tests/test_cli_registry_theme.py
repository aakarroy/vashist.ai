"""Unit tests for cli_pkg.registry and cli_pkg.theme modules."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# All mocking is done in conftest.py - DO NOT override here


class TestRegistry(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mktemp(suffix=".json"))

    def tearDown(self):
        if self.tmp.exists():
            self.tmp.unlink()

    def test_load_missing_returns_empty(self):
        import cli_pkg.registry as reg
        orig = reg.REGISTRY_FILE
        reg.REGISTRY_FILE = Path("/nonexistent/path/sources.json")
        try:
            self.assertEqual(reg.load_registry(), [])
        finally:
            reg.REGISTRY_FILE = orig

    def test_save_and_load_roundtrip(self):
        import cli_pkg.registry as reg
        orig, reg.REGISTRY_FILE = reg.REGISTRY_FILE, self.tmp
        try:
            sources = [{"path": "/foo/bar.pdf", "kind": "file", "ids": ["a"], "entries": 1, "added": "2026-11-20"}]
            reg.save_registry(sources)
            self.assertEqual(reg.load_registry(), sources)
        finally:
            reg.REGISTRY_FILE = orig

    def test_load_corrupt_json_returns_empty(self):
        import cli_pkg.registry as reg
        self.tmp.write_text("NOT JSON", encoding="utf-8")
        orig, reg.REGISTRY_FILE = reg.REGISTRY_FILE, self.tmp
        try:
            self.assertEqual(reg.load_registry(), [])
        finally:
            reg.REGISTRY_FILE = orig


class TestTheme(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mktemp(suffix=".json"))

    def tearDown(self):
        if self.tmp.exists():
            self.tmp.unlink()

    def test_valid_style(self):
        from cli_pkg.theme import _valid
        self.assertTrue(_valid("bold #22D3EE"))
        self.assertTrue(_valid("dim"))

    def test_invalid_style(self):
        from cli_pkg.theme import _valid
        self.assertFalse(_valid("not_a_real_style_xyz_123"))

    def test_load_theme_defaults_when_no_file(self):
        import cli_pkg.theme as th
        orig, th.THEME_FILE = th.THEME_FILE, Path("/nonexistent/theme.json")
        try:
            self.assertEqual(th.load_theme()["banner"], th.DEFAULT_THEME["banner"])
        finally:
            th.THEME_FILE = orig

    def test_save_and_reload(self):
        import cli_pkg.theme as th
        orig, th.THEME_FILE = th.THEME_FILE, self.tmp
        try:
            custom = dict(th.DEFAULT_THEME)
            custom["banner"] = "bold red"
            th.save_theme(custom)
            self.assertEqual(th.load_theme()["banner"], "bold red")
        finally:
            th.THEME_FILE = orig

    def test_invalid_user_style_reverts_to_default(self):
        import cli_pkg.theme as th
        self.tmp.write_text(json.dumps({"banner": "not_a_real_style_xyz"}), encoding="utf-8")
        orig, th.THEME_FILE = th.THEME_FILE, self.tmp
        try:
            self.assertEqual(th.load_theme()["banner"], th.DEFAULT_THEME["banner"])
        finally:
            th.THEME_FILE = orig


if __name__ == "__main__":
    unittest.main()