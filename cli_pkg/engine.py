"""Engine adapter: the ONLY module that imports existing pipeline modules."""
from __future__ import annotations

import shutil
from pathlib import Path
from captioner import CPUOnlyError
COLLECTION = "Multi_Media_Storage"
STORE_DIR = "vector_store"
TEMP_IMAGES = Path(".temp-images")
STASH = Path(".temp-images-stash")


def _stash_images() -> None:
    """Move existing temp images aside so only this source's images get captioned."""
    TEMP_IMAGES.mkdir(exist_ok=True)
    STASH.mkdir(exist_ok=True)
    for f in TEMP_IMAGES.iterdir():
        shutil.move(str(f), str(STASH / f.name))


def _restore_images() -> None:
    """Move stashed images back to the temp-images directory."""
    TEMP_IMAGES.mkdir(exist_ok=True)
    if STASH.exists():
        for f in STASH.iterdir():
            shutil.move(str(f), str(TEMP_IMAGES / f.name))
        shutil.rmtree(STASH, ignore_errors=True)


class Engine:
    """Lazy-loading adapter over the Vashist AI pipeline modules."""
    CPUOnlyError = CPUOnlyError

    def __init__(self) -> None:
        """Initialise with all lazy singletons set to None."""
        self._embeddings = None
        self._store = None
        self._retriever = None
        self._captioner = None

    def embeddings(self):
        """Return (or create) the shared Embeddings instance."""
        if self._embeddings is None:
            from embedding import Embeddings
            self._embeddings = Embeddings()
        return self._embeddings

    def store(self):
        """Return (or create) the shared VectorStore instance."""
        if self._store is None:
            from vector_storage import VectorStore
            self._store = VectorStore()
        return self._store

    def retriever(self):
        """Return (or create) the shared Retriever instance."""
        if self._retriever is None:
            from retriever import Retriever
            self._retriever = Retriever(self.store(), self.embeddings())
        return self._retriever

    def captioner(self, allow_cpu=False):
        """Return (or create) the shared CaptionGenerator instance."""
        if self._captioner is None:
            from captioner import CaptionGenerator, CPUOnlyError
            try:
                self._captioner = CaptionGenerator(allow_cpu=allow_cpu)
            except CPUOnlyError:
                # Re-raise to let the caller handle the prompt
                raise
        return self._captioner

    def all_ids(self) -> set[str]:
        """Return all current vector ids from the shared collection."""
        return set(self.store().collection.get(include=[])["ids"])

    def ingest(self, source: str, allow_cpu=False) -> list[str]:
        """Load, caption, chunk, embed and store one source. Returns new vector ids."""
        from chunking import chunking
        from document_loader import Loaders

        self.captioner(allow_cpu=allow_cpu)
        self.store()
        before = self.all_ids()
        _stash_images()
        try:
            loaders = Loaders([source])
            docs, imgs = loaders.all_doc, loaders.imgs

            if docs:
                chunks = chunking(docs)
                vectors = self.embeddings().generate_text_embedding(chunks)
                self.store().add_documents(chunks, vectors)

            if imgs:
                captioned = self.captioner().generate_caption(imgs)
                if captioned:
                    vectors = self.embeddings().generate_caption_embedding(captioned)
                    self.store().add_visuals(captioned, vectors)
        finally:
            _restore_images()
        return sorted(self.all_ids() - before)

    def delete(self, ids: list[str]) -> None:
        """Delete vectors by id, also removing any stored image files."""
        if not ids:
            return
        col = self.store().collection
        for i in range(0, len(ids), 500):
            batch = ids[i : i + 500]
            try:
                for uri in col.get(ids=batch, include=["uris"]).get("uris") or []:
                    if uri:
                        Path(uri).unlink(missing_ok=True)
            except Exception:
                pass
            col.delete(ids=batch)

    def generate_answer(self, query: str):
        """Run the generation pipeline and return AnswerResult."""
        from generation import generate_answer
        return generate_answer(self.retriever(), query)


ENGINE = Engine()
