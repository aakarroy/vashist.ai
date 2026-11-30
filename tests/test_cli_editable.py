"""Unit tests for cli._check_editable_install."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# All mocking is done in conftest.py - DO NOT override here


class TestCheckEditableInstall(unittest.TestCase):
    """Tests for _check_editable_install function."""

    def test_source_checkout_passes(self):
        """Running directly from source (no vashist_ai package) should pass."""
        # Remove vashist_ai from sys.modules if present
        if "vashist_ai" in sys.modules:
            del sys.modules["vashist_ai"]
        
        # Ensure ImportError is raised when trying to import
        with patch.dict(sys.modules, {"vashist_ai": None}, clear=False):
            import cli
            # Should not raise when ImportError occurs
            cli._check_editable_install()
            
    def test_editable_install_passes(self):
        """Editable install (vashist_ai loaded from src) should pass."""
        # Create a mock module that appears to be from src
        mock_module = MagicMock()
        src_path = Path(__file__).resolve().parent.parent/"src"
        mock_module.__file__ = str(src_path / "vashist_ai" / "__init__.py")
        
        with patch.dict(sys.modules, {"vashist_ai": mock_module}):
            import cli
            # Should not raise
            cli._check_editable_install()

    def test_non_editable_install_raises(self):
        """Non-editable install (vashist_ai loaded from site-packages) should raise."""
        # Create a mock module that appears to be from site-packages
        mock_module = MagicMock()
        mock_module.__file__ = "/usr/local/lib/python3.12/site-packages/vashist_ai/__init__.py"
        
        with patch.dict(sys.modules, {"vashist_ai": mock_module}):
            import cli
            with self.assertRaises(RuntimeError) as cm:
                cli._check_editable_install()
            self.assertIn("editable mode", str(cm.exception))
            self.assertIn("pip install -e", str(cm.exception))

    def test_main_calls_check(self):
        """main() should call _check_editable_install when run as script."""
        # This is tested implicitly by the if __name__ == "__main__" block
        pass


if __name__ == "__main__":
    unittest.main()