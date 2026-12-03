"""Vashist AI CLI – entry point.

Place in src/ next to main.py and run:  python src/cli.py
One-shot usage also works:              python src/cli.py add "D:\\notes" https://example.com
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

HF_CACHE_DIR = str(Path(__file__).resolve().parent / "hugging-face")
os.environ["HF_HOME"] = HF_CACHE_DIR
os.environ["HF_HUB_CACHE"] = str(Path(HF_CACHE_DIR) / "hub")

os.environ.setdefault("TQDM_DISABLE", "0") 

PARENT_DIR = Path(__file__).resolve().parent.parent
os.chdir(PARENT_DIR)  # existing modules use relative paths (vector_store/, .temp-images/)
sys.path.insert(0, str(PARENT_DIR))

from rich.console import Console
from rich.theme import Theme

from cli_pkg.theme import load_theme
from cli_pkg.render import banner
from cli_pkg.registry import load_registry
from cli_pkg.dispatcher import handle
from cli_pkg.history_persist import purge_empty_on_startup


def _setup_logging() -> None:
    """Configure logging to both file and console from config settings."""
    try:
        from config import get_settings
        s = get_settings()
        logging.basicConfig(
            level=getattr(logging, str(s.log_level).upper(), logging.INFO),
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            handlers=[
                logging.FileHandler(s.log_file_name, encoding="utf-8"),
                logging.StreamHandler(sys.stdout),
            ],
        )
    except Exception:
        logging.basicConfig(
            level=logging.INFO,
            handlers=[
                logging.FileHandler("logs.log", encoding="utf-8"),
                logging.StreamHandler(sys.stdout),
            ],
        )


def main() -> None:
    """Run the Vashist AI CLI in REPL mode or one-shot mode."""
    _setup_logging()
    try:
        purge_empty_on_startup()
    except Exception as e:
        logging.warning("Startup purge skipped: %s", type(e).__name__)

    theme = load_theme()
    console = Console(theme=Theme(theme), file=sys.stdout, highlight=False)

    if len(sys.argv) > 1:  # one-shot: python cli.py add "path" https://...
        rest = " ".join(f'"{a}"' for a in sys.argv[2:])
        handle(console, theme, f"/{sys.argv[1].lstrip('/')} {rest}")
        return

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
