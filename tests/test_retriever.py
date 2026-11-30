"""Unit tests for retriever logging (no user query text in logs)."""
from __future__ import annotations

import logging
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

# Mock heavy dependencies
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
for _m in ["cache", "security", "generation", "embedding", "vector_storage",
           "captioner", "chunking", "document_loader"]:
    sys.modules.setdefault(_m, MagicMock())
# Don't mock retriever - we want to test the real module


class TestRetrieverLogging(unittest.TestCase):
    def setUp(self):
        # Create a mock vector store and embedding
        self.mock_vector_store = MagicMock()
        self.mock_embedding = MagicMock()
        
        # Mock the collection query to return empty results
        self.mock_vector_store.collection.query.return_value = {
            "documents": [[]],
            "uris": [[]],
            "distances": [[]],
            "metadatas": [[]],
            "ids": [[]]
        }
        
        # Mock embedding to return a dummy embedding
        self.mock_embedding.generate_query_embeddings.return_value = [[0.1] * 384]

    def test_retrieve_does_not_log_query_text(self):
        """Test that retrieve() does not log the actual query text."""
        if isinstance(sys.modules.get("retriever"), MagicMock):
            del sys.modules["retriever"]

        import retriever as retriever_mod
        from retriever import Retriever

        retriever = Retriever(self.mock_vector_store, self.mock_embedding)
        distinctive_query = "UNIQUE_TEST_QUERY_STRING_12345"

        with self.assertLogs(retriever_mod.logger, level="DEBUG") as cm:
            retriever.retrieve(distinctive_query)

        log_messages = [record.getMessage() for record in cm.records]

        for msg in log_messages:
            self.assertNotIn(
                distinctive_query,
                msg,
                f"Query text found in log: {msg}",
            )

        self.assertTrue(
            any("Query length:" in msg for msg in log_messages),
            f"Expected log message with query length metadata. Got: {log_messages}",
        )
        self.assertTrue(
            any("Top_k:" in msg for msg in log_messages),
            f"Expected log message with top_k metadata. Got: {log_messages}",
        )
        self.assertTrue(
            any("Score Threshold:" in msg for msg in log_messages),
            f"Expected log message with score threshold metadata. Got: {log_messages}",
        )

if __name__ == "__main__":
    unittest.main()