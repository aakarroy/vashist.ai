"""Unit tests for cli_pkg.install_wizard and offline setup behavior."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from rich.console import Console
from rich.theme import Theme

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from cli_pkg.install_wizard import (
    DEFAULT_MODELS,
    needs_first_time_setup,
    run_install_page,
    write_env_file,
)
from cli_pkg.theme import DEFAULT_THEME


class TestInstallWizard(unittest.TestCase):
    """Verify first-time install prompt, .env persistence, and setup invocation."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_needs_first_time_setup_checks_env_and_skip_flag(self):
        """Setup runs only when .env is missing and VASHIST_SKIP_SETUP is not set."""
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VASHIST_SKIP_SETUP", None)
            self.assertTrue(needs_first_time_setup(self.root))
            (self.root / ".env").write_text("LLM_MODEL_NAME=qwen2.5:3b\n", encoding="utf-8")
            self.assertFalse(needs_first_time_setup(self.root))

        with patch.dict(os.environ, {"VASHIST_SKIP_SETUP": "1"}):
            fresh = self.root / "fresh"
            fresh.mkdir()
            self.assertFalse(needs_first_time_setup(fresh))

    def test_write_env_file_preserves_existing_keys(self):
        """write_env_file updates model keys while keeping JINA_API_KEY."""
        env_path = self.root / ".env"
        env_path.write_text("JINA_API_KEY=secret123\nLOG_LEVEL=INFO\n", encoding="utf-8")
        write_env_file(env_path, {"LLM_MODEL_NAME": "llama3.2:3b"})
        text = env_path.read_text(encoding="utf-8")
        self.assertIn("JINA_API_KEY=secret123", text)
        self.assertIn("LOG_LEVEL=INFO", text)
        self.assertIn("LLM_MODEL_NAME=llama3.2:3b", text)

    def test_run_install_page_writes_custom_models_and_invokes_setup(self):
        """run_install_page prompts for venv + 5 models, writes .env, and calls setup.py."""
        buf = StringIO()
        console = Console(file=buf, theme=Theme(DEFAULT_THEME), width=100, force_terminal=False)
        custom_venv = str(self.root / "custom_venv")
        answers = iter(["y", custom_venv, "llama3.1:8b", "", "", "bge-m3", ""])

        with patch.object(console, "input", side_effect=lambda _p="": next(answers)), \
                patch("cli_pkg.install_wizard.subprocess.run") as mock_run:
            ok = run_install_page(console, self.root)

        self.assertTrue(ok)
        env_text = (self.root / ".env").read_text(encoding="utf-8")
        self.assertIn("LLM_MODEL_NAME=llama3.1:8b", env_text)
        self.assertIn("EMBEDDING_MODEL_NAME=bge-m3", env_text)
        for key, _label, default in DEFAULT_MODELS:
            if key not in ("LLM_MODEL_NAME", "EMBEDDING_MODEL_NAME"):
                self.assertIn(f"{key}={default}", env_text)

        mock_run.assert_called_once()
        cmd = mock_run.call_args.args[0]
        self.assertIn("--venv-dir", cmd)
        self.assertIn(str(Path(custom_venv).resolve()), cmd)
        self.assertIn("--yes", cmd)


if __name__ == "__main__":
    unittest.main()
