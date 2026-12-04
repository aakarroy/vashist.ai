import argparse
import os
import subprocess
import sys
from pathlib import Path
from config import get_settings

PROJECT_ROOT = Path(__file__).resolve().parent.parent
HF_CACHE_DIR = PROJECT_ROOT / "hugging-face"
TOKENIZER_DIR = HF_CACHE_DIR / "qwen_tokenizer"
OLLAMA_MODELS_DIR = PROJECT_ROOT / "ollama_models"

steps = 1


def get_venv_python(venv_dir: Path) -> Path:
    """Returns the OS-specific path to the Python executable inside *venv_dir*."""
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def run_command(
    commands: list[str],
    description: str,
    env: dict[str, str] | None = None,
    auto_yes: bool = False,
) -> None:
    """Runs setup commands with user confirmation (or immediately when *auto_yes* is True)."""
    global steps
    print(f"Step {steps}: {description}")
    print(f"Command Running: {' '.join(commands)}")
    choice = "y" if auto_yes else input("You wish to continue? : (Y/N) ")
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
    parser = argparse.ArgumentParser(description="Setup Vashist AI offline dependencies and models.")
    parser.add_argument("--venv-dir", default="", help="Target virtual environment path.")
    parser.add_argument("--yes", "-y", action="store_true", help="Run all setup steps without prompting.")
    parser.add_argument("--skip-pip", action="store_true", help="Skip venv creation and pip install (models only).")
    args = parser.parse_args()

    get_settings.cache_clear()
    settings = get_settings()

    default_venv = Path("D:/vashist.ai/.venv") if os.name == "nt" and Path("D:/").exists() else PROJECT_ROOT / ".venv"
    venv_dir = Path(args.venv_dir).expanduser().resolve() if args.venv_dir else default_venv

    if not args.skip_pip:
        if not venv_dir.exists():
            run_command(
                [sys.executable, "-m", "venv", str(venv_dir)],
                description="Setting up a Virtual Environment",
                auto_yes=args.yes,
            )
        else:
            print("Virtual Environment already exists.")

    venv_python = get_venv_python(venv_dir)

    if not args.skip_pip:
        run_command(
            [str(venv_python), "-m", "pip", "install", "-r", "requirements.txt"],
            description="Installing python requirements to venv",
            auto_yes=args.yes,
        )
        run_command(
            [str(venv_python), "-m", "pip", "install", "-e", "."],
            description="Installing vashist-ai CLI in editable mode",
            auto_yes=args.yes,
        )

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
        auto_yes=args.yes,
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
        description=f"Downloading and saving {settings.tokenizer_model_name} tokenizer locally",
        env=online_env,
        auto_yes=args.yes,
    )

    OLLAMA_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    ollama_env = os.environ.copy()
    ollama_env["OLLAMA_MODELS"] = str(OLLAMA_MODELS_DIR)

    run_command(
        ["ollama", "pull", f"{settings.llm_model_name}"],
        description="Installing LLM Model",
        env=ollama_env,
        auto_yes=args.yes,
    )
    run_command(
        ["ollama", "create", "vashistAI", "-f", "Modelfile"],
        description="Building custom Ollama Model",
        env=ollama_env,
        auto_yes=args.yes,
    )
    run_command(
        ["ollama", "pull", f"{settings.embedding_model_name}"],
        description="Installing Embedding Model",
        env=ollama_env,
        auto_yes=args.yes,
    )
    run_command(
        ["ollama", "pull", f"{settings.captioner_model_name}"],
        description="Installing VLM Model",
        env=ollama_env,
        auto_yes=args.yes,
    )


if __name__ == "__main__":
    main()