"""Logging configuration routed through the shared Rich console."""
from __future__ import annotations

import logging
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler

_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_NOISY_HTTP_LOGGERS = ("httpx", "httpcore")


class _DropNoisyHttpFilter(logging.Filter):
    """Drop INFO/DEBUG records from httpx/httpcore on the console handler."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.name == "httpx" or record.name.startswith("httpx."):
            return record.levelno >= logging.WARNING
        if record.name == "httpcore" or record.name.startswith("httpcore."):
            return record.levelno >= logging.WARNING
        return True


def configure_logging(
    console: Console,
    log_level: str = "INFO",
    log_file: str | Path = "logs.log",
) -> tuple[logging.FileHandler, RichHandler]:
    """Configure root logging with a file handler and shared-console RichHandler."""
    level = getattr(logging, str(log_level).upper(), logging.INFO)

    file_handler = logging.FileHandler(str(log_file), encoding="utf-8")
    file_handler.setFormatter(logging.Formatter(_LOG_FORMAT))

    console_handler = RichHandler(
        console=console,
        show_path=False,
        markup=False,
        rich_tracebacks=False,
    )
    console_handler.addFilter(_DropNoisyHttpFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level)
    root.addHandler(file_handler)
    root.addHandler(console_handler)
    return file_handler, console_handler
