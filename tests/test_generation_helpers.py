"""Shared scoped mock helpers for generation and streaming tests."""
from __future__ import annotations

import hashlib
import importlib
import sys
import time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"


def ensure_paths() -> None:
    """Ensure repo root and src/ are on sys.path."""
    for p in (str(ROOT_DIR), str(SRC_DIR)):
        if p not in sys.path:
            sys.path.insert(0, p)


def passthrough_rerank(*args: Any, **kwargs: Any) -> dict:
    """Return retrieved_docs unchanged regardless of call signature."""
    for val in list(args) + list(kwargs.values()):
        if isinstance(val, dict) and ("texts" in val or "images" in val):
            return val
    return {"texts": kwargs.get("texts", []), "images": kwargs.get("images", [])}


class MockCacheLayer:
    """In-memory cache replacement for hermetic tests."""

    def __init__(self) -> None:
        self.ttl = 300
        self._cache: dict[str, dict[str, Any]] = {}

    def _make_key(self, query: Any) -> str:
        return hashlib.sha256(str(query).strip().lower().encode()).hexdigest()

    def get(self, query: Any) -> str | None:
        key = self._make_key(query)
        entry = self._cache.get(key)
        if not entry:
            return None
        if time.time() - entry["timestamp"] < self.ttl:
            return entry["response"]
        del self._cache[key]
        return None

    def set(self, query: Any, response: Any) -> None:
        key = self._make_key(query)
        self._cache[key] = {"query": str(query), "response": str(response), "timestamp": time.time()}


def _build_security_mock() -> MagicMock:
    """Build a mock security module with deterministic PII/harmful masking."""
    pii = MagicMock()
    pii.detect.return_value = {}
    pii.mask.side_effect = lambda x: x.replace("test@example.com", "[EMAIL REDACTED]")
    val = MagicMock()
    val.detect.side_effect = lambda x: (
        x.replace("test@example.com", "[EMAIL REDACTED]").replace(
            "Here is how to hack", "[Response blocked: Potentially Harmful Content]"
        ),
        ["Harmful Content Blocked"] if "Here is how to hack" in x else [],
    )
    return MagicMock(PIIDetector=MagicMock(return_value=pii), OutPutValidator=MagicMock(return_value=val))


def install_generation_mocks() -> tuple[dict[str, Any], Any]:
    """Install scoped boundary mocks and import the real generation module."""
    ensure_paths()
    keys = ("reranker", "security", "cache", "generation")
    saved = {k: sys.modules.get(k) for k in keys}

    reranker_mod = MagicMock()
    reranker_mod.ReRanker.return_value.rerank.side_effect = passthrough_rerank
    reranker_mod.Reranker.return_value.rerank.side_effect = passthrough_rerank
    reranker_mod.rerank.side_effect = passthrough_rerank
    sys.modules["reranker"] = reranker_mod
    sys.modules["security"] = _build_security_mock()
    cache_inst = MockCacheLayer()
    sys.modules["cache"] = MagicMock(cached=cache_inst, CacheLayer=MagicMock(return_value=cache_inst))

    sys.modules.pop("generation", None)
    gen_mod = importlib.import_module("generation")
    return saved, gen_mod


def restore_generation_mocks(saved: dict[str, Any]) -> None:
    """Restore sys.modules entries saved by install_generation_mocks."""
    for k, prev in saved.items():
        if prev is not None:
            sys.modules[k] = prev
        else:
            sys.modules.pop(k, None)


def make_mock_retriever() -> MagicMock:
    """Return a mock retriever yielding two text docs and one image."""
    ret = MagicMock()
    ret.retrieve.return_value = {
        "texts": [
            {"content": "Test document content", "metadata": {"source": "test.pdf", "page": 1}},
            {"content": "Another doc", "metadata": {"source": "test2.pdf"}},
        ],
        "images": [{"uri": "/tmp/img1.png", "caption": "Image caption 1"}],
    }
    return ret
