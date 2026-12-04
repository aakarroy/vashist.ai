"""First-time CLI installation page for choosing venv location and models."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from rich.panel import Panel
from rich.text import Text

DEFAULT_MODELS: tuple[tuple[str, str, str], ...] = (
    ("LLM_MODEL_NAME", "LLM model (Ollama)", "qwen2.5:3b"),
    ("CAPTIONER_MODEL_NAME", "Captioner VLM model (Ollama)", "minicpm-v4.6"),
    ("TOKENIZER_MODEL_NAME", "Tokenizer model (HuggingFace)", "Qwen/Qwen2.5-3B"),
    ("EMBEDDING_MODEL_NAME", "Embedding model (Ollama)", "nomic-embed-text"),
    ("RERANKER_MODEL_NAME", "Reranker model (HuggingFace)", "Alibaba-NLP/gte-reranker-modernbert-base"),
)


def default_install_dir() -> Path:
    """Return D:\\vashist.ai on Windows when D: exists, else ~/vashist.ai."""
    if os.name == "nt" and Path("D:/").exists():
        return Path("D:/vashist.ai")
    return Path.home() / "vashist.ai"


def needs_first_time_setup(project_root: Path) -> bool:
    """Return True when .env does not exist and setup is not skipped."""
    if os.environ.get("VASHIST_SKIP_SETUP") == "1":
        return False
    return not (project_root / ".env").exists()


def write_env_file(env_path: Path, values: dict[str, str]) -> None:
    """Write or update key=value pairs in *env_path*, preserving other keys."""
    existing: dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                existing[k.strip()] = v.strip()
    existing.update(values)
    lines = [f"{k}={v}" for k, v in existing.items()]
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _prompt_with_default(console, label: str, default: str) -> str:
    """Prompt the user for *label*, returning *default* when input is blank."""
    raw = console.input(f"[prompt]{label}[/] [muted]({default})[/]: ").strip()
    return raw or default


def _collect_choices(console, project_root: Path) -> tuple[Path, dict[str, str]]:
    """Ask the user for venv folder and the 5 model names."""
    active_venv = Path(sys.prefix).resolve() if sys.prefix != sys.base_prefix else (project_root / ".venv")
    venv_raw = _prompt_with_default(console, "Virtual env folder", str(active_venv))
    venv_dir = Path(venv_raw).expanduser().resolve()
    models: dict[str, str] = {}
    for env_key, label, default in DEFAULT_MODELS:
        models[env_key] = _prompt_with_default(console, label, default)
    return venv_dir, models


def run_install_page(console, project_root: Path) -> bool:
    """Display the first-time install page, save .env, and run src/setup.py."""
    body = Text(
        "Welcome! Choose your virtual environment path and models.\n"
        "Press Enter to accept any default. Setup stores models locally for offline use.",
        style="info",
    )
    console.print(Panel(body, title="[accent]First-Time Install[/]", border_style="banner", padding=(0, 2)))
    if _prompt_with_default(console, "Run first-time setup now? (Y/n)", "Y").lower().startswith("n"):
        return False

    venv_dir, models = _collect_choices(console, project_root)
    write_env_file(project_root / ".env", models)
    console.print("[success]Saved model choices to .env[/]")

    setup_script = project_root / "src" / "setup.py"
    cmd = [sys.executable, str(setup_script), "--venv-dir", str(venv_dir), "--yes"]
    if sys.prefix != sys.base_prefix and venv_dir == Path(sys.prefix).resolve():
        cmd.append("--skip-pip")
    try:
        subprocess.run(cmd, cwd=project_root, check=True)
        console.print("[success]Installation complete. Launching Vashist AI...[/]")
        return True
    except Exception as exc:
        console.print(f"[warn]Setup did not finish ({type(exc).__name__}). Continuing to CLI.[/]")
        return False
