"""Unit tests for cli_pkg.render._split_output."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# All mocking is done in conftest.py - DO NOT override here


class TestSplitOutput(unittest.TestCase):
    def setUp(self):
        from cli_pkg.render import _split_output
        self._split_output = _split_output

    def test_no_markers(self):
        persona, body, refs, visuals = self._split_output("Hello world")
        self.assertIsNone(persona)
        self.assertEqual(body, "Hello world")
        self.assertEqual(refs, [])
        self.assertEqual(visuals, [])

    def test_persona_extracted(self):
        persona, body, refs, visuals = self._split_output("Acting as a Senior Engineer\n\nThe answer is 42.")
        self.assertEqual(persona, "Acting as a Senior Engineer")
        self.assertIn("42", body)

    def test_refs_extracted(self):
        _, body, refs, _ = self._split_output(
            "Answer body\n\n=== Associated References ===\nfile.pdf Page:1\nfile2.pdf")
        self.assertEqual(len(refs), 2)
        self.assertIn("file.pdf Page:1", refs)

    def test_visual_refs_extracted(self):
        _, _, _, visuals = self._split_output(
            "Answer\n\n=== Associated Visual References ===\n- Image Path: /tmp/img.png")
        self.assertEqual(len(visuals), 1)
        self.assertIn("- Image Path: /tmp/img.png", visuals)

    def test_both_markers(self):
        text = ("Acting as an Expert\nBody text\n\n"
                "=== Associated References ===\nref1\n"
                "=== Associated Visual References ===\nimg1")
        persona, body, refs, visuals = self._split_output(text)
        self.assertEqual(persona, "Acting as an Expert")
        self.assertIn("Body text", body)
        self.assertIn("ref1", refs)
        self.assertIn("img1", visuals)


if __name__ == "__main__":
    unittest.main()