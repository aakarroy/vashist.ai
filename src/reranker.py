import os
from pathlib import Path
HF_CACHE_DIR = str(Path(__file__).resolve().parents[1] / "hugging-face")
os.environ["HF_HOME"] = HF_CACHE_DIR
os.environ["HF_HUB_CACHE"] = str(Path(HF_CACHE_DIR) / "hub")
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
import logging
from config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)
logging.getLogger("sentence_transformers").setLevel(logging.WARNING)

class ReRanker:
    def __init__(self,model_name:str=f"{settings.reranker_model_name}",max_length:int=4096) -> None:
        import torch
        from sentence_transformers import CrossEncoder
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        model_kwargs = {"dtype" : torch.float16} if self.device=="cuda" else {}
        self.model = CrossEncoder(
            model_name_or_path=model_name,
            max_length=max_length,
            device=self.device,
            model_kwargs=model_kwargs,
            local_files_only=True
        )

    def rerank(self,query:str,retrieved_docs:dict,top_k_texts:int=5,top_k_images:int=3):
        logger.info(f"Loading ReRanker.....")
        texts = retrieved_docs["texts"]
        images = retrieved_docs["images"]
        if not texts and not images:
            return retrieved_docs
        pairs = [(query,text["content"]) for text in texts] + [(query,img["caption"]) for img in images]
        scores = self.model.predict(pairs)
        text_scores = scores[:len(texts)]
        img_scores = scores[len(texts):]

        for item,score in zip(texts,text_scores):
            # print(score)
            item["reranked_score"] = round(float(score),4)
        for item,score in zip(images,img_scores):
            # print(score)
            item["reranked_score"] = round(float(score),4)

        reranked_texts = [item for item in sorted(texts,key=lambda x: x["reranked_score"],reverse=True) if item["reranked_score"]>0.20][:top_k_texts]
        reranked_imgs = [item for item in sorted(images,key=lambda x: x["reranked_score"],reverse=True) if item["reranked_score"]>0.20][:top_k_images]
        # print(reranked_imgs)
        # print(reranked_texts)
        return {
            "texts" : reranked_texts,
            "images" : reranked_imgs
        }