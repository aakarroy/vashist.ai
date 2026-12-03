import os
import subprocess
import sys
from pathlib import Path
from config import get_settings
import re

settings = get_settings()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = PROJECT_ROOT / ".venv"
HF_CACHE_DIR = PROJECT_ROOT / "hugging-face"
TOKENIZER_DIR = HF_CACHE_DIR / f"tokenizer"


steps = 1

def get_venv_python() -> Path:
    """Returns the OS-specific path to the Python executable inside .venv."""
    if os.name == "nt":  # Windows
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"  # Linux / macOS / WSL

def run_command(commands: list[str], description: str, env: dict[str, str] | None = None,) -> None:
    """Runs setup commands with user confirmation."""
    global steps
    print(f"Step {steps}: {description}")
    print(f"Command Running: {' '.join(commands)}")
    choice = input("You wish to continue? : (Y/N) ")
    if choice.strip().lower() in ("y", "yes"):
        try:
            subprocess.run(commands, cwd=PROJECT_ROOT, check=True, env=env)
        except FileNotFoundError:
            print(f"\n[ERROR] Command not found: '{commands[0]}'. Make sure it is installed and in your PATH.")
            sys.exit(1)
        except subprocess.CalledProcessError as e:
            print(f"\n[ERROR] Step failed with exit code {e.returncode}. Aborting setup.")
            sys.exit(e.returncode)
    else:
        print("Moving on to the next step...")
    steps += 1


def main() -> None:
    if not VENV_DIR.exists():
        run_command(
            [sys.executable, "-m", "venv", str(VENV_DIR)],
            description="Setting up a Virtual Environment",
        )
    else:
        print("Virtual Environment already exists.")

    venv_python = get_venv_python()

    run_command(
        [str(venv_python), "-m", "pip", "install", "-r", "requirements.txt"],
        description="Installing python requirements to .venv",
    )

    # Point Hugging Face strictly to D:\...\hugging-face and allow one-time download
    HF_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    online_env = os.environ.copy()
    online_env["HF_HOME"] = str(HF_CACHE_DIR)
    online_env["HF_HUB_CACHE"] = str(HF_CACHE_DIR / "hub")
    online_env["HF_HUB_OFFLINE"] = "0"
    online_env["TRANSFORMERS_OFFLINE"] = "0"

    run_command(
        [
            str(venv_python),
            "-c",
            (
                "from sentence_transformers import CrossEncoder; "
                f"CrossEncoder('{settings.reranker_model_name}')"
            ),
        ],
        description="Downloading and saving Reranker locally into hugging-face",
        env=online_env,
    )
    run_command(
        [
            str(venv_python),
            "-c",
            (
                "from transformers import AutoTokenizer; "
                f"tok = AutoTokenizer.from_pretrained('{settings.tokenizer_model_name}', cache_dir='{HF_CACHE_DIR.as_posix()}'); "
                f"tok.save_pretrained('{TOKENIZER_DIR.as_posix()}')"
            ),
        ],
        description="Downloading and saving Qwen/Qwen2.5-3B tokenizer locally",
        env=online_env,
    )

    run_command(
        ["ollama", "pull", f"{settings.llm_model_name}"],
        description="Installing LLM Model",
    )
    run_command(
        ["ollama", "create", "vashistAI", "-f", "Modelfile"],
        description="Building custom Ollama Model",
    )
    run_command(
        ["ollama", "pull", f"{settings.embedding_model_name}"],
        description="Installing Embedding Model",
    )
    run_command(
        ["ollama", "pull", f"{settings.captioner_model_name}"],
        description="Installing VLM Model",
    )


if __name__ == "__main__":
    main()