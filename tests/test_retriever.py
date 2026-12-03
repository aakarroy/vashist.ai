"""Unit tests for retriever logging and optional source_key filter."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

SRC_DIR = Path(__file__).resolve().parent.parent
SRC_PKG_DIR = SRC_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(SRC_PKG_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_PKG_DIR))

for _mod in [
    "chromadb", "ollama", "torch", "transformers", "tqdm",
    "langchain", "langchain_community", "langchain_core",
    "langchain_ollama", "langchain_text_splitters",
    "unstructured", "fitz", "pptx", "PIL", "requests", "pydantic_settings",
]:
    sys.modules.setdefault(_mod, MagicMock())
    for _sub in ["document_loaders", "document_loaders.PyMuPDFLoader"]:
        sys.modules.setdefault(f"{_mod}.{_sub}", MagicMock())

sys.modules.setdefault("config", MagicMock(get_settings=MagicMock(return_value=MagicMock(
    jina_api_key="", log_level="INFO", cache_ttl_seconds=300, log_file_name="logs.log"
))))
for _m in ["cache", "security", "embedding", "vector_storage",
           "captioner", "chunking", "document_loader"]:
    sys.modules.setdefault(_m, MagicMock())


class TestRetrieverLoggingAndFilter(unittest.TestCase):
    def setUp(self):
        self.mock_vector_store = MagicMock()
        self.mock_embedding = MagicMock()
        self.mock_vector_store.collection.query.return_value = {
            "documents": [[]], "uris": [[]], "distances": [[]], "metadatas": [[]], "ids": [[]]
        }
        self.mock_embedding.generate_query_embeddings.return_value = [[0.1] * 384]

    def _make_retriever(self):
        if isinstance(sys.modules.get("retriever"), MagicMock):
            del sys.modules["retriever"]
        import retriever as retriever_mod
        return retriever_mod, retriever_mod.Retriever(self.mock_vector_store, self.mock_embedding)

    def test_retrieve_does_not_log_query_text(self):
        """retrieve() logs metadata only and never logs query text."""
        retriever_mod, ret = self._make_retriever()
        distinctive_query = "UNIQUE_TEST_QUERY_STRING_12345"
        with self.assertLogs(retriever_mod.logger, level="DEBUG") as cm:
            ret.retrieve(distinctive_query)

        msgs = [r.getMessage() for r in cm.records]
        for msg in msgs:
            self.assertNotIn(distinctive_query, msg)
        self.assertTrue(any("Query length:" in m for m in msgs))

    def test_retrieve_passes_where_filter_and_none_unchanged(self):
        """sources=['a.pdf'] passes where={'source_key': {'$in': ['a.pdf']}}; None omits where."""
        _, ret = self._make_retriever()
        ret.retrieve("hello", sources=None)
        kwargs_none = self.mock_vector_store.collection.query.call_args.kwargs
        self.assertNotIn("where", kwargs_none)

        self.mock_vector_store.collection.query.reset_mock()
        ret.retrieve("hello", sources=["a.pdf"])
        kwargs_scoped = self.mock_vector_store.collection.query.call_args.kwargs
        self.assertEqual(kwargs_scoped["where"], {"source_key": {"$in": ["a.pdf"]}})

        self.mock_vector_store.collection.query.reset_mock()
        out = ret.retrieve("hello", sources=[])
        self.assertEqual(out, {"texts": [], "images": []})
        self.mock_vector_store.collection.query.assert_not_called()
