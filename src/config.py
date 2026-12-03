from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    jina_api_key : str = ""
    log_level : str = "INFO"
    max_retries : int = 5
    cache_ttl_seconds : int = 300
    log_file_name : str = "logs.log"
    llm_model_name : str = "qwen2.5:3b"
    captioner_model_name : str = "minicpm-v4.6"
    tokenizer_model_name : str = "Qwen/Qwen2.5-3B"
    embedding_model_name : str = "nomic-embed-text"
    reranker_model_name : str = "Alibaba-NLP/gte-reranker-modernbert-base"
    model_config = {"env_file" : ".env", "extra":"ignore"}

@lru_cache
def get_settings():
    return Settings()