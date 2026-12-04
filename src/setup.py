"""Setup script for Vashist AI offline dependencies, verified models, and Modelfile."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn, TimeElapsedColumn

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import get_settings  # noqa: E402

HF_CACHE_DIR = PROJECT_ROOT / "hugging-face"
TOKENIZER_DIR = HF_CACHE_DIR / "qwen_tokenizer"
OLLAMA_MODELS_DIR = PROJECT_ROOT / "ollama_models"

MODEL_SLOTS: tuple[tuple[str, str, str, str], ...] = (
    ("llm_model_name", "LLM_MODEL_NAME", "LLM model (Ollama)", "qwen2.5:3b"),
    ("captioner_model_name", "CAPTIONER_MODEL_NAME", "Captioner VLM model (Ollama)", "minicpm-v4.6"),
    ("tokenizer_model_name", "TOKENIZER_MODEL_NAME", "Tokenizer model (HuggingFace)", "Qwen/Qwen2.5-3B"),
    ("embedding_model_name", "EMBEDDING_MODEL_NAME", "Embedding model (Ollama)", "nomic-embed-text"),
    ("reranker_model_name", "RERANKER_MODEL_NAME", "Reranker model (HuggingFace)", "Alibaba-NLP/gte-reranker-modernbert-base"),
)
OLLAMA_ROLE_ATTRS = frozenset({"llm_model_name", "captioner_model_name", "embedding_model_name"})
DEFAULT_MODELFILE_SYSTEM = (
    'You are Vashist AI, a strict local knowledge assistant. \n'
    'Answer the user\'s question using ONLY the context provided in the prompt. \n'
    'If the answer is not explicitly present in the context, reply with: '
    '"I do not have enough information in the provided documents to answer this."\n'
    'Do not hallucinate or use outside knowledge.'
)

console = Console()


def enable_online_hf_env() -> dict[str, str]:
    """Configure Hugging Face cache in PROJECT_ROOT/hugging-face and allow downloads."""
    HF_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    os.environ["HF_HOME"] = str(HF_CACHE_DIR)
    os.environ["HF_HUB_CACHE"] = str(HF_CACHE_DIR / "hub")
    os.environ["HF_HUB_OFFLINE"] = "0"
    os.environ["TRANSFORMERS_OFFLINE"] = "0"
    return os.environ.copy()


def build_ollama_env() -> dict[str, str]:
    """Return environment dict storing Ollama models inside PROJECT_ROOT/ollama_models."""
    OLLAMA_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["OLLAMA_MODELS"] = str(OLLAMA_MODELS_DIR)
    return env


def get_venv_python(venv_dir: Path) -> Path:
    """Return OS-specific Python executable inside *venv_dir*."""
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def parse_ollama_ref(model_name: str) -> tuple[str, str, str]:
    """Parse an Ollama reference into (namespace, model, tag)."""
    cleaned = model_name.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return "", "", ""
    base, sep, tag = cleaned.rpartition(":")
    if not sep or "/" in tag:
        base, tag = cleaned, "latest"
    if "/" in base:
        namespace, model = base.split("/", 1)
    else:
        namespace, model = "library", base
    if not namespace or not model or not tag:
        return "", "", ""
    return namespace, model, tag


def check_ollama_exists(model_name: str, env: dict[str, str] | None = None) -> bool:
    """Return True if *model_name* exists locally in Ollama or on registry.ollama.ai."""
    cleaned = model_name.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return False
    try:
        res = subprocess.run(
            ["ollama", "show", cleaned],
            cwd=PROJECT_ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            return True
    except (FileNotFoundError, OSError):
        pass

    namespace, model, tag = parse_ollama_ref(cleaned)
    if not model:
        return False
    url = f"https://registry.ollama.ai/v2/{namespace}/{model}/manifests/{tag}"
    headers = {
        "Accept": "application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json",
        "User-Agent": "vashist-ai-setup/1.0",
    }
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError):
        return False


def check_huggingface_exists(repo_id: str) -> bool:
    """Return True if *repo_id* exists on Hugging Face Hub."""
    cleaned = repo_id.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned) or "/" not in cleaned:
        return False
    try:
        from huggingface_hub import HfApi
        HfApi().model_info(cleaned)
        return True
    except ImportError:
        pass
    except Exception:
        return False

    url = f"https://huggingface.co/api/models/{cleaned}"
    req = urllib.request.Request(url, headers={"User-Agent": "vashist-ai-setup/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError):
        return False


def resolve_model_source(model_name: str, env: dict[str, str] | None = None) -> str | None:
    """Check Ollama first, then Hugging Face Hub; return source tag or None."""
    if check_ollama_exists(model_name, env=env):
        return "ollama"
    if check_huggingface_exists(model_name):
        return "huggingface"
    return None


def _prompt_recovery(message: str, prompt_fn=input, allow_change: bool = True) -> str:
    """Prompt user to Retry (R), Change/Skip (C), or Abort (A) on error."""
    console.print(f"[red][ERROR] {message}[/]")
    opts = "[R]etry / [C]hange input / [A]bort" if allow_change else "[R]etry / [A]bort"
    while True:
        choice = prompt_fn(f"Choose action ({opts}): ").strip().upper()
        if choice in ("R", "A") or (allow_change and choice == "C"):
            return choice


def run_with_retry(
    commands: list[str],
    description: str,
    env: dict[str, str] | None = None,
    auto_yes: bool = False,
    ui: tuple[Progress | None, object] = (None, input),
) -> bool:
    """Execute *commands* with retry/skip/abort handling. Return False if skipped."""
    progress, prompt_fn = ui
    if not auto_yes:
        ans = prompt_fn(f"Run step '{description}'? (Y/n): ").strip().lower()
        if ans.startswith("n"):
            return False

    while True:
        try:
            subprocess.run(commands, cwd=PROJECT_ROOT, check=True, env=env)
            return True
        except (FileNotFoundError, subprocess.CalledProcessError, OSError) as exc:
            if progress is not None:
                progress.stop()
            action = _prompt_recovery(f"{description} failed: {exc}", prompt_fn=prompt_fn, allow_change=True)
            if action == "A":
                raise SystemExit(1)
            if progress is not None:
                progress.start()
            if action == "C":
                return False


def _update_env_keys(updates: dict[str, str]) -> None:
    """Persist corrected model keys to PROJECT_ROOT/.env."""
    env_path = PROJECT_ROOT / ".env"
    existing: dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                existing[k.strip()] = v.strip()
    existing.update(updates)
    env_path.write_text("\n".join(f"{k}={v}" for k, v in existing.items()) + "\n", encoding="utf-8")


def verify_models(
    settings,
    ollama_env: dict[str, str],
    progress_pair: tuple[Progress | None, object] = (None, None),
    prompt_fn=input,
    non_interactive: bool = False,
) -> tuple[dict[str, str], dict[str, str]]:
    """Verify all 5 models exist in Ollama or Hugging Face, looping on invalid input."""
    progress, task_id = progress_pair
    chosen: dict[str, str] = {}
    sources: dict[str, str] = {}
    changed_env: dict[str, str] = {}

    for attr, env_key, label, default in MODEL_SLOTS:
        candidate = getattr(settings, attr, default) or default
        if progress is not None and task_id is not None:
            progress.update(task_id, description=f"Validating {label}: {candidate}")
        while True:
            src = resolve_model_source(candidate, env=ollama_env)
            if src is not None:
                chosen[attr] = candidate
                sources[attr] = src
                break
            if non_interactive:
                raise RuntimeError(f"Model '{candidate}' not found in Ollama or Hugging Face.")
            if progress is not None:
                progress.stop()
            console.print(f"[red]Model '{candidate}' was not found in Ollama or Hugging Face.[/]")
            candidate = prompt_fn(f"Re-enter valid {label} [{default}]: ").strip() or default
            changed_env[env_key] = candidate
            if progress is not None:
                progress.start()
        if progress is not None and task_id is not None:
            progress.advance(task_id)

    if changed_env:
        _update_env_keys(changed_env)
        get_settings.cache_clear()
    return chosen, sources


def _install_hf_model(
    attr: str,
    model_name: str,
    venv_python: Path,
    envs: tuple[dict[str, str], dict[str, str]],
    opts: tuple[bool, Progress | None, object] = (False, None, input),
) -> None:
    """Install a Hugging Face-hosted model into Ollama (hf.co/) or hugging-face/."""
    hf_env, ollama_env = envs
    auto_yes, progress, prompt_fn = opts
    if attr in OLLAMA_ROLE_ATTRS:
        try:
            subprocess.run(["ollama", "pull", f"hf.co/{model_name}"], cwd=PROJECT_ROOT, check=True, env=ollama_env)
            return
        except (FileNotFoundError, subprocess.CalledProcessError, OSError):
            console.print(f"[yellow]ollama pull hf.co/{model_name} unavailable; caching to hugging-face/ instead.[/]")

    if attr == "tokenizer_model_name":
        code = (
            "from transformers import AutoTokenizer; "
            f"tok = AutoTokenizer.from_pretrained({model_name!r}, cache_dir={HF_CACHE_DIR.as_posix()!r}); "
            f"tok.save_pretrained({TOKENIZER_DIR.as_posix()!r})"
        )
    elif attr == "reranker_model_name":
        code = f"from sentence_transformers import CrossEncoder; CrossEncoder({model_name!r})"
    else:
        code = f"from huggingface_hub import snapshot_download; snapshot_download({model_name!r}, cache_dir={HF_CACHE_DIR.as_posix()!r})"
    run_with_retry(
        [str(venv_python), "-c", code],
        description=f"Downloading {model_name} to hugging-face/",
        env=hf_env,
        auto_yes=auto_yes,
        ui=(progress, prompt_fn),
    )


def install_verified_models(
    chosen: dict[str, str],
    sources: dict[str, str],
    venv_python: Path,
    envs: tuple[dict[str, str], dict[str, str]],
    opts: tuple[bool, Progress | None, object, object] = (False, None, None, input),
) -> None:
    """Install all 5 verified models using Ollama-first then Hugging Face routing."""
    hf_env, ollama_env = envs
    auto_yes, progress, task_id, prompt_fn = opts
    for attr, _env_key, label, _default in MODEL_SLOTS:
        model_name = chosen[attr]
        src = sources[attr]
        if progress is not None and task_id is not None:
            progress.update(task_id, description=f"Installing {label} ({src}): {model_name}")
        if src == "ollama":
            run_with_retry(
                ["ollama", "pull", model_name],
                description=f"Pulling Ollama model {model_name}",
                env=ollama_env,
                auto_yes=auto_yes,
                ui=(progress, prompt_fn),
            )
        else:
            _install_hf_model(attr, model_name, venv_python, (hf_env, ollama_env), (auto_yes, progress, prompt_fn))
        if progress is not None and task_id is not None:
            progress.advance(task_id)


def render_default_modelfile(llm_model: str) -> str:
    """Return default Modelfile content with *llm_model* in FROM."""
    return (
        "# 1. Base model\n"
        f"FROM {llm_model}\n\n"
        "# 2. Tune parameters for factual RAG (low creativity, larger context window)\n"
        "PARAMETER temperature 0.1\n"
        "PARAMETER num_ctx 8192\n"
        "PARAMETER top_p 0.9\n\n"
        "# 3. Bake your core RAG guardrails directly into the model\n"
        'SYSTEM """\n'
        f"{DEFAULT_MODELFILE_SYSTEM}\n"
        '"""\n'
    )


def prompt_modelfile_content(llm_model: str, prompt_fn=input) -> str:
    """Prompt user to paste custom Modelfile, pass a path, or press Enter for default."""
    console.print(
        "\n[cyan]Custom Modelfile Setup[/]: Press [bold]Enter[/] to use the default Modelfile "
        f"(FROM {llm_model}), enter a [bold].modelfile path[/], or paste custom Modelfile lines "
        "(type [bold]END[/] on a new line when finished):"
    )
    first = prompt_fn("Modelfile (Enter=default / path / first line): ")
    stripped = first.strip()
    if not stripped:
        return render_default_modelfile(llm_model)

    candidate_path = Path(stripped).expanduser()
    if candidate_path.is_file():
        return candidate_path.read_text(encoding="utf-8")

    lines = [first]
    while True:
        line = prompt_fn("")
        if line.strip() == "END":
            break
        lines.append(line)
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    """Run full Vashist AI offline installation with validation, progress bar, and Modelfile setup."""
    parser = argparse.ArgumentParser(description="Setup Vashist AI offline dependencies and models.")
    parser.add_argument("--venv-dir", default="", help="Target virtual environment path.")
    parser.add_argument("--yes", "-y", action="store_true", help="Auto-confirm command steps.")
    parser.add_argument("--skip-pip", action="store_true", help="Skip venv creation and pip install.")
    parser.add_argument("--non-interactive", action="store_true", help="Fail instead of prompting on invalid inputs.")
    args = parser.parse_args()

    get_settings.cache_clear()
    settings = get_settings()
    hf_env = enable_online_hf_env()
    ollama_env = build_ollama_env()

    default_venv = Path("D:/vashist.ai/.venv") if os.name == "nt" and Path("D:/").exists() else PROJECT_ROOT / ".venv"
    venv_dir = Path(args.venv_dir).expanduser().resolve() if args.venv_dir else default_venv
    venv_python = get_venv_python(venv_dir)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        env_total = 1 if args.skip_pip else 3
        t_env = progress.add_task("Preparing Python environment...", total=env_total)
        if not args.skip_pip:
            if not venv_dir.exists():
                run_with_retry([sys.executable, "-m", "venv", str(venv_dir)], "Create virtual environment", auto_yes=args.yes, ui=(progress, input))
            progress.advance(t_env)
            run_with_retry([str(venv_python), "-m", "pip", "install", "-r", "requirements.txt"], "Install requirements.txt", auto_yes=args.yes, ui=(progress, input))
            progress.advance(t_env)
            run_with_retry([str(venv_python), "-m", "pip", "install", "-e", "."], "Install vashist-ai editable package", auto_yes=args.yes, ui=(progress, input))
            progress.advance(t_env)
        else:
            progress.update(t_env, description="Environment ready (using active venv)", completed=1)

        t_val = progress.add_task("Validating models in Ollama / Hugging Face...", total=len(MODEL_SLOTS))
        chosen, sources = verify_models(
            settings,
            ollama_env=ollama_env,
            progress_pair=(progress, t_val),
            non_interactive=args.non_interactive,
        )

        t_inst = progress.add_task("Installing verified models locally...", total=len(MODEL_SLOTS))
        install_verified_models(
            chosen,
            sources,
            venv_python=venv_python,
            envs=(hf_env, ollama_env),
            opts=(args.yes, progress, t_inst, input),
        )

        t_mf = progress.add_task("Configuring custom Modelfile...", total=1)
        if args.non_interactive:
            mf_content = render_default_modelfile(chosen["llm_model_name"])
        else:
            progress.stop()
            mf_content = prompt_modelfile_content(chosen["llm_model_name"])
            progress.start()

        modelfile_path = PROJECT_ROOT / "Modelfile"
        modelfile_path.write_text(mf_content, encoding="utf-8")
        progress.update(t_mf, description="Compiling vashistAI Ollama model...")
        run_with_retry(
            ["ollama", "create", "vashistAI", "-f", str(modelfile_path)],
            description="Compile custom vashistAI Ollama model",
            env=ollama_env,
            auto_yes=args.yes,
            ui=(progress, input),
        )
        progress.advance(t_mf)

    console.print("[green]Vashist AI setup complete! Models cached locally for offline use.[/]")


if __name__ == "__main__":
    main()
