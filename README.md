<div align="center">

# Vashist AI

### Your Local, Privacy-First Multimodal RAG Study Companion

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM-black?style=for-the-badge&logo=ollama&logoColor=white)](https://ollama.com)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-Vector%20DB-FF6B35?style=for-the-badge)](https://www.trychroma.com)
[![Docs](https://img.shields.io/badge/Docs-Material%20for%20MkDocs-526CFE?style=for-the-badge&logo=materialformkdocs&logoColor=white)](https://aakarroy.github.io/vashist.ai/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)

**Vashist AI** is a terminal-based, fully local Retrieval-Augmented Generation (RAG) study assistant. Index PDFs, PowerPoint decks, and web pages into a persistent multimodal vector store, then chat with a local LLM grounded strictly in your selected sources—with live token streaming, rendered Unicode math, conversation history, and built-in PII protection.

**[Read the Full Documentation](https://aakarroy.github.io/vashist.ai/)** | **[Browse `docs/`](docs/index.md)**

</div>

## Demo 

<div align="center">
  <table>
    <tr>
        <img src="assests/demo.gif" alt="Demo" width="100%">
      </td>
    </tr>
  </table>
</div>

## Technical Overview

Vashist AI combines a **multimodal ingestion pipeline** with a **scoped, hybrid retrieval and streaming generation workflow**, running entirely on your machine via Ollama and local Hugging Face models:

- **Multimodal Ingestion & Indexing:** Extracts text, tables, and images from PDFs, PowerPoint presentations (`.pptx`), and web URLs (via Jina Reader, with SVG-to-PNG conversion). Text is split with tokenizer-aware chunking, images are captioned by a local vision-language model (VLM), and both text chunks and image captions are embedded with a local embedding model and stored in a persistent ChromaDB vector store.
- **Per-Chat Source Scoping:** Every conversation maintains its own attached set of sources. Queries retrieve and cache results strictly within the active conversation's scope, isolating unrelated documents across chats.
- **Hybrid Retrieval & Reranking:** Incoming queries are expanded into multiple semantic variants, matched against the scoped vector store using dense vector search and BM25 lexical retrieval, and filtered through a local cross-encoder reranker before context assembly.
- **Grounded Streaming Generation:** A meta-prompt selects a query-specific expert persona, then streams the grounded answer token-by-token into a live terminal panel. LaTeX equations (`$...$`, `$$...$$`, `\(...\)`, `\[...\]`) are converted to styled Unicode math at display time while raw LaTeX is preserved in cache and history. Deduplicated source and visual references are displayed below the answer.
- **Privacy, Caching & Persistence:** User queries are scanned and masked for PII (emails, phone numbers, SSNs, credit cards, IP addresses) before inference and storage; responses are validated before display. Answers are cached in memory with scope-aware SHA-256 keys, and conversations are persisted locally in SQLite with FTS5 full-text search.
- **Offline-First Execution:** After initial installation, all models (LLM, VLM, embeddings, tokenizer, and reranker) live locally inside the installation folder and run completely offline—no telemetry, no cloud inference, and no network access except optional web URL fetching.


## Architecture

```mermaid
graph TD
    subgraph Ingestion
        S["Sources: PDFs, PPTX, Web URLs"] --> L["Document & Image Extraction"]
        L --> T["Tokenizer-Aware Text Chunking"]
        L --> I["Local VLM Image Captioning"]
        T --> E["Local Embeddings via Ollama"]
        I --> E
        E --> DB["Persistent ChromaDB Vector Store"]
    end

    subgraph Query
        Q["User Question"] --> PII["PII Detection & Masking"]
        PII --> CACHE{"Scope-Aware Cache Hit?"}
        CACHE -->|Yes| DISP["Rendered Markdown, Unicode Math & Refs"]
        CACHE -->|No| MQ["Multi-Query Expansion"]
        MQ --> RET["Scoped Hybrid Retrieval: Dense + BM25"]
        RET --> RR["Local Cross-Encoder Reranker"]
        RR --> PER["Expert Persona Selection"]
        PER --> LLM["Streaming LLM Generation via Ollama"]
        LLM --> VAL["Output Validation & PII Check"]
        VAL --> DISP
        DISP --> HIST["Local SQLite + FTS5 History"]
    end

    DB -.-> RET
```



## Prerequisites

Ensure the following are installed and available in your `PATH`:

1. **Python 3.12+** — [python.org/downloads](https://www.python.org/downloads/)
2. **Git** — [git-scm.com/downloads](https://git-scm.com/downloads)
3. **Ollama** — [ollama.com/download](https://ollama.com/download) (must be running during setup and chat)
4. *(Optional)* **Jina Reader API Key** — Required only for web URL ingestion (set `JINA_API_KEY` in `.env`). Local PDF and PPTX workflows do not require it.



## Installation

### One-Command Install (Recommended)

Run the command for your OS to clone the project into your chosen folder, pick your virtual environment path and models on the interactive **First-Time Install** screen, download all dependencies locally, and launch Vashist AI:

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/aakarroy/vashist.ai/main/install.ps1 | iex
```

**Linux / macOS:**
```bash
curl -fsSL https://raw.githubusercontent.com/aakarroy/vashist.ai/main/install.sh | bash
```

**Installation steps prompted automatically:**
1. **Install folder:** Press **Enter** for the default (`D:\vashist.ai` on Windows when `D:\` exists, else `~/vashist.ai`) or enter a custom path.
2. **Virtual environment & models:** Press **Enter** to accept defaults or enter custom model names for:
   - LLM model (`qwen2.5:3b`)
   - Captioner VLM (`minicpm-v4.6`)
   - Tokenizer (`Qwen/Qwen2.5-3B`)
   - Embedding model (`nomic-embed-text`)
   - Reranker model (`Alibaba-NLP/gte-reranker-modernbert-base`)
3. **Automatic local setup:** Creates the virtual environment, installs dependencies and the `vashist-ai` CLI command, and downloads all models locally for offline use.

### Manual Install

```bash
git clone https://github.com/aakarroy/vashist.ai.git
cd vashist.ai
python src/setup.py
```

Then activate your virtual environment and start the CLI:

```bash
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# Linux / macOS
source .venv/bin/activate

vashist-ai
```


## CLI Commands

Launch the interactive terminal anytime with:

```bash
vashist-ai
```

| Command | Description |
|---|---|
| `/add <file\|dir\|url> ...` | Index PDFs, PPTXs, directories, or URLs into the library and attach them to the current chat |
| `/ask <question>` | Ask a question (or type plain text directly) scoped to the current chat's attached sources |
| `/sources` (`/ls`) | List all indexed sources and indicate which ones are attached to the active chat |
| `/scope` | List sources attached to the current chat |
| `/scope add <#\|path\|url>` | Attach indexed library sources to the current chat |
| `/scope remove <#\|path\|url>` | Detach sources from the current chat |
| `/remove <#\|path\|url\|all>` (`/rm`) | Permanently delete sources from the library, vector store, and every chat's scope |
| `/history` (`/hist`) | List saved conversations with message and source counts |
| `/search <query>` | Full-text search across past conversations |
| `/resume <id>` | Reopen a past conversation and continue chatting with its attached sources |
| `/new` (`/close`) | Start a fresh conversation with no sources attached |
| `/rename <id> <title>` | Rename a saved conversation |
| `/delete-chat <id>` | Delete a saved conversation |
| `/theme [key style \| reset]` | View or customize terminal styles (including `banner`, `answer`, `refs`, `math`) |
| `/clear`, `/help`, `/quit` | Clear the terminal, list commands, or exit |


## License

This project is licensed under the [MIT License](LICENSE).
