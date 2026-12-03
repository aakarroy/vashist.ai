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
        cls._prev_security = sys.modules.get("security")
        cls._prev_cache = sys.modules.get("cache")

        if isinstance(cls._prev_generation, MagicMock):
            del sys.modules["generation"]

        mock_reranker_mod = MagicMock()
        mock_reranker_mod.ReRanker.return_value.rerank.side_effect = _passthrough_rerank
        mock_reranker_mod.Reranker.return_value.rerank.side_effect = _passthrough_rerank
        mock_reranker_mod.rerank.side_effect = _passthrough_rerank
        sys.modules["reranker"] = mock_reranker_mod

        # Mock security module with real PIIDetector and OutPutValidator behavior
        mock_pii_detector = MagicMock()
        mock_pii_detector.detect.return_value = {}
        mock_pii_detector.mask.side_effect = lambda x: x.replace("test@example.com", "[EMAIL REDACTED]")
        mock_validator = MagicMock()
        mock_validator.detect.side_effect = lambda x: (
            x.replace("test@example.com", "[EMAIL REDACTED]").replace("Here is how to hack", "[Response blocked: Potentially Harmful Content]"),
            ["Harmful Content Blocked"] if "Here is how to hack" in x else []
        )
        mock_security = MagicMock(
            PIIDetector=MagicMock(return_value=mock_pii_detector),
            OutPutValidator=MagicMock(return_value=mock_validator)
        )
        sys.modules["security"] = mock_security

        # Mock cache module with real CacheLayer behavior
        import hashlib
        import time
        class MockCacheLayer:
            def __init__(self):
                self.ttl = 300
                self._cache = {}
            def _make_key(self, query):
                query_str = str(query).strip().lower()
                key = hashlib.sha256(query_str.encode()).hexdigest()
                return key
            def get(self, query):
                key = self._make_key(query)
                if key in self._cache:
                    cache_entry = self._cache[key]
                    if time.time() - cache_entry['timestamp'] < self.ttl:
                        return cache_entry['response']
                    else:
                        del self._cache[key]
                return None
            def set(self, query, response):
                key = self._make_key(query)
                self._cache[key] = {
                    "query": str(query),
                    "response": str(response),
                    "timestamp": time.time()
                }
        real_cache = MockCacheLayer()
        sys.modules["cache"] = MagicMock(cached=real_cache, CacheLayer=MagicMock(return_value=real_cache))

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
        if cls._prev_security is not None:
            sys.modules["security"] = cls._prev_security
        else:
            sys.modules.pop("security", None)
        if cls._prev_cache is not None:
            sys.modules["cache"] = cls._prev_cache
        else:
            sys.modules.pop("cache", None)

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