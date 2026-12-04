# Architecture & Code Guide

Vashist AI enforces a strict separation between **pipeline modules** (`src/`), **CLI presentation/state modules** (`cli_pkg/`), and **persistence boundaries**: only `cli_pkg/engine.py` imports pipeline modules (`src/`), only `cli_pkg/history.py` writes to SQLite (`vashist.db`), and only `cli_pkg/registry.py` writes to `sources.json`.

---

## Two-Stage Scoped Retrieval Funnel

```mermaid
flowchart TD
    Q["Raw Query"] --> MASK["PIIDetector.mask()"]
    MASK --> KEY["build_cache_key(query, sources)"]
    KEY --> HIT{"CacheLayer Hit?"}
    HIT -- Yes --> OUT["Render + Persist (from_cache=1)"]
    HIT -- No --> SCOPE{"sources == [] ?"}
    SCOPE -- Yes --> FALL["Direct Fallback LLM (no retrieval, no refs)"]
    SCOPE -- No --> MQ["multi_query() -> Query + 2 Variants"]
    MQ --> DENSE["DenseRetriever (ChromaDB cosine > 0.5, where source_key IN sources)"]
    MQ --> SPARSE["BM25Retriever (rank_bm25, filtered by source_key)"]
    DENSE --> FUSE["Retriever._fuse() Weighted RRF (0.7 / 0.3, k=60)"]
    SPARSE --> FUSE
    FUSE --> RR["ReRanker (gte-reranker-modernbert-base > 0.20)"]
    RR --> META["Meta-Prompt -> Expert Persona"]
    META --> STREAM["ChatOllama.stream() -> Token Events"]
    STREAM --> VAL["OutPutValidator (PII + Safety Check)"]
    VAL --> OUT
```

### Stage 1: Multi-Query Expansion & Hybrid Retrieval

1. **Multi-Query Expansion (`src/generation.py::multi_query`):** Prompts `qwen2.5:3b` with structured JSON output (`QueryExpansion`) to generate 2 alternate phrasings of the masked query, running retrieval across `[query, q1, q2]`.
2. **Dense Retrieval (`src/retriever.py::DenseRetriever`):** Embeds the query via `nomic-embed-text`, queries ChromaDB with `where={"source_key": {"$in": sources}}`, and keeps results with cosine similarity `1 - distance > 0.5`.
3. **BM25 Sparse Retrieval (`src/retriever.py::BM25Retriever`):** Maintains an in-memory `rank_bm25` index protected by a `threading.Lock` for atomic swaps (`refresh()`) using regex tokenization with `ENGLISH_STOP_WORDS` removed, filtering returned documents to `source_key in set(sources)`.
4. **Weighted Reciprocal Rank Fusion (`Retriever._fuse`):** Computes `weight / (rrf_k + rank)` (`weights=(0.7, 0.3)`, `rrf_k=60`), sorts descending, and slices `top_k`. `src/generation.py` deduplicates retrieved IDs across the 3 expanded queries before reranking.

### Stage 2: Cross-Encoder Reranking & Streaming

1. **Cross-Encoder Reranking (`src/reranker.py::ReRanker`):** Scores all `(query, chunk_content)` and `(query, image_caption)` pairs with `Alibaba-NLP/gte-reranker-modernbert-base` (`max_length=4096`, FP16 on CUDA) and retains entries where **`reranked_score > 0.20`** up to `top_k_texts=5` and `top_k_images=3`.
2. **Persona & Streaming (`src/generation.py::stream_answer`):** If context survived reranking, generates a single-sentence expert role (`("persona", role)`), streams answer tokens (`("token", tok)`) from `ChatOllama.stream()`, validates the complete answer (`OutPutValidator`), caches raw LaTeX keyed by `(query, sources)`, and emits `("done", AnswerResult)`. Every chunk that passed reranking is attached to `text_refs`/`image_refs`, then deduplicated at display and DB-save time in `cli_pkg/`.

---

## Privacy, Logging & Persistence

- **Shared-Console Logging (`cli_pkg/logging_setup.py`):** Configures both `logging.FileHandler` (`logs.log`, full logs) and Rich's `RichHandler` bound to the **same `Console` instance** used by `stream_render.py` and `cmd_ask`. A console-only filter drops `httpx` and `httpcore` records below `WARNING` so Ollama HTTP logs never corrupt the active `Live` panel.
- **Live Display & Math (`cli_pkg/stream_render.py`, `cli_pkg/math_render.py`, `cli_pkg/render.py`):** Keeps `Thinking...` spinner active until the first token, renders inside `Live(transient=True, vertical_overflow="crop")` only on interactive terminals (`console.is_terminal`), converts LaTeX to Rich-styled Unicode math on display only, and cleans up safely on ++ctrl+c++.
- **SQLite Schema & Migrations (`cli_pkg/migrations.py`, `cli_pkg/history.py`):**
  - **Migration 1:** `conversations`, `messages` (`pii_masked`, `from_cache`, `latency_ms`, `model`), `message_references`, and `messages_fts` (`fts5`) kept in sync via SQLite `AFTER INSERT`/`DELETE`/`UPDATE` triggers.
  - **Migration 2:** `conversation_sources` (composite key `(conversation_id, source_path)` with `ON DELETE CASCADE`) and automatic backfill of existing v1 conversations. `PRAGMA foreign_keys = ON` is enabled on every connection, and empty 0-message chats are purged on startup.

---

## Repository Module Reference

### `src/` Pipeline & Entry Modules

| Module | Responsibility | Key Symbols |
|---|---|---|
| `src/cli.py` | CLI entry point, offline HF flags, editable check, REPL/one-shot loop | `main()`, `_init_logging()`, `_check_editable_install()` |
| `src/main.py` | Legacy standalone pipeline runner over `data/` | `main()` |
| `src/setup.py` | Interactive/automated setup, dual-registry verification, offline cache & `Modelfile` | `verify_models()`, `install_verified_models()`, `prompt_modelfile_content()` |
| `src/config.py` | Pydantic settings loaded from `.env` and cached as a singleton | `Settings`, `get_settings()` |
| `src/document_loader.py` | Extraction of PDFs, `.pptx` decks, Jina URLs, atomic tables, and SVGs | `Loaders`, `UrlLoader`, `_extract_markdown_tables_from_text()` |
| `src/captioner.py` | Size/resolution filtering, resizing, and local VLM captioning (`minicpm-v4.6`) | `CaptionGenerator`, `CPUOnlyError`, `CAPTION_PROMPT` |
| `src/chunking.py` | Offline Qwen2.5 tokenizer-calibrated splitting (`512`/`75`), table bypass | `chunking()`, `_get_tokenizer()` |
| `src/embedding.py` | Ollama query, chunk, and image-caption embeddings (`nomic-embed-text`) | `Embeddings` |
| `src/vector_storage.py` | Persistent ChromaDB cosine collection storage and URI tracking | `VectorStore` |
| `src/retriever.py` | Scoped dense, BM25 sparse, and weighted RRF fusion retrieval | `DenseRetriever`, `BM25Retriever`, `Retriever` |
| `src/reranker.py` | Cross-encoder scoring (`gte-reranker-modernbert-base`) and `> 0.20` cutoff | `ReRanker` |
| `src/generation.py` | Multi-query expansion, persona meta-prompt, streaming & sync RAG answers | `AnswerResult`, `stream_answer()`, `generate_answer()`, `multi_query()`, `build_cache_key()` |
| `src/security.py` | Regex PII detection/redaction and output safety validation | `PIIDetector`, `OutPutValidator` |
| `src/cache.py` | SHA-256 keyed in-memory response cache with TTL eviction | `CacheLayer`, `cached` |

### `cli_pkg/` Modular CLI Package

| Module | Responsibility | Key Symbols |
|---|---|---|
| `cli_pkg/engine.py` | Single allowed boundary importing `src/` modules + `source_key` Chroma tagging | `Engine`, `ENGINE` |
| `cli_pkg/dispatcher.py` | Command parsing, routing table, `/theme`, `/help`, `/clear` | `handle()`, `cmd_theme()`, `cmd_help()`, `cmd_clear()` |
| `cli_pkg/commands_ask.py` | `/ask` flow, PII masking, scope resolution, cache check, and history persistence | `cmd_ask()` |
| `cli_pkg/commands_sources.py` | `/add`, `/sources`, and `/remove` handlers + GPU/CPU fallback confirmation | `cmd_add()`, `cmd_sources()`, `cmd_remove()` |
| `cli_pkg/commands_scope.py` | `/scope`, `/scope add`, and `/scope remove` handlers | `cmd_scope()` |
| `cli_pkg/commands_history.py` | `/history`, `/new`, `/rename`, `/delete-chat` handlers | `cmd_history()`, `cmd_new()`, `cmd_rename()`, `cmd_delete_chat()` |
| `cli_pkg/commands_resume.py` | `/resume` replay with Unicode math rendering and `/close` alias | `cmd_resume()`, `cmd_close()` |
| `cli_pkg/commands_search.py` | `/search` FTS5 full-text query handler | `cmd_search()` |
| `cli_pkg/stream_render.py` | Spinner-to-`Live` handoff, height clipping, non-terminal fallback, Ctrl+C cleanup | `stream_answer()` |
| `cli_pkg/render.py` | Banner, Markdown + `_MathMarkdown` segment styling, deduplicated references | `banner()`, `render_answer()`, `render_references()`, `rich_math_text()` |
| `cli_pkg/math_render.py` | Display-time LaTeX-to-Unicode converter skipping code blocks and currency | `render_math()` |
| `cli_pkg/theme.py` | Named Rich theme keys, style validation, `theme.json` persistence | `DEFAULT_THEME`, `load_theme()`, `save_theme()` |
| `cli_pkg/logging_setup.py` | Shared-console `RichHandler` + `httpx`/`httpcore` INFO console filter | `configure_logging()` |
| `cli_pkg/install_wizard.py` | First-time `.env` wizard and `src/setup.py` launcher | `run_install_page()`, `needs_first_time_setup()`, `write_env_file()` |
| `cli_pkg/inputs.py` | Quoted argument splitting, recursive folder resolution, URL detection | `split_args()`, `is_url()`, `resolve_inputs()` |
| `cli_pkg/registry.py` | JSON persistence for `sources.json` | `load_registry()`, `save_registry()` |
| `cli_pkg/scope.py` | Per-conversation source list resolution and attach/detach helpers | `get_active_scope()`, `attach_to_active_chat()`, `remove_source_everywhere()` |
| `cli_pkg/history.py` | Sole SQLite access layer: conversations, messages, refs, scope queries, purge | `init_db()`, `save_exchange()`, `get_conversation()`, `list_conversations()` |
| `cli_pkg/history_persist.py` | Active conversation state, reference deduplication, structured exchange saving | `persist_exchange()`, `ensure_conversation_id()` |
| `cli_pkg/history_search.py` | Safe FTS5 query builder and snippet fetcher | `search_conversations()` |
| `cli_pkg/migrations.py` | Versioned SQLite DDL (`PRAGMA user_version`), FTS5 triggers, v1->v2 backfill | `migrate()` |

### `tests/` Hermetic Test Suite

All `127` tests run offline without Ollama or touching `vashist.db`, `sources.json`, `theme.json`, or `vector_store/`:

- **Pipeline & Generation:** `conftest.py`, `test_generation_helpers.py`, `test_generation_answer.py`, `test_generation_char.py`, `test_generation_stream.py`, `test_generation_stream_errors.py`, `test_retriever.py`, `test_chroma_scope.py`
- **CLI, Inputs & Rendering:** `test_cli_editable.py`, `test_cli_helpers.py`, `test_cli_inputs.py`, `test_cli_registry_theme.py`, `test_cli_render.py`, `test_commands_ask_scope.py`, `test_commands_ask_stream.py`, `test_math_render.py`, `test_stream_live_and_math.py`, `test_logging_and_refs.py`
- **Database, Scope & Search:** `test_migrations.py`, `test_history_core.py`, `test_history_commands.py`, `test_persist_structured.py`, `test_scope_db.py`, `test_scope_commands.py`, `test_search_helpers.py`, `test_search_core.py`, `test_search_basic.py`, `test_search_advanced.py`, `test_view_state_helpers.py`, `test_view_state_basic.py`, `test_view_state_advanced.py`
- **Installer & Setup:** `test_install_wizard.py`, `test_setup_installer.py`
