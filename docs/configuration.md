# Configuration, Tuning & Testing

All application settings live in `.env` (loaded via `pydantic-settings` in `src/config.py`) alongside `Modelfile` and runtime environment variables.

---

## `.env` Settings (`src/config.py`)

| Environment Variable | Type | Default | Description |
|---|---|---|---|
| `JINA_API_KEY` | `str` | `""` | API key for Jina Reader (`https://r.jina.ai/`) URL ingestion |
| `LOG_LEVEL` | `str` | `"INFO"` | Root logging threshold (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `LOG_FILE_NAME` | `str` | `"logs.log"` | Path to the structured file log (receives all levels including `httpx`) |
| `MAX_RETRIES` | `int` | `5` | Configured retry ceiling |
| `CACHE_TTL_SECONDS` | `int` | `300` | In-memory response cache TTL in seconds |
| `LLM_MODEL_NAME` | `str` | `"qwen2.5:3b"` | Ollama chat/persona/query-expansion model |
| `CAPTIONER_MODEL_NAME` | `str` | `"minicpm-v4.6"` | Ollama vision-language model for image captioning |
| `TOKENIZER_MODEL_NAME` | `str` | `"Qwen/Qwen2.5-3B"` | Hugging Face tokenizer ID saved to `hugging-face/qwen_tokenizer/` |
| `EMBEDDING_MODEL_NAME` | `str` | `"nomic-embed-text"` | Ollama embedding model for text and captions |
| `RERANKER_MODEL_NAME` | `str` | `"Alibaba-NLP/gte-reranker-modernbert-base"` | Hugging Face CrossEncoder model ID |

Example `.env`:

```dotenv
JINA_API_KEY=
LOG_LEVEL=INFO
CACHE_TTL_SECONDS=300
LOG_FILE_NAME=logs.log
LLM_MODEL_NAME=qwen2.5:3b
CAPTIONER_MODEL_NAME=minicpm-v4.6
TOKENIZER_MODEL_NAME=Qwen/Qwen2.5-3B
EMBEDDING_MODEL_NAME=nomic-embed-text
RERANKER_MODEL_NAME=Alibaba-NLP/gte-reranker-modernbert-base
```

---

## Runtime Environment Variables

| Variable | Set By | Purpose |
|---|---|---|
| `HF_HOME`, `HF_HUB_CACHE` | `src/cli.py`, `src/setup.py`, `src/reranker.py`, `src/chunking.py` | Keeps all Hugging Face weights and tokenizers inside `<project-root>/hugging-face/` |
| `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` | `src/cli.py` (`"1"`), `src/setup.py` (`"0"`) | Guarantees zero Hugging Face network access after setup completes |
| `OLLAMA_MODELS` | `src/cli.py`, `src/setup.py` | Stores Ollama model blobs in `<project-root>/ollama_models/` when present |
| `OLLAMA_HOST` | Ollama / User env | Optional custom Ollama daemon endpoint (default `http://127.0.0.1:11434`) |
| `ANONYMIZED_TELEMETRY` | `src/cli.py`, `src/vector_storage.py` | Fixed to `"False"` to disable ChromaDB telemetry |
| `TQDM_DISABLE` | `src/cli.py` | Defaults to `"0"` so embedding/captioning progress bars remain visible |
| `VASHIST_SKIP_SETUP` | User / Test env | Set to `"1"` to bypass the first-time install wizard when `.env` is absent |

---

## Customizing `Modelfile`

`Modelfile` defines the custom `vashistAI` Ollama image created during `src/setup.py`:

```dockerfile
FROM qwen2.5:3b
PARAMETER temperature 0.1
PARAMETER num_ctx 8192
PARAMETER top_p 0.9

SYSTEM """
You are Vashist AI, a strict local knowledge assistant. 
Answer the user's question using ONLY the context provided in the prompt. 
If the answer is not explicitly present in the context, reply with: "I do not have enough information in the provided documents to answer this."
Do not hallucinate or use outside knowledge.
"""
```

After editing `Modelfile`, rebuild the local Ollama model:

```bash
ollama create vashistAI -f Modelfile
```

---

## Tuning Retrieval, Chunking & Reranking

| Parameter | Location | Default | Effect |
|---|---|---|---|
| `chunk_size`, `chunk_overlap` | `src/chunking.py::chunking()` | `512`, `75` | Token window and overlap per prose chunk (tables remain unsplit); requires re-indexing on change |
| `score_threshold` | `src/retriever.py::Retriever.retrieve()` | `0.5` | Minimum cosine similarity (`1 - distance`) from ChromaDB before RRF fusion |
| `top_k`, `weights`, `rrf_k` | `src/retriever.py::Retriever` | `10`, `(0.7, 0.3)`, `60` | Per-retriever candidate count and dense vs. BM25 fusion weighting |
| `reranked_score` cutoff | `src/reranker.py::ReRanker.rerank()` | `> 0.20` | Minimum CrossEncoder score required for a chunk/caption to enter the LLM prompt |
| `top_k_texts`, `top_k_images` | `src/reranker.py::ReRanker.rerank()` | `5`, `3` | Maximum reranked text chunks and image captions passed to generation |

---

## Running Tests

The test suite uses in-memory SQLite (`:memory:`), temporary Chroma directories, and mocked Ollama/HF boundaries—no live Ollama server or internet connection is required.

```bash
# Run the full test suite (127 tests)
pytest -q

# Collect and inspect all test cases without executing
pytest --collect-only -q

# Run targeted suites
pytest tests/test_math_render.py tests/test_logging_and_refs.py -v
pytest tests/test_setup_installer.py tests/test_install_wizard.py -v
```
