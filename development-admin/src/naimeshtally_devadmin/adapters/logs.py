"""Read-only log collection with redaction."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..logging_utils import redact


@dataclass(frozen=True)
class LogLine:
    source: str
    line: str


@dataclass(frozen=True)
class LogBundle:
    lines: tuple[LogLine, ...]
    truncated: bool = False
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "lines": [{"source": line.source, "line": line.line} for line in self.lines],
            "truncated": self.truncated,
            "error": self.error,
        }


def _tail(path: Path, max_bytes: int) -> tuple[list[str], bool]:
    size = path.stat().st_size
    truncated = size > max_bytes
    with path.open("rb") as handle:
        if truncated:
            handle.seek(max(size - max_bytes, 0))
        data = handle.read()
    text = data.decode("utf-8", "replace")
    return text.splitlines(), truncated


def collect_log_files(
    paths: list[str | Path] | None,
    *,
    max_bytes_per_file: int = 256 * 1024,
    max_lines: int = 500,
) -> LogBundle:
    if not paths:
        return LogBundle(lines=(), error="no log paths configured")
    lines: list[LogLine] = []
    truncated = False
    errors: list[str] = []
    for raw in paths:
        path = Path(raw).expanduser().resolve(strict=False)
        if not path.is_file():
            errors.append(f"{path}: not a file")
            continue
        try:
            file_lines, was_truncated = _tail(path, max_bytes_per_file)
            truncated = truncated or was_truncated
            for line in file_lines[-max_lines:]:
                lines.append(LogLine(source=str(path), line=redact(line)[:2000]))
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    if len(lines) > max_lines:
        lines = lines[-max_lines:]
        truncated = True
    return LogBundle(tuple(lines), truncated=truncated, error="; ".join(errors) or None)


def collect_recent_event_log(
    channel: str = "Application",
    count: int = 50,
) -> LogBundle:
    """Best-effort Windows Event Log collection via ``wevtutil``.

    The parser is deliberately defensive: Event Log JSON shapes vary between
    Windows versions, so failures are reported rather than guessed at.
    """

    if __import__("os").name != "nt":
        return LogBundle(lines=(), error="Windows Event Log is only available on Windows")
    try:
        result = subprocess.run(
            ["wevtutil", "qe", channel, "/f:json", "/c:" + str(max(1, min(count, 200))), "/rd:true"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return LogBundle(lines=(), error=str(exc))
    if result.returncode != 0:
        return LogBundle(lines=(), error=result.stderr.strip() or "wevtutil failed")
    try:
        payload = json.loads(result.stdout or "[]")
    except json.JSONDecodeError:
        return LogBundle(lines=(), error="unparseable Event Log JSON")
    lines: list[LogLine] = []
    if not isinstance(payload, list):
        return LogBundle(lines=(), error="unexpected Event Log JSON shape")
    for event in payload:
        if not isinstance(event, dict):
            continue
        message = event.get("Message") or event.get("message") or ""
        if message:
            lines.append(LogLine(source=f"EventLog:{channel}", line=redact(str(message))[:2000]))
    return LogBundle(tuple(lines))
