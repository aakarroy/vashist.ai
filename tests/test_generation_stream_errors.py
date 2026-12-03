"""Tests for stream_answer() caching, early close, and mid-stream error handling."""
from __future__ import annotations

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


class TestStreamAnswerCacheAndErrors(unittest.TestCase):
    """Tests for stream_answer() caching and error paths."""

    @classmethod
    def setUpClass(cls):
        cls._saved, cls.gen_mod = install_generation_mocks()

    @classmethod
    def tearDownClass(cls):
        restore_generation_mocks(cls._saved)

    def setUp(self):
        self.mock_retriever = make_mock_retriever()

    def test_stream_answer_cached_set_called_once_after_validation(self):
        """cached.set is called once after validation with sanitized answer."""
        cached = self.gen_mod.cached
        cached._cache.clear()
        with patch.object(self.gen_mod, "llm") as mock_llm, \
                patch.object(cached, "set", wraps=cached.set) as spy_set:
            mock_llm.stream.return_value = iter([
                MagicMock(content="Test "),
                MagicMock(content="test@example.com"),
            ])
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
            ]

            list(self.gen_mod.stream_answer(self.mock_retriever, "Cache test query"))
            spy_set.assert_called_once_with("Cache test query", "Test [EMAIL REDACTED]")

    def test_stream_answer_early_close_no_cache(self):
        """Closing generator early (GeneratorExit) does not call cached.set."""
        cached = self.gen_mod.cached
        cached._cache.clear()
        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.stream.return_value = iter([
                MagicMock(content="Test "),
                MagicMock(content="answer."),
            ])
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
            ]

            gen = self.gen_mod.stream_answer(self.mock_retriever, "Cache test query")
            self.assertEqual(next(gen)[0], "persona")
            self.assertEqual(next(gen)[0], "token")
            gen.close()

            key = cached._make_key("Cache test query")
            self.assertNotIn(key, cached._cache)

    def test_stream_answer_exception_mid_stream_no_cache(self):
        """Exception mid-stream does not call cached.set."""
        cached = self.gen_mod.cached
        cached._cache.clear()

        def raising_stream():
            yield MagicMock(content="Test ")
            raise RuntimeError("Ollama connection lost")

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.stream.return_value = raising_stream()
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
                MagicMock(content="Senior Test Engineer"),
            ]

            with self.assertRaises(RuntimeError):
                list(self.gen_mod.stream_answer(self.mock_retriever, "Error test query"))

            key = cached._make_key("Error test query")
            self.assertNotIn(key, cached._cache)

    def test_scope_cache_keys_do_not_cross_scopes(self):
        """stream_answer caches under scope-aware keys so different scopes stay isolated."""
        cached = self.gen_mod.cached
        cached._cache.clear()
        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_llm.stream.return_value = iter([MagicMock(content="Scoped A")])
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["q1", "q2"]}'),
                MagicMock(content="Expert"),
            ]
            list(self.gen_mod.stream_answer(self.mock_retriever, "Q", sources=["a.pdf"]))

        key_a = self.gen_mod.build_cache_key("Q", ["a.pdf"])
        key_b = self.gen_mod.build_cache_key("Q", ["b.pdf"])
        key_empty = self.gen_mod.build_cache_key("Q", [])
        self.assertEqual(cached.get(key_a), "Scoped A")
        self.assertIsNone(cached.get(key_b))
        self.assertIsNone(cached.get(key_empty))


if __name__ == "__main__":
    unittest.main()
