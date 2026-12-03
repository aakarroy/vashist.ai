import time
import tqdm
import logging
import ollama
from config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)
class Embeddings():
    def __init__(self,model_name=f"{settings.embedding_model_name}"):
        self.model_name = model_name
    
    def generate_query_embeddings(self,query):
        # print("Generating Query Embeddings...")
        logger.info("Generating Query Embeddings...")
        time.sleep(1)
        try:
            response = ollama.embed(model=self.model_name, input=query)
        except Exception as e:
            logger.critical("Embedding Query Failed.")
        return response["embeddings"][0]

    def generate_text_embedding(self,chunks,batch_size=16):
        # print("Generating Text Embeddings...")
        logger.info("Generating Text Embeddings...")
        time.sleep(1)
        texts = [chunk.page_content for chunk in chunks]
        text_embedding = []
        for i in tqdm.tqdm(range(0,len(chunks),batch_size),desc="Encoding Text Chunks"):
            batch = texts[i:i+batch_size]
            try:
                response = ollama.embed(model=self.model_name,input=batch,options={"num_ctx": 8192})
                text_embedding.extend(response["embeddings"])
            except Exception as e:
                        logger.critical("Embedding Text Failed.")
        return text_embedding    

    def generate_caption_embedding(self,imgs,batch_size=16):
        # print("Generating Visual Embeddings...")
        logger.info("Generating Visual Embeddings...")
        captions = [img["caption"] for img in imgs]
        caption_embedding = []
        for i in tqdm.tqdm(range(0,len(captions),batch_size),desc="Encoding Images Captions"):
            batch = captions[i:i+batch_size]
            try:
                response = ollama.embed(model=self.model_name,input=batch,options={"num_ctx": 8192})
                caption_embedding.extend(response["embeddings"])
            except Exception as e:
                        logger.critical("Embedding Captions Failed.")
        return caption_embedding

