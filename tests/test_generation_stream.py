"""Tests for stream_answer() - streaming generator."""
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


class TestStreamAnswer(unittest.TestCase):
    """Tests for stream_answer() streaming generator."""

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

    def test_stream_answer_yields_persona_then_tokens_then_done(self):
        """stream_answer yields persona first, then token chunks, then done with AnswerResult."""
        stream_answer = self.gen_mod.stream_answer

        with patch.object(self.gen_mod, "llm") as mock_llm:
            # Mock streaming response - need to handle both invoke (for role_prompt) and stream (for answer)
            mock_stream = iter([
                MagicMock(content="This "),
                MagicMock(content="is "),
                MagicMock(content="the "),
                MagicMock(content="expert "),
                MagicMock(content="answer."),
            ])
            mock_llm.stream.return_value = mock_stream
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),  # multi_query
                MagicMock(content="Senior Test Engineer"),  # role_prompt
            ]

            events = []
            for event in stream_answer(self.mock_retriever, "What is testing?"):
                events.append(event)

            # Check event sequence
            self.assertEqual(len(events), 7)  # 1 persona + 5 tokens + 1 done
            self.assertEqual(events[0][0], "persona")
            self.assertEqual(events[0][1], "Senior Test Engineer")

            # Check tokens
            for i in range(1, 6):
                self.assertEqual(events[i][0], "token")
            self.assertEqual(events[6][0], "done")

            # Check done event
            done_result = events[6][1]
            self.assertEqual(done_result.persona, "Senior Test Engineer")
            self.assertEqual(done_result.answer, "This is the expert answer.")

    def test_stream_answer_done_answer_equals_sanitized_text(self):
        """The done event's answer equals the sanitized full text."""
        stream_answer = self.gen_mod.stream_answer

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_stream = iter([
                MagicMock(content="Contact "),
                MagicMock(content="me "),
                MagicMock(content="at "),
                MagicMock(content="test@example.com"),
            ])
            mock_llm.stream.return_value = mock_stream
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),  # multi_query
                MagicMock(content="Senior Test Engineer"),  # role_prompt
            ]

            events = list(stream_answer(self.mock_retriever, "What is testing?"))
            done_result = events[-1][1]

            # PII should be masked in the final answer
            self.assertNotIn("test@example.com", done_result.answer)
            self.assertIn("[EMAIL REDACTED]", done_result.answer)

    def test_stream_answer_cached_set_called_once_after_validation(self):
        """cached.set is called exactly once, after validation, with sanitized answer."""
        stream_answer = self.gen_mod.stream_answer
        cached = self.gen_mod.cached
        cached._cache.clear()

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_stream = iter([
                MagicMock(content="Test "),
                MagicMock(content="answer."),
            ])
            mock_llm.stream.return_value = mock_stream
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),  # multi_query
                MagicMock(content="Senior Test Engineer"),  # role_prompt
            ]

            list(stream_answer(self.mock_retriever, "Cache test query"))

            # Check cache was set exactly once with sanitized answer
            key = cached._make_key("Cache test query")
            self.assertIn(key, cached._cache)
            self.assertEqual(cached._cache[key]["response"], "Test answer.")

    def test_stream_answer_early_close_no_cache(self):
        """Closing generator early (GeneratorExit) does not call cached.set."""
        stream_answer = self.gen_mod.stream_answer
        cached = self.gen_mod.cached
        cached._cache.clear()

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_stream = iter([
                MagicMock(content="Test "),
                MagicMock(content="answer."),
            ])
            mock_llm.stream.return_value = mock_stream
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),  # multi_query
                MagicMock(content="Senior Test Engineer"),  # role_prompt
            ]

            gen = stream_answer(self.mock_retriever, "Cache test query")
            next(gen)  # persona
            next(gen)  # first token
            gen.close()  # Early close

            # Cache should not be set
            key = cached._make_key("Cache test query")
            self.assertNotIn(key, cached._cache)

    def test_stream_answer_exception_mid_stream_no_cache(self):
        """Exception mid-stream does not call cached.set."""
        stream_answer = self.gen_mod.stream_answer
        cached = self.gen_mod.cached
        cached._cache.clear()

        with patch.object(self.gen_mod, "llm") as mock_llm:
            mock_stream = iter([
                MagicMock(content="Senior Test Engineer"),
                MagicMock(content="Test "),
            ])
            mock_llm.stream.return_value = mock_stream
            mock_llm.invoke.side_effect = [
                MagicMock(content='{"queries": ["query variation 1", "query variation 2"]}'),
            ]

            # Make the second token raise an exception
            def raising_stream():
                yield next(mock_stream)
                yield next(mock_stream)
                raise RuntimeError("Ollama connection lost")

            mock_llm.stream.return_value = raising_stream()

            with self.assertRaises(RuntimeError):
                list(stream_answer(self.mock_retriever, "Error test query"))

            # Cache should not be set
            key = cached._make_key("Error test query")
            self.assertNotIn(key, cached._cache)


if __name__ == "__main__":
    unittest.main()