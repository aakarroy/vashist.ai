import os
from pathlib import Path
HF_CACHE_DIR = str(Path(__file__).resolve().parents[1] / "hugging-face")
os.environ["HF_HOME"] = HF_CACHE_DIR
os.environ["HF_HUB_CACHE"] = str(Path(HF_CACHE_DIR) / "hub")
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
import time
import logging
from langchain_text_splitters import RecursiveCharacterTextSplitter
from transformers import AutoTokenizer
from functools import lru_cache
from config import get_settings

settings = get_settings()

logger = logging.getLogger(__name__)
MODEL_NAME = f"{settings.tokenizer_model_name}"

LOCAL_TOKENIZER_DIR = Path(HF_CACHE_DIR) / "qwen_tokenizer"

@lru_cache
def _get_tokenizer():
    return AutoTokenizer.from_pretrained(
        str(LOCAL_TOKENIZER_DIR),
        local_files_only=True,
    )

def chunking(all_doc):
    # print(f"Chunking {len(all_doc)} docs to chunks according to Qwen Tokens..")
    logger.info(f"Chunking {len(all_doc)} docs to chunks according to Qwen Tokens..")
    text_splitter = RecursiveCharacterTextSplitter.from_huggingface_tokenizer(
        tokenizer = _get_tokenizer(),
        chunk_size=512,
        chunk_overlap=75,
        separators = ["\n\n","\n"," ",""]
    )
    prose_docs = [d for d in all_doc if d.metadata.get("type") != "table"]
    table_docs = [d for d in all_doc if d.metadata.get("type") == "table"]
    chunks = text_splitter.split_documents(prose_docs) + table_docs
    # print(f"Converted {len(all_doc)} docs to {len(chunks)} chunks")
    logger.info(f"Converted {len(all_doc)} docs to {len(chunks)} chunks")
    time.sleep(1)
    return chunks

chunking([])