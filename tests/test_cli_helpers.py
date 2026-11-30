"""Shared helpers for CLI tests."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# All mocking is done in conftest.py - DO NOT override here
# cache, security, and generation are mocked in conftest.py with real implementations
# DO NOT override them here