"""Pytest configuration - mock heavy dependencies before any test imports."""
import sys
from unittest.mock import MagicMock

# Mock heavy dependencies BEFORE any test imports generation
for _mod in [
    "chromadb", "ollama", "torch", "transformers", "tqdm",
    "langchain", "langchain_community", "langchain_core",
    "langchain_ollama", "langchain_text_splitters",
    "unstructured", "fitz", "pptx", "PIL", "requests", "pydantic_settings",
]:
    sys.modules[_mod] = MagicMock()
    for _sub in ["document_loaders", "document_loaders.PyMuPDFLoader"]:
        sys.modules[f"{_mod}.{_sub}"] = MagicMock()

sys.modules["config"] = MagicMock(get_settings=MagicMock(return_value=MagicMock(
    jina_api_key="", log_level="INFO", cache_ttl_seconds=300, log_file_name="logs.log"
)))
for _m in ["embedding", "vector_storage",
           "captioner", "chunking", "document_loader","reranker"]:
    sys.modules[_m] = MagicMock()

# Mock security module with PIIDetector and OutPutValidator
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

# Create a mock cache module with a real CacheLayer instance
# We need to define CacheLayer here since the real cache module isn't importable yet
import hashlib
import time
import logging

class MockCacheLayer:
    def __init__(self):
        self.ttl = 300
        self._cache = {}

    def _make_key(self, query):
        # Handle both string and MagicMock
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

# Mock generation module with all necessary attributes
from dataclasses import dataclass
from typing import List, Tuple, Optional

@dataclass(frozen=True)
class MockAnswerResult:
    """Mock AnswerResult for testing."""
    persona: Optional[str]
    answer: str
    text_refs: List[Tuple[str, Optional[int]]]
    image_refs: List[str]
    warnings: List[str]

mock_llm = MagicMock()
mock_llm.invoke.return_value = MagicMock(content="Mock response")
mock_llm.stream.return_value = iter([MagicMock(content="Mock token")])

mock_generation = MagicMock()
mock_generation.llm = mock_llm
mock_generation.AnswerResult = MockAnswerResult
mock_generation.cached = MagicMock()
mock_generation.cached._cache = {}
mock_generation.cached._make_key = lambda x: "test_key"
mock_generation.cached.set = MagicMock()
mock_generation.cached.get = MagicMock(return_value=None)

# Mock generate_answer to return a proper AnswerResult
def mock_generate_answer(retriever, query):
    return MockAnswerResult(
        persona="Test Persona",
        answer="Test answer",
        text_refs=[("test.pdf", 1)],
        image_refs=["/tmp/img.png"],
        warnings=[]
    )

mock_generation.generate_answer = MagicMock(side_effect=mock_generate_answer)

# Mock stream_answer to yield proper events
def mock_stream_answer(retriever, query):
    yield ("persona", "Test Persona")
    yield ("token", "Test ")
    yield ("token", "answer")
    yield ("done", MockAnswerResult(
        persona="Test Persona",
        answer="Test answer",
        text_refs=[("test.pdf", 1)],
        image_refs=["/tmp/img.png"],
        warnings=[]
    ))

mock_generation.stream_answer = MagicMock(side_effect=mock_stream_answer)
mock_generation.multi_query = MagicMock(return_value=["query variation 1", "query variation 2"])

sys.modules["generation"] = mock_generation