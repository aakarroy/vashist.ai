"""Tests for stream_answer() - event order and output sanitization."""
from __future__ import annotations

import inspect
import sys
import unittest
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


class TestStreamAnswer(unittest.TestCase):
    """Tests for stream_answer() event sequence and sanitized final result."""

    @classmethod
    def setUpClass(cls):
        cls._saved, cls.gen_mod = install_generation_mocks()

    @classmethod
    def tearDownClass(cls):
        restore_generation_mocks(cls._saved)

    def setUp(self):
        self.mock_retriever = make_mock_retriever()

    def test_stream_answer_yields_persona_then_tokens_then_done(self):
        """stream_answer yields persona first, then token chunks, then done with AnswerResult."""
        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.stream.return_value = iter([
                MagicMock(content="This "),
                MagicMock(content="is "),
                MagicMock(content="the "),
                MagicMock(content="expert "),
                MagicMock(content="answer."),
            ])
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
            ]

            events = list(self.gen_mod.stream_answer(self.mock_retriever, "What is testing?"))
            self.assertEqual(len(events), 7)
            self.assertEqual(events[0], ("persona", "Senior Test Engineer"))
            for i in range(1, 6):
                self.assertEqual(events[i][0], "token")
            self.assertEqual(events[6][0], "done")
            done_result = events[6][1]
            self.assertEqual(done_result.persona, "Senior Test Engineer")
            self.assertEqual(done_result.answer, "This is the expert answer.")

    def test_stream_answer_done_answer_equals_sanitized_text(self):
        """The done event's answer equals the sanitized full text."""
        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.stream.return_value = iter([
                MagicMock(content="Contact "),
                MagicMock(content="me "),
                MagicMock(content="at "),
                MagicMock(content="test@example.com"),
            ])
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
            ]

            events = list(self.gen_mod.stream_answer(self.mock_retriever, "What is testing?"))
            done_result = events[-1][1]
            self.assertNotIn("test@example.com", done_result.answer)
            self.assertIn("[EMAIL REDACTED]", done_result.answer)

    def test_stream_answer_is_real_function(self):
        """Assert stream_answer is a real function, not a mock."""
        self.assertTrue(inspect.isfunction(self.gen_mod.stream_answer))

    def test_stream_answer_empty_scope_skips_retriever(self):
        """sources=[] skips retriever and multi_query and falls back to no-context LLM."""
        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.stream.return_value = iter([MagicMock(content="No-context "), MagicMock(content="reply.")])
            events = list(self.gen_mod.stream_answer(self.mock_retriever, "Any query", sources=[]))

        self.mock_retriever.retrieve.assert_not_called()
        mock_llm.invoke.assert_not_called()
        self.assertEqual(events[-1][0], "done")
        self.assertIsNone(events[-1][1].persona)
        self.assertEqual(events[-1][1].answer, "No-context reply.")


if __name__ == "__main__":
    unittest.main()
