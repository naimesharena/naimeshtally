"""Logging helpers that avoid leaking credentials."""

from __future__ import annotations

import logging
import re
from pathlib import Path

_REDACT_PATTERNS = [
    re.compile(r"(?i)(password|passwd|pwd)\s*[:=]\s*([^\s,;]+)"),
    re.compile(r"(?i)(secret|token|api[_-]?key|authorization)\s*[:=]\s*([^\s,;]+)"),
]


def redact(text: str) -> str:
    """Redact obvious credential assignments from log messages."""

    redacted = text
    for pattern in _REDACT_PATTERNS:
        redacted = pattern.sub(lambda m: f"{m.group(1)}=[REDACTED]", redacted)
    return redacted


def configure_logging(log_file: Path | None = None, level: int = logging.INFO) -> None:
    """Configure a file handler (when requested) and a concise console handler."""

    root = logging.getLogger()
    root.setLevel(level)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
