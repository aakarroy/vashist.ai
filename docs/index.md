# Vashist AI

**Your offline-first, privacy-preserving multimodal RAG study assistant in the terminal.**

Vashist AI indexes PDFs, PowerPoint decks (`.pptx`), and web pages into a persistent local vector database, captions extracted diagrams with a local vision-language model, and answers your questions using locally hosted LLMs—with live token streaming, rendered Unicode math, scoped citations, conversation history, and built-in PII redaction.

---

## Core Capabilities

| Capability | Implementation in Vashist AI |
|---|---|
| **Scoped Hybrid Search** | Combines ChromaDB dense cosine similarity (`1 - distance > 0.5`) with thread-safe `rank_bm25` lexical retrieval via weighted Reciprocal Rank Fusion (`0.7` dense / `0.3` sparse, `rrf_k=60`), filtered strictly per chat by `source_key`. |
| **ModernBERT Reranking** | Rescores candidate chunks and image captions with `Alibaba-NLP/gte-reranker-modernbert-base` (FP16 on CUDA, CPU fallback), retaining items above `0.20` (`top_k_texts=5`, `top_k_images=3`). |
| **Atomic Table Parsing** | Detects PDF tables (`PyMuPDF` `find_tables()`), `.pptx` tables, and GitHub-Flavored Markdown tables, keeping them intact without splitting across chunk boundaries. |
| **Local Visual Captioning** | Filters meaningful extracted figures (`> 5 KB` and `> 500×500 px`), converts `.svg` web assets to `.png`, resizes to `1280×1280`, and captions them locally via `minicpm-v4.6`. |
| **Live Streaming & Math** | Streams tokens into a height-clipped Rich `Live` panel while rendering LaTeX (`$...$`, `$$...$$`, `\(...\)`, `\[...\]`) as styled Unicode math via `unicodeit`, storing raw LaTeX in cache and history. |
| **Privacy & History** | Masks PII (emails, phones, SSNs, credit cards, IPs) in queries before inference and storage, validates LLM outputs, and persists chats in SQLite with FTS5 full-text search. |

---

## System Architecture

```mermaid
flowchart TD
    subgraph Ingestion["Multimodal Ingestion Pipeline"]
        SRC["PDFs, PPTX Decks, Web URLs"] --> LDR["Loaders (PyMuPDF, python-pptx, Jina Reader)"]
        LDR --> SPLIT["Tokenizer-Aware Chunking (Qwen2.5-3B, 512/75)"]
        LDR --> CAP["VLM Captioning (minicpm-v4.6 via Ollama)"]
        SPLIT --> EMB["Embeddings (nomic-embed-text via Ollama)"]
        CAP --> EMB
        EMB --> CHROMA[("Persistent ChromaDB Vector Store")]
    end

    subgraph Query["Scoped Streaming Q&A Pipeline"]
        USR["User Question"] --> PII["PII Detection & Masking"]
        PII --> CACHE{"Scope-Aware Cache Hit?"}
        CACHE -- Yes --> DISP["Rich Markdown + Unicode Math + Deduped Refs"]
        CACHE -- No --> EXP["Multi-Query Expansion (qwen2.5:3b)"]
        EXP --> RET["Scoped Hybrid Retrieval (Dense + BM25 RRF)"]
        CHROMA -.-> RET
        RET --> RR["Cross-Encoder Reranker (gte-reranker-modernbert-base)"]
        RR --> PER["Expert Persona Meta-Prompt"]
        PER --> LLM["Streaming Generation (ChatOllama)"]
        LLM --> VAL["Output Validator (PII & Safety)"]
        VAL --> DISP
        DISP --> DB[("SQLite vashist.db + FTS5 Search")]
    end
```

---

## Jump Right In

- **[Getting Started](getting-started.md)** — Prerequisites, one-command Windows/Unix install, model registry verification, `Modelfile` setup, and a 5-minute quickstart.
- **[Supported Documents](supported-documents.md)** — How PDFs, `.pptx` decks, web URLs, tables, and extracted diagrams are parsed, captioned, chunked, and tagged.
- **[CLI Commands](commands.md)** — Complete interactive REPL and one-shot command reference, theming, and troubleshooting.
- **[Architecture & Code Guide](architecture.md)** — Deep dive into the two-stage retrieval funnel, SQLite schema, logging architecture, and module-by-module code map.
- **[Configuration & Testing](configuration.md)** — Environment variables, `Modelfile` customization, retrieval parameter tuning, and the `pytest` suite.
