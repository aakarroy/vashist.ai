# Getting Started

This guide walks through prerequisites, installing Vashist AI with either the one-command installer or manual developer setup, bootstrapping local models, and running your first grounded Q&A session.

---

## Prerequisites

| Requirement | Version / Details | Required? |
|---|---|---|
| **Python** | `3.12+` (with `venv` and `pip`) | Yes |
| **Git** | Any modern release on `PATH` | Yes |
| **Ollama** | Local runtime (`ollama` CLI + daemon running) | Yes |
| **NVIDIA CUDA GPU** | Accelerates `CrossEncoder` reranking (FP16) and Ollama inference | Optional (CPU fallback supported) |
| **Jina Reader API Key** | `JINA_API_KEY` for `https://r.jina.ai/` URL fetching | Optional (not needed for PDFs/PPTXs) |

!!! note "CPU Fallback for Image Captioning"
    During `/add` ingestion on a machine without CUDA, `CaptionGenerator` detects CPU-only execution if strict GPU mode is requested (`allow_cpu=False` inside `cli_pkg/engine.py`) and prompts you to confirm before running `minicpm-v4.6` image captioning on CPU.

---

## Installation

Choose the automated one-command installer or clone and set up the editable developer workspace manually.

=== "One-Command Install (Recommended)"

    Run the installer for your OS. It clones Vashist AI, creates `<install-folder>/.venv`, installs all Python dependencies plus `vashist-ai` in editable mode (`pip install -e .`), registers `vashist-ai` on your user `PATH`, and launches the **First-Time Install** wizard.

    === "Windows (PowerShell)"

        ```powershell
        irm https://raw.githubusercontent.com/aakarroy/vashist.ai/main/install.ps1 | iex
        ```

        When prompted for `Install folder`, press ++enter++ for `D:\vashist.ai` (when `D:\` exists) or `~\vashist.ai`, or enter a custom path. Failures offer interactive **[R]etry / [C]hange folder / [A]bort** recovery.

    === "Linux / macOS (Bash)"

        ```bash
        curl -fsSL https://raw.githubusercontent.com/aakarroy/vashist.ai/main/install.sh | bash
        ```

        Press ++enter++ to install into `~/vashist.ai` or enter a custom path. A symlink is added at `~/.local/bin/vashist-ai`.

=== "Manual Editable Install"

    Vashist AI stores runtime data (`sources.json`, `theme.json`, `vashist.db`, `vector_store/`, `hugging-face/`, `ollama_models/`) in the repository root and enforces an **editable install** via `_check_editable_install()` in `src/cli.py`. Always install with `-e .` rather than `pip install .` or isolated `pipx`.

    ```bash
    git clone https://github.com/aakarroy/vashist.ai.git
    cd vashist.ai

    python -m venv .venv
    ```

    Activate the virtual environment, install dependencies, and run setup:

    === "Windows (PowerShell)"

        ```powershell
        .\.venv\Scripts\Activate.ps1
        python -m pip install --upgrade pip
        python -m pip install -r requirements.txt
        python -m pip install -e .
        python src/setup.py --yes
        ```

    === "Linux / macOS"

        ```bash
        source .venv/bin/activate
        python -m pip install --upgrade pip
        python -m pip install -r requirements.txt
        python -m pip install -e .
        python src/setup.py --yes
        ```

---

## First-Run Model Bootstrap

On first launch (whenever `.env` is missing and `VASHIST_SKIP_SETUP` is not `1`), `cli_pkg/install_wizard.py` opens the **First-Time Install** screen and prompts for your `.venv` location and five model slots:

| Slot | `.env` Key | Default Model | Target Location |
|---|---|---|---|
| **LLM** | `LLM_MODEL_NAME` | `qwen2.5:3b` | `ollama_models/` |
| **Captioner VLM** | `CAPTIONER_MODEL_NAME` | `minicpm-v4.6` | `ollama_models/` |
| **Tokenizer** | `TOKENIZER_MODEL_NAME` | `Qwen/Qwen2.5-3B` | `hugging-face/qwen_tokenizer/` |
| **Embedding** | `EMBEDDING_MODEL_NAME` | `nomic-embed-text` | `ollama_models/` |
| **Reranker** | `RERANKER_MODEL_NAME` | `Alibaba-NLP/gte-reranker-modernbert-base` | `hugging-face/hub/` |

When `src/setup.py` runs:

1. **Dual-Registry Validation:** Every entered model name is checked against **Ollama** first (local `ollama show` then `https://registry.ollama.ai/v2/...`) and **Hugging Face Hub** (`HfApi.model_info` / Hub API). If a model is not found in either registry, setup prompts you to re-enter a valid model name.
2. **Ollama-First Routing:** Ollama models are pulled with `ollama pull` into `ollama_models/`. Hugging Face models in LLM/VLM/Embedding slots first try `ollama pull hf.co/<repo>` and fall back to local caching in `hugging-face/`.
3. **Tokenizer & Reranker Caching:** `HF_HUB_OFFLINE` and `TRANSFORMERS_OFFLINE` are temporarily set to `"0"` while saving `Qwen/Qwen2.5-3B` into `hugging-face/qwen_tokenizer/` and initializing `CrossEncoder` inside `hugging-face/`.
4. **Custom `Modelfile` Creation:** Press ++enter++ to generate the default `Modelfile` (with your chosen LLM in `FROM`), provide a `.modelfile` file path, or paste custom directives ending with `END`. Setup then runs `ollama create vashistAI -f Modelfile`.

!!! tip "Fully Offline After Installation"
    At CLI startup (`src/cli.py`), `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, and `ANONYMIZED_TELEMETRY=False` are set automatically so no Hugging Face or telemetry traffic leaves your machine.

---

## 5-Minute Quickstart

Start the CLI from any directory:

```bash
vashist-ai
```

Inside the interactive prompt:

```text
vashist > /add "D:\notes\transformers_notes.pdf" "D:\slides\week3_attention.pptx"
Indexed D:\notes\transformers_notes.pdf (24 entries)
Indexed D:\slides\week3_attention.pptx (18 entries)
Attached 2 source(s) to current chat.
Done: 2 added, 0 skipped, 0 failed

vashist > /sources
#   In chat   Type   Source                             Entries
1   yes       PDF    D:\notes\transformers_notes.pdf    24
2   yes       PPTX   D:\slides\week3_attention.pptx     18

vashist > Explain scaled dot-product attention with the formula
Acting as Senior Deep Learning Architect
╭──────────────────────────────────────────────────────────╮
│ Scaled dot-product attention computes relevance weights  │
│ between queries Q and keys K normalized by √(d_k):       │
│                                                          │
│   softmax((QKᵀ)/√d_k) V                                  │
╰──────────────────────────────────────────────────────────╯
References
  D:\notes\transformers_notes.pdf Page:4

vashist > /history
vashist > /search attention
vashist > /resume <8-char-id>
```
