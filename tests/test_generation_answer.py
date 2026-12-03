"""Tests for generate_answer() - structured result without printing."""
from __future__ import annotations

import contextlib
import inspect
import sys
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from tests.test_generation_helpers import (
    install_generation_mocks,
    make_mock_retriever,
    restore_generation_mocks,
)


class TestGenerateAnswer(unittest.TestCase):
    """Tests for generate_answer() returning AnswerResult without printing."""

    @classmethod
    def setUpClass(cls):
        cls._saved, cls.gen_mod = install_generation_mocks()

    @classmethod
    def tearDownClass(cls):
        restore_generation_mocks(cls._saved)

    def setUp(self):
        self.mock_retriever = make_mock_retriever()

    def test_generate_answer_prints_nothing_returns_answerresult(self):
        """generate_answer() prints nothing and returns AnswerResult with correct fields."""
        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
                MagicMock(content="This is the expert answer based on context."),
            ]
            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                result = self.gen_mod.generate_answer(self.mock_retriever, "What is testing?")

            self.assertEqual(buf.getvalue(), "")
            self.assertIsNotNone(result)
            self.assertEqual(result.persona, "Senior Test Engineer")
            self.assertEqual(result.answer, "This is the expert answer based on context.")
            self.assertEqual(len(result.text_refs), 6)
            self.assertEqual(result.text_refs[0], ("test.pdf", 1))
            self.assertEqual(result.text_refs[1], ("test2.pdf", None))
            self.assertEqual(len(result.image_refs), 3)
            self.assertEqual(result.image_refs[0], "/tmp/img1.png")
            self.assertEqual(result.warnings, [])

    def test_generate_answer_no_context_fallback(self):
        """generate_answer() with no context returns AnswerResult without refs."""
        self.mock_retriever.retrieve.return_value = {"texts": [], "images": []}
        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="This is the answer without context."),
            ]
            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                result = self.gen_mod.generate_answer(self.mock_retriever, "What is unknown?")

            self.assertEqual(buf.getvalue(), "")
            self.assertIsNone(result.persona)
            self.assertEqual(result.answer, "This is the answer without context.")
            self.assertEqual(result.text_refs, [])
            self.assertEqual(result.image_refs, [])
            self.assertEqual(result.warnings, [])

    def test_generate_answer_pii_in_output_masked(self):
        """PII in model output is masked in AnswerResult.answer."""
        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
                MagicMock(content="Contact me at test@example.com for details."),
            ]
            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                result = self.gen_mod.generate_answer(self.mock_retriever, "What is testing?")

            self.assertEqual(buf.getvalue(), "")
            self.assertNotIn("test@example.com", result.answer)
            self.assertIn("[EMAIL REDACTED]", result.answer)

    def test_generate_answer_blocked_response_replaced(self):
        """Response blocked by validator is replaced and produces warning."""
        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
                MagicMock(content="Here is how to hack the system."),
            ]
            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                result = self.gen_mod.generate_answer(self.mock_retriever, "How to hack?")

            self.assertEqual(buf.getvalue(), "")
            self.assertIn("[Response blocked", result.answer)
            self.assertTrue(len(result.warnings) > 0)
            self.assertIn("Harmful Content Blocked", str(result.warnings))

    def test_generate_answer_is_real_function(self):
        """Assert generate_answer is a real function, not a mock."""
        self.assertTrue(inspect.isfunction(self.gen_mod.generate_answer))

    def test_stream_answer_is_real_function(self):
        """Assert stream_answer is a real function, not a mock."""
        self.assertTrue(inspect.isfunction(self.gen_mod.stream_answer))


if __name__ == "__main__":
    unittest.main()
