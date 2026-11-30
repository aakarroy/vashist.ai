"""Tests for generate_answer() - structured result without printing."""
from __future__ import annotations

import contextlib
import importlib
import sys
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _passthrough_rerank(*args, **kwargs):
    """Return retrieved_docs unchanged regardless of positional/keyword call signature."""
    for val in list(args) + list(kwargs.values()):
        if isinstance(val, dict) and ("texts" in val or "images" in val):
            return val
    if "texts" in kwargs or "images" in kwargs:
        return {"texts": kwargs.get("texts", []), "images": kwargs.get("images", [])}
    return {"texts": [], "images": []}


class TestGenerateAnswer(unittest.TestCase):
    """Tests for generate_answer() returning AnswerResult without printing."""

    @classmethod
    def setUpClass(cls):
        cls._prev_generation = sys.modules.get("generation")
        cls._prev_reranker = sys.modules.get("reranker")

        if isinstance(cls._prev_generation, MagicMock):
            del sys.modules["generation"]

        mock_reranker_mod = MagicMock()
        mock_reranker_mod.ReRanker.return_value.rerank.side_effect = _passthrough_rerank
        mock_reranker_mod.Reranker.return_value.rerank.side_effect = _passthrough_rerank
        mock_reranker_mod.rerank.side_effect = _passthrough_rerank
        sys.modules["reranker"] = mock_reranker_mod

        cls.gen_mod = importlib.import_module("generation")

    @classmethod
    def tearDownClass(cls):
        if cls._prev_generation is not None:
            sys.modules["generation"] = cls._prev_generation
        else:
            sys.modules.pop("generation", None)

        if cls._prev_reranker is not None:
            sys.modules["reranker"] = cls._prev_reranker
        else:
            sys.modules.pop("reranker", None)

    def setUp(self):
        self.mock_retriever = MagicMock()
        self.mock_retriever.retrieve.return_value = {
            "texts": [
                {"content": "Test document content", "metadata": {"source": "test.pdf", "page": 1}},
                {"content": "Another doc", "metadata": {"source": "test2.pdf"}},
            ],
            "images": [
                {"uri": "/tmp/img1.png", "caption": "Image caption 1"},
            ],
        }

    def test_generate_answer_prints_nothing_returns_answerresult(self):
        """generate_answer() prints nothing and returns AnswerResult with correct fields."""
        generate_answer = self.gen_mod.generate_answer

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
                MagicMock(content="This is the expert answer based on context."),
            ]

            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                result = generate_answer(self.mock_retriever, "What is testing?")

            # Assert nothing printed
            self.assertEqual(buf.getvalue(), "")

            # Assert AnswerResult structure
            self.assertIsNotNone(result)
            self.assertEqual(result.persona, "Senior Test Engineer")
            self.assertEqual(result.answer, "This is the expert answer based on context.")
            # multi_query returns 3 queries, each retrieves 2 texts = 6 total
            self.assertEqual(len(result.text_refs), 6)
            self.assertEqual(result.text_refs[0], ("test.pdf", 1))
            self.assertEqual(result.text_refs[1], ("test2.pdf", None))
            self.assertEqual(len(result.image_refs), 3)  # 3 queries × 1 image each
            self.assertEqual(result.image_refs[0], "/tmp/img1.png")
            self.assertEqual(result.warnings, [])

    def test_generate_answer_no_context_fallback(self):
        """generate_answer() with no context returns AnswerResult without refs."""
        generate_answer = self.gen_mod.generate_answer
        self.mock_retriever.retrieve.return_value = {"texts": [], "images": []}

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="This is the answer without context."),
            ]

            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                result = generate_answer(self.mock_retriever, "What is unknown?")

            # Assert nothing printed
            self.assertEqual(buf.getvalue(), "")

            # Assert AnswerResult structure for no-context fallback
            self.assertIsNotNone(result)
            self.assertIsNone(result.persona)
            self.assertEqual(result.answer, "This is the answer without context.")
            self.assertEqual(result.text_refs, [])
            self.assertEqual(result.image_refs, [])
            self.assertEqual(result.warnings, [])

    def test_generate_answer_pii_in_output_masked(self):
        """PII in model output is masked in AnswerResult.answer."""
        generate_answer = self.gen_mod.generate_answer

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
                MagicMock(content="Contact me at test@example.com for details."),
            ]

            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                result = generate_answer(self.mock_retriever, "What is testing?")

            # Assert nothing printed
            self.assertEqual(buf.getvalue(), "")

            # Assert PII masked in answer
            self.assertNotIn("test@example.com", result.answer)
            self.assertIn("[EMAIL REDACTED]", result.answer)

    def test_generate_answer_blocked_response_replaced(self):
        """Response blocked by validator is replaced and produces warning."""
        generate_answer = self.gen_mod.generate_answer

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
                MagicMock(content="Here is how to hack the system."),
            ]

            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                result = generate_answer(self.mock_retriever, "How to hack?")

            # Assert nothing printed
            self.assertEqual(buf.getvalue(), "")

            # Assert blocked response replaced
            self.assertIn("[Response blocked", result.answer)
            self.assertTrue(len(result.warnings) > 0)
            self.assertIn("Harmful Content Blocked", str(result.warnings))


if __name__ == "__main__":
    unittest.main()