from __future__ import annotations

from pathlib import Path

from naimeshtally_devadmin.adapters.backup import (
    create_manifest,
    restore_to_staging,
    verify_manifest,
)


def test_manifest_verify_and_restore(tmp_path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    first = source / "a.txt"
    second = source / "nested" / "b.txt"
    second.parent.mkdir()
    first.write_text("alpha", encoding="utf-8")
    second.write_text("beta", encoding="utf-8")
    entries = create_manifest([first, second], base_dir=source)
    assert len(entries) == 2
    result = verify_manifest(entries, root=source)
    assert result.ok
    staging = tmp_path / "staging"
    restored = restore_to_staging(entries, source_root=source, target_dir=staging, allowed_root=tmp_path)
    assert restored.ok
    assert (staging / "a.txt").read_text(encoding="utf-8") == "alpha"
    assert (staging / "nested" / "b.txt").read_text(encoding="utf-8") == "beta"


def test_detects_changed_and_missing(tmp_path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    first = source / "a.txt"
    first.write_text("alpha", encoding="utf-8")
    entries = create_manifest([first], base_dir=source)
    first.write_text("changed", encoding="utf-8")
    result = verify_manifest(entries, root=source)
    assert not result.ok
    assert "a.txt" in result.changed
    first.unlink()
    result = verify_manifest(entries, root=source)
    assert not result.ok
    assert "a.txt" in result.missing


def test_restore_refuses_target_outside_allowed_root(tmp_path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    payload = source / "a.txt"
    payload.write_text("alpha", encoding="utf-8")
    entries = create_manifest([payload], base_dir=source)
    with __import__("pytest").raises(ValueError):
        restore_to_staging(entries, source_root=source, target_dir=tmp_path / "outside", allowed_root=tmp_path / "allowed")


def test_rejects_path_traversal(tmp_path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    try:
        create_manifest([outside], base_dir=source)
    except ValueError:
        pass
    else:
        raise AssertionError("path outside manifest base was accepted")
