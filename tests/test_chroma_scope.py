"""Hermetic real-ChromaDB tests for source_key tagging, backfill, and scope filtering."""
from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
for p in (str(ROOT_DIR), str(SRC_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

_REAL_PREFIXES = ("chromadb", "pydantic_settings")


class TestChromaScope(unittest.TestCase):
    """Test source_key metadata merge, backfill, and retrieval isolation on real ChromaDB."""

    @classmethod
    def setUpClass(cls):
        cls._saved_modules = dict(sys.modules)
        try:
            for name in list(sys.modules):
                if (name == "retriever" or any(name == p or name.startswith(p + ".") for p in _REAL_PREFIXES)):
                    if isinstance(sys.modules[name], MagicMock):
                        sys.modules.pop(name, None)
            cls.chromadb = importlib.import_module("chromadb")
            cls.retriever_mod = importlib.import_module("retriever")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        for name in list(sys.modules):
            if name not in cls._saved_modules:
                sys.modules.pop(name, None)
        for name, mod in cls._saved_modules.items():
            sys.modules[name] = mod

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.client = self.chromadb.PersistentClient(path=self.tmp_dir.name)
        self.col = self.client.get_or_create_collection(
            "test_scope_col", metadata={"hnsw:space": "cosine"}
        )

    def tearDown(self):
        try:
            self.client.clear_system_cache()
        except Exception:
            pass
        self.tmp_dir.cleanup()

    def test_chroma_update_merges_source_key_preserving_metadata(self):
        """collection.update merges source_key without dropping existing metadata keys."""
        self.col.add(
            ids=["t1"],
            embeddings=[[1.0, 0.0, 0.0]],
            documents=["chunk 1"],
            metadatas=[{"source": "a.pdf", "page": 3}],
        )
        self.col.update(ids=["t1"], metadatas=[{"source_key": "/abs/a.pdf"}])
        meta = self.col.get(ids=["t1"], include=["metadatas"])["metadatas"][0]
        self.assertEqual(meta["source"], "a.pdf")
        self.assertEqual(meta["page"], 3)
        self.assertEqual(meta["source_key"], "/abs/a.pdf")

    def test_engine_tag_source_and_backfill_idempotent(self):
        """Engine.tag_source and backfill_source_keys tag text and image vectors idempotently."""
        from cli_pkg.engine import Engine

        self.col.add(
            ids=["txt1", "img1"],
            embeddings=[[1.0, 0.0, 0.0], [0.9, 0.1, 0.0]],
            documents=["text doc", "image caption"],
            metadatas=[{"source": "a.pdf", "page": 1}, {"source": "a.pdf"}],
            uris=[None, "/tmp/img1.png"],
        )
        eng = Engine()
        fake_store = MagicMock(collection=self.col)
        reg = [{"path": "/abs/a.pdf", "ids": ["txt1", "img1"]}]
        with patch.object(eng, "store", return_value=fake_store):
            self.assertEqual(eng.backfill_source_keys(reg), 1)
            self.assertEqual(eng.backfill_source_keys(reg), 0)

        metas = self.col.get(ids=["txt1", "img1"], include=["metadatas"])["metadatas"]
        self.assertEqual([m["source_key"] for m in metas], ["/abs/a.pdf", "/abs/a.pdf"])
        self.assertEqual(metas[0]["page"], 1)

    def test_chat_a_vectors_not_returned_for_chat_b_scope(self):
        """Filtered retrieval in real Chroma returns only chat B's text and image vectors."""
        from cli_pkg.engine import Engine

        self.col.add(
            ids=["a_txt", "a_img", "b_txt", "b_img"],
            embeddings=[[1.0, 0.0, 0.0], [0.99, 0.01, 0.0], [0.8, 0.2, 0.0], [0.79, 0.21, 0.0]],
            documents=["Alpha text", "Alpha image caption", "Beta text", "Beta image caption"],
            metadatas=[{"source": "a.pdf"}, {"source": "a.pdf"}, {"source": "b.pdf"}, {"source": "b.pdf"}],
            uris=[None, "/tmp/a.png", None, "/tmp/b.png"],
        )
        eng = Engine()
        fake_store = MagicMock(collection=self.col)
        with patch.object(eng, "store", return_value=fake_store):
            eng.tag_source(["a_txt", "a_img"], "/abs/a.pdf")
            eng.tag_source(["b_txt", "b_img"], "/abs/b.pdf")

        fake_emb = MagicMock()
        fake_emb.generate_query_embeddings.return_value = [[1.0, 0.0, 0.0]]
        ret = self.retriever_mod.Retriever(fake_store, fake_emb)

        res_b = ret.retrieve("Alpha", top_k=5, score_threshold=0.0, sources=["/abs/b.pdf"])
        self.assertEqual([t["id"] for t in res_b["texts"]], ["b_txt"])
        self.assertEqual([i["id"] for i in res_b["images"]], ["b_img"])

        res_all = ret.retrieve("Alpha", top_k=5, score_threshold=0.0, sources=None)
        self.assertIn("a_txt", [t["id"] for t in res_all["texts"]])


if __name__ == "__main__":
    unittest.main()
