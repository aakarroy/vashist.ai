import time
import logging
from langchain_community.retrievers import BM25Retriever as BM25R
from langchain_core.documents import Document
import re
import threading
from collections import defaultdict
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

logger = logging.getLogger(__name__)

class DenseRetriever:
    def __init__(self,vector_store,embedding):
        self.vector_store = vector_store
        self.embedding = embedding

    def retrieve(self,query,top_k,score_threshold,sources=None):
        if sources is not None and len(sources) == 0:
            return {"texts": [], "images": []}
        # print(f"Query: {query}\n Top_k: {top_k}\n Score Threshold: {score_threshold}")
        logger.warning(f"Query length: {len(query)} chars, Top_k: {top_k}, Score Threshold: {score_threshold}")
        time.sleep(1)
        query_embedding = self.embedding.generate_query_embeddings([query])
        # print(f"Retrieving docs...")
        logger.info("Retrieving docs...")

        time.sleep(1)
        query_kwargs = {
            "n_results": top_k,
            "include": ["uris", "documents", "distances", "metadatas"],
        }
        if sources is not None:
            query_kwargs["where"] = {"source_key": {"$in": sources}}
        results = self.vector_store.collection.query(query_embedding, **query_kwargs)
        retrived_docs = {
            "texts" : [],
            "images": []
        }

        if(results['documents'] and results["documents"][0]):
            documents = results["documents"][0]
            uris = results["uris"][0]
            distances = results["distances"][0]
            metadatas = results["metadatas"][0]
            ids = results["ids"][0]

            for (doc,uri,dist,metadata,id) in (zip(documents,uris,distances,metadatas,ids)):
                similarity_score = 1-dist
                if(similarity_score > score_threshold):
                    if uri:
                        retrived_docs["images"].append({
                            "id" : id,
                            "distance" : dist,
                            "metadata" : metadata,
                            "uri" : uri,
                            "caption": doc
                        })
                        # print(f"for: {id} -> {uri} images retrieved.")
                        logger.info(f"for: {id} -> {uri} images retrieved.")
                    elif doc:
                        retrived_docs["texts"].append({
                            "id" : id,
                            "distance" : dist,
                            "metadata" : metadata,
                            "content" : doc,
                        })
            # print(f"{len(retrived_docs["images"])} images retrieved\n{len(retrived_docs["texts"])} docs retrieved.")
            logger.info(f"{len(retrived_docs["images"])} images retrieved\n{len(retrived_docs["texts"])} docs retrieved.")
            return retrived_docs
        else:
            print(f"No related documents found.")
            return retrived_docs

class BM25Retriever:
    def __init__(self,vector_store) -> None:
        self.vector_store = vector_store
        self._lock = threading.Lock()
        self.retriever = None
        self.refresh()

    def _preprocess(self,text:str):
        tokens = re.findall(r"\w+",text.lower())
        return [token for token in tokens if token not in ENGLISH_STOP_WORDS]

    def refresh(self) -> None:
        """Reload all documents from ChromaDB and atomically swap the BM25 index."""
        docs = self._load_all_docs_fron_chromadb()

        # Guard against an empty ChromaDB collection (rank_bm25 crashes on empty lists)
        if not docs:
            with self._lock:
                self.retriever = None
            logger.warning("ChromaDB is empty; BM25 index cleared.")
            return

        new_retriever = BM25R.from_documents(
            documents=docs,
            preprocess_func=self._preprocess,
        )

        # Atomic swap ensures live queries never read a half-built index
        with self._lock:
            self.retriever = new_retriever

        logger.info(f"BM25 index refreshed with {len(docs)} documents.")

    def _load_all_docs_fron_chromadb(self):
        all_docs = self.vector_store.collection.get(
            include = ["documents","metadatas","uris"]
        )
        # print(all_docs)
        print(all_docs.keys())
        ids = all_docs["ids"]
        texts = all_docs["documents"]
        metadatas = all_docs["metadatas"]
        uris = all_docs["uris"]

        docs = []
        for id,text,metadata,uri in zip(ids,texts,metadatas,uris):
            metadata["id"] = id
            if uri:
                metadata["uri"] = uri 
                docs.append(
                    Document(page_content=text,metadata=metadata)
                )
        return docs


    def retrieve(self,query,top_k=10,sources=None):
        if sources is not None and len(sources) == 0:
            return {"texts": [], "images": []}
        with self._lock:
            retriever = self.retriever

        if retriever is None:
            return {"texts": [], "images": []}
        retriever.k = top_k
        docs = retriever.invoke(query)
        if sources is not None:
            allowed = set(sources)
            docs = [d for d in docs if d.metadata.get("source_key") in allowed]
        retrived_docs = {
            "texts" : [],
            "images": []
        }
        for doc in docs:
            metadata = doc.metadata
            id = metadata["id"]
            uri = metadata["uri"]
            if uri:
                retrived_docs["images"].append({
                              "id" : id,
                              "metadata" : metadata,
                               "uri" : uri,
                               "caption": doc.page_content
                  })
                # logger.info(f"for: {id} -> {uri} images retrieved.")
            elif doc:
                  retrived_docs["texts"].append({
                      "id" : id,
                      "metadata" : metadata,
                      "content" : doc.page_content,
                  })
            else:
                print(f"No related documents found (By BM25)")
        return retrived_docs


class Retriever:
    def __init__(self,vector_store,embedding,weights=(0.7,0.3),rrf_k=60):
            self.vector_store = vector_store
            self.embedding = embedding
            self.dense_retriever = DenseRetriever(self.vector_store,self.embedding)
            self.bm25_retriever = BM25Retriever(self.vector_store)
            self.weights = weights
            self.rrf_k = rrf_k

    def _fuse(self, dense_items, sparse_items, top_k):
        scores = defaultdict(float)
        merged = {}
        dense_weight, sparse_weight = self.weights

        for rank, item in enumerate(dense_items, start=1):
            key = item.get("id") or item.get("uri") or item.get("content")
            scores[key] += dense_weight / (self.rrf_k + rank)
            merged[key] = item

        for rank, item in enumerate(sparse_items, start=1):
            key = item.get("id") or item.get("uri") or item.get("content")
            scores[key] += sparse_weight / (self.rrf_k + rank)
            merged.setdefault(key, item)

        ranked_keys = sorted(scores, key=scores.get, reverse=True)[:top_k]
        to_return = [{**merged[k], "rrf_score": scores[k]} for k in ranked_keys]

        return to_return

    def retrieve(self, query, top_k=10, score_threshold=0.5, sources=None):
        if sources is not None and len(sources) == 0:
            return {"texts": [], "images": []}
        if sources is None:
            dense_res = self.dense_retriever.retrieve(query, top_k=top_k, score_threshold=score_threshold)
            sparse_res = self.bm25_retriever.retrieve(query, top_k=top_k)
        else:
            dense_res = self.dense_retriever.retrieve(query, top_k=top_k, score_threshold=score_threshold, sources=sources)
            sparse_res = self.bm25_retriever.retrieve(query, top_k=top_k, sources=sources)

        return {
            "texts": self._fuse(dense_res["texts"], sparse_res["texts"], top_k),
            "images": self._fuse(dense_res["images"], sparse_res["images"], top_k),
        }