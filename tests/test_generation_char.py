"""Characterization tests for generation() - pin current output before refactoring."""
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


class TestGenerationCharacterization(unittest.TestCase):
    """Tests that pin the current behavior of generation() before refactoring."""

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

    def test_generation_with_context_prints_persona_answer_refs(self):
        """Test that generation() with context prints persona, answer, text refs, and visual refs."""
        generation = self.gen_mod.generation

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
                MagicMock(content="This is the expert answer based on context."),
            ]

            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                generation(self.mock_retriever, "What is testing?")

            output = buf.getvalue()
            self.assertIn("Acting as Senior Test Engineer", output)
            self.assertIn("This is the expert answer based on context.", output)
            self.assertIn("=== Associated References ===", output)
            self.assertIn("test.pdf Page:1", output)
            self.assertIn("test2.pdf", output)
            self.assertIn("=== Associated Visual References ===", output)
            self.assertIn("- Image Path: /tmp/img1.png", output)

    def test_generation_no_context_prints_answer_only(self):
        """Test that generation() with no context prints answer without refs."""
        generation = self.gen_mod.generation
        self.mock_retriever.retrieve.return_value = {"texts": [], "images": []}

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="This is the answer without context."),
            ]

            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                generation(self.mock_retriever, "What is unknown?")

            output = buf.getvalue()
            self.assertNotIn("Acting as", output)
            self.assertNotIn("=== Associated References ===", output)
            self.assertNotIn("=== Associated Visual References ===", output)
            self.assertIn("This is the answer without context.", output)

    def test_generation_caches_result(self):
        """Test that generation() caches the result."""
        generation = self.gen_mod.generation
        cached = self.gen_mod.cached
        cached._cache.clear()

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
                MagicMock(content="Cached answer."),
            ]

            buf = StringIO()
            with contextlib.redirect_stdout(buf):
                generation(self.mock_retriever, "Cache test query")

            key = cached._make_key("Cache test query")
            self.assertIn(key, cached._cache)
            self.assertEqual(cached._cache[key]["response"], "Cached answer.")


if __name__ == "__main__":
    unittest.main()