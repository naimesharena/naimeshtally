from __future__ import annotations

from pathlib import Path

from naimeshtally_devadmin.adapters.logs import collect_log_files, collect_recent_event_log


def test_collect_and_redact(tmp_path) -> None:
    log = tmp_path / "tally.log"
    log.write_text("started\npassword=hunter2\nuser=admin\n", encoding="utf-8")
    bundle = collect_log_files([log])
    assert len(bundle.lines) == 3
    assert "hunter2" not in bundle.lines[1].line
    assert "REDACTED" in bundle.lines[1].line


def test_missing_and_truncation(tmp_path) -> None:
    bundle = collect_log_files([tmp_path / "missing.log"])
    assert bundle.error
    log = tmp_path / "large.log"
    log.write_text("x" * 1000, encoding="utf-8")
    bundle = collect_log_files([log], max_bytes_per_file=100)
    assert bundle.truncated


def test_event_log_is_skipped_off_windows() -> None:
    if __import__("os").name == "nt":
        return
    bundle = collect_recent_event_log()
    assert bundle.error
