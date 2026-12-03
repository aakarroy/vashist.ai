import os
os.environ["ANONYMIZED_TELEMETRY"] = "False"
import uuid
import logging
from chromadb import PersistentClient
from chromadb.utils.embedding_functions import OpenCLIPEmbeddingFunction
from chromadb.utils.data_loaders import ImageLoader

logger = logging.getLogger(__name__)


class VectorStore:
    def __init__(self,collection_name="Multi_Media_Storage",persistent_dir=r"vector_store"):
        # print(f"Initializing Vector Storage at {persistent_dir}")
        self.collection_name = collection_name
        self.persistent_dir = persistent_dir
        self.client = None
        self.collection = None
        logger.info(f"Initializing Vector Storage at {persistent_dir}")
        self._initialise_store()
    
    def _initialise_store(self):
        os.makedirs(self.persistent_dir,exist_ok=True)
        try:
            self.client = PersistentClient(
                path = self.persistent_dir,
            )
            self.collection = self.client.get_or_create_collection(
                name = self.collection_name,
                metadata={
                    "Description": "This is a multi model collection for storing textual and visual embeddings",
                    "hnsw:space": "cosine"}
            )
        except Exception as e:
            logger.critical("Initialising of Store Failed.")

    def add_documents(self,docs,embeddings):
        # print(f"Adding documents and their embedings in vector store")
        logger.info(f"Adding documents and their embedings in vector store")
        ids = []
        metadatas = []
        document_text = []
        embedding_list = []

        for i,(doc,embed) in enumerate(zip(docs,embeddings)):
            id = f"{uuid.uuid4()}_{i}"
            ids.append(id)
            metadata = dict(doc.metadata)
            metadata["doc_index"] = i
            metadatas.append(metadata)
            document_text.append(doc.page_content)
            embedding_list.append(embed)
        try:
            self.collection.add(
                    ids = ids,
                    embeddings=embedding_list,
                    documents=document_text,
                    metadatas=metadatas,
                )
        except Exception as e:
            logger.critical("Adding Documents to Vectore Store Failed.")
            
    def add_visuals(self,imgs,embeddings):
        # print(f"Adding images and their embedings in vector store")
        logger.info(f"Adding images and their embedings in vector store")
        ids = []
        metadatas = []
        caption_text = []
        embedding_list = []
        img_paths = []

        for i,(img,embed) in enumerate(zip(imgs,embeddings)):
            id = f"{uuid.uuid4()}_{i}"
            ids.append(id)
            metadata = dict(img["metadata"])
            metadata["doc_index"] = i
            metadatas.append(metadata)
            caption_text.append(img["caption"])
            img_paths.append(img["image_path"])
            embedding_list.append(embed)
        try:
            self.collection.add(
                    ids = ids,
                    embeddings=embedding_list,
                    documents=caption_text,
                    metadatas=metadatas,
                    uris = img_paths
                )
        except Exception as e:
                    logger.critical("Adding Documents to Vectore Store Failed.")

