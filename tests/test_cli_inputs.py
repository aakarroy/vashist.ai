"""Unit tests for cli_pkg.inputs module."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# All mocking is done in conftest.py - DO NOT override here


class TestSplitArgs(unittest.TestCase):
    def setUp(self):
        from cli_pkg.inputs import split_args
        self.split_args = split_args

    def test_simple_tokens(self):
        self.assertEqual(self.split_args("foo bar baz"), ["foo", "bar", "baz"])

    def test_quoted_path_with_spaces(self):
        self.assertIn("D:\\My Files\\notes.pdf", self.split_args('"D:\\My Files\\notes.pdf"'))

    def test_strips_surrounding_quotes(self):
        self.assertEqual(self.split_args("'hello'"), ["hello"])

    def test_empty_string(self):
        self.assertEqual(self.split_args(""), [])


class TestIsUrl(unittest.TestCase):
    def setUp(self):
        from cli_pkg.inputs import is_url
        self.is_url = is_url

    def test_https(self):
        self.assertTrue(self.is_url("https://example.com"))

    def test_http(self):
        self.assertTrue(self.is_url("http://example.com"))

    def test_mixed_case(self):
        self.assertTrue(self.is_url("HTTPS://EXAMPLE.COM"))

    def test_file_path(self):
        self.assertFalse(self.is_url("/home/user/file.pdf"))

    def test_relative_path(self):
        self.assertFalse(self.is_url("notes/lecture.pdf"))


class TestResolveInputs(unittest.TestCase):
    def setUp(self):
        from cli_pkg.inputs import resolve_inputs
        self.resolve_inputs = resolve_inputs
        self.console = MagicMock()

    def test_url_passthrough(self):
        self.assertEqual(self.resolve_inputs(["https://example.com"], self.console),
                         [("url", "https://example.com")])

    def test_missing_path_reports_error(self):
        result = self.resolve_inputs(["/nonexistent/path/file.pdf"], self.console)
        self.assertEqual(result, [])
        self.console.print.assert_called()

    def test_unsupported_extension_skipped(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            fname = f.name
        try:
            self.assertEqual(self.resolve_inputs([fname], self.console), [])
        finally:
            os.unlink(fname)

    def test_valid_pdf(self):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            fname = f.name
        try:
            self.assertEqual(self.resolve_inputs([fname], self.console), [("file", fname)])
        finally:
            os.unlink(fname)


if __name__ == "__main__":
    unittest.main()