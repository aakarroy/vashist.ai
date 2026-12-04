"""Hermetic unit tests for src.setup model validation, routing, Modelfile, and retries."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
for p in (ROOT_DIR, SRC_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import setup as setup_mod  # noqa: E402


class TestSetupInstaller(unittest.TestCase):
    """Verify Ollama/HF registry checks, routing, Modelfile prompts, and retry logic."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_parse_ollama_ref_and_source_priority(self):
        """parse_ollama_ref normalizes defaults and resolve_model_source prefers Ollama."""
        self.assertEqual(setup_mod.parse_ollama_ref("qwen2.5:3b"), ("library", "qwen2.5", "3b"))
        self.assertEqual(setup_mod.parse_ollama_ref("nomic-embed-text"), ("library", "nomic-embed-text", "latest"))
        self.assertEqual(setup_mod.parse_ollama_ref("user/custom:v1"), ("user", "custom", "v1"))
        self.assertEqual(setup_mod.parse_ollama_ref("bad name"), ("", "", ""))

        with patch.object(setup_mod, "check_ollama_exists", return_value=True), \
                patch.object(setup_mod, "check_huggingface_exists", return_value=True) as mock_hf:
            self.assertEqual(setup_mod.resolve_model_source("qwen2.5:3b"), "ollama")
            mock_hf.assert_not_called()

        with patch.object(setup_mod, "check_ollama_exists", return_value=False), \
                patch.object(setup_mod, "check_huggingface_exists", return_value=True):
            self.assertEqual(setup_mod.resolve_model_source("Qwen/Qwen2.5-3B"), "huggingface")

        with patch.object(setup_mod, "check_ollama_exists", return_value=False), \
                patch.object(setup_mod, "check_huggingface_exists", return_value=False):
            self.assertIsNone(setup_mod.resolve_model_source("does/not-exist"))

    def test_verify_models_reprompts_invalid_and_updates_env(self):
        """Invalid models trigger re-prompt loop and update .env when corrected."""
        settings = SimpleNamespace(
            llm_model_name="bad-llm",
            captioner_model_name="minicpm-v4.6",
            tokenizer_model_name="Qwen/Qwen2.5-3B",
            embedding_model_name="nomic-embed-text",
            reranker_model_name="Alibaba-NLP/gte-reranker-modernbert-base",
        )
        answers = iter(["qwen2.5:3b"])

        def fake_resolve(name, env=None):
            if name == "bad-llm":
                return None
            return "huggingface" if "/" in name else "ollama"

        with patch.object(setup_mod, "PROJECT_ROOT", self.root), \
                patch.object(setup_mod, "resolve_model_source", side_effect=fake_resolve):
            chosen, sources = setup_mod.verify_models(
                settings, {}, prompt_fn=lambda _p="": next(answers), non_interactive=False
            )

        self.assertEqual(chosen["llm_model_name"], "qwen2.5:3b")
        self.assertEqual(sources["llm_model_name"], "ollama")
        self.assertEqual(sources["reranker_model_name"], "huggingface")
        self.assertIn("LLM_MODEL_NAME=qwen2.5:3b", (self.root / ".env").read_text(encoding="utf-8"))

    def test_install_verified_models_routing_and_hf_fallback(self):
        """Ollama models pull directly; HF-only LLM tries hf.co/ then falls back to HF cache."""
        chosen = {
            "llm_model_name": "org/gguf-model",
            "captioner_model_name": "minicpm-v4.6",
            "tokenizer_model_name": "Qwen/Qwen2.5-3B",
            "embedding_model_name": "nomic-embed-text",
            "reranker_model_name": "Alibaba-NLP/gte-reranker-modernbert-base",
        }
        sources = {
            "llm_model_name": "huggingface",
            "captioner_model_name": "ollama",
            "tokenizer_model_name": "huggingface",
            "embedding_model_name": "ollama",
            "reranker_model_name": "huggingface",
        }
        cmds = []

        def fake_run(cmd, **_kwargs):
            if cmd[:2] == ["ollama", "pull"] and str(cmd[2]).startswith("hf.co/"):
                raise subprocess.CalledProcessError(1, cmd)
            cmds.append(cmd)
            return MagicMock(returncode=0)

        with patch("setup.subprocess.run", side_effect=fake_run):
            setup_mod.install_verified_models(
                chosen, sources, Path("python"), ({}, {}), (True, None, None, input)
            )

        joined = "\n".join(" ".join(c) for c in cmds)
        self.assertIn("snapshot_download('org/gguf-model'", joined)
        self.assertIn("ollama pull minicpm-v4.6", joined)
        self.assertIn("ollama pull nomic-embed-text", joined)
        self.assertIn("AutoTokenizer.from_pretrained('Qwen/Qwen2.5-3B'", joined)
        self.assertIn("CrossEncoder('Alibaba-NLP/gte-reranker-modernbert-base')", joined)

    def test_modelfile_prompt_default_path_and_multiline(self):
        """prompt_modelfile_content handles Enter default, file path, and END-terminated paste."""
        default_mf = setup_mod.prompt_modelfile_content("llama3.2:3b", prompt_fn=lambda _p="": "")
        self.assertIn("FROM llama3.2:3b", default_mf)
        self.assertIn("PARAMETER num_ctx 8192", default_mf)

        mf_file = self.root / "custom.modelfile"
        mf_file.write_text("FROM custom-from-file\n", encoding="utf-8")
        self.assertEqual(setup_mod.prompt_modelfile_content("q", prompt_fn=lambda _p="": str(mf_file)), "FROM custom-from-file\n")

        paste_lines = iter(["FROM pasted:1b", "PARAMETER temperature 0.2", "END"])
        pasted = setup_mod.prompt_modelfile_content("q", prompt_fn=lambda _p="": next(paste_lines))
        self.assertEqual(pasted, "FROM pasted:1b\nPARAMETER temperature 0.2\n")

    def test_run_with_retry_handles_retry_skip_and_abort(self):
        """run_with_retry supports Retry (R), Change/Skip (C), and Abort (A)."""
        calls = {"n": 0}

        def fail_once(*_a, **_kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise subprocess.CalledProcessError(1, ["cmd"])
            return MagicMock(returncode=0)

        with patch("setup.subprocess.run", side_effect=fail_once):
            self.assertTrue(setup_mod.run_with_retry(["cmd"], "step", auto_yes=True, ui=(None, lambda _p="": "R")))

        with patch("setup.subprocess.run", side_effect=FileNotFoundError("missing")):
            self.assertFalse(setup_mod.run_with_retry(["cmd"], "step", auto_yes=True, ui=(None, lambda _p="": "C")))
            with self.assertRaises(SystemExit):
                setup_mod.run_with_retry(["cmd"], "step", auto_yes=True, ui=(None, lambda _p="": "A"))

    def test_enable_online_hf_env_overrides_offline_flags(self):
        """enable_online_hf_env points cache to hugging-face/ and clears offline flags."""
        with patch.object(setup_mod, "PROJECT_ROOT", self.root), \
                patch.object(setup_mod, "HF_CACHE_DIR", self.root / "hugging-face"), \
                patch.dict(os.environ, {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}):
            env = setup_mod.enable_online_hf_env()
            self.assertEqual(env["HF_HUB_OFFLINE"], "0")
            self.assertEqual(env["TRANSFORMERS_OFFLINE"], "0")
            self.assertTrue(env["HF_HOME"].endswith("hugging-face"))


if __name__ == "__main__":
    unittest.main()
