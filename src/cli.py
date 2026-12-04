"""Vashist AI CLI – entry point.

Place in src/ next to main.py and run:  python src/cli.py
One-shot usage also works:              python src/cli.py add "D:\\notes" https://example.com
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

HF_CACHE_DIR = str(Path(__file__).resolve().parent.parent / "hugging-face")
os.environ["HF_HOME"] = HF_CACHE_DIR
os.environ["HF_HUB_CACHE"] = str(Path(HF_CACHE_DIR) / "hub")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")

os.environ.setdefault("TQDM_DISABLE", "0") 

PARENT_DIR = Path(__file__).resolve().parent.parent
if (PARENT_DIR / "ollama_models").exists():
    os.environ.setdefault("OLLAMA_MODELS", str(PARENT_DIR / "ollama_models"))
os.chdir(PARENT_DIR)  # existing modules use relative paths (vector_store/, .temp-images/)
sys.path.insert(0, str(PARENT_DIR))

from rich.console import Console
from rich.theme import Theme

from cli_pkg.theme import load_theme
from cli_pkg.render import banner
from cli_pkg.registry import load_registry
from cli_pkg.dispatcher import handle
from cli_pkg.history_persist import purge_empty_on_startup
from cli_pkg.install_wizard import needs_first_time_setup, run_install_page
from cli_pkg.logging_setup import configure_logging


def _init_logging(console: Console) -> None:
    """Load logging settings and route console logs through *console*."""
    try:
        from config import get_settings
        s = get_settings()
        configure_logging(console, s.log_level, s.log_file_name)
    except Exception:
        configure_logging(console, "INFO", "logs.log")


def main() -> None:
    """Run the Vashist AI CLI in REPL mode or one-shot mode."""
    theme = load_theme()
    console = Console(theme=Theme(theme), file=sys.stdout, highlight=False)
    _init_logging(console)
    try:
        purge_empty_on_startup()
    except Exception as e:
        logging.warning("Startup purge skipped: %s", type(e).__name__)

    if len(sys.argv) > 1:  # one-shot: python cli.py add "path" https://...
        rest = " ".join(f'"{a}"' for a in sys.argv[2:])
        handle(console, theme, f"/{sys.argv[1].lstrip('/')} {rest}")
        return

    if needs_first_time_setup(PARENT_DIR):
        run_install_page(console, PARENT_DIR)
    banner(console, len(load_registry()))
    while True:
        try:
            line = console.input("[prompt]vashist > [/] ")
        except (EOFError, KeyboardInterrupt):
            console.print()
            break
        keep, theme = handle(console, theme, line)
        if not keep:
            break
    console.print("[muted]Goodbye.[/]")


def _check_editable_install() -> None:
    """Verify we're running from an editable install or directly from source.
    
    The app writes data (vector_store/, vashist.db, theme.json, sources.json) 
    next to the source code in src/. This only works correctly with 
    `pip install -e .` (editable mode) or when running directly from source.
    A regular `pip install .` would write data into site-packages, which is not supported.
    """
    # Check if we're running from the source directory
    # In editable install, the package is installed from the source directory
    # We can check if the src directory is the actual source location
    try:
        import vashist_ai
        # If we can import it, check if it's the editable install
        # The module should be loaded from the src directory
        vashist_ai_path = Path(vashist_ai.__file__).resolve()
        src_path = Path(__file__).resolve().parent
        if not str(vashist_ai_path).startswith(str(src_path)):
            # Not running from editable install
            raise RuntimeError(
                "Vashist AI must be installed in editable mode (pip install -e .). "
                "The application writes data files next to the source code, "
                "which only works with editable installs."
            )
    except ImportError:
        # If we can't import, we're likely running directly from source
        # This is fine - we're running from the source checkout
        pass


if __name__ == "__main__":
    _check_editable_install()
    main()
