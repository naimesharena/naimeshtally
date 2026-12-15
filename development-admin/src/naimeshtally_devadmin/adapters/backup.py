"""Read-only manifests and staging-directory restore verification.

Nothing in this module writes to the NaimeshTally installation.  A restore is
only ever performed into a caller-provided staging directory (normally under
the companion's own data directory), after which the copied files are hashed
again and compared with the manifest.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class ManifestEntry:
    relative_path: str
    size_bytes: int
    sha256: str
    mtime_ns: int


@dataclass(frozen=True)
class BackupVerification:
    ok: bool
    missing: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()
    new_files: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "missing": list(self.missing),
            "changed": list(self.changed),
            "new_files": list(self.new_files),
        }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_relative(path: Path, base: Path) -> str:
    try:
        relative = path.resolve(strict=False).relative_to(base.resolve(strict=False))
    except ValueError as exc:
        raise ValueError(f"path is outside the manifest base: {path}") from exc
    if relative.parts and relative.parts[0] == "..":
        raise ValueError(f"path escapes the manifest base: {path}")
    return relative.as_posix()


def create_manifest(
    paths: Iterable[str | Path],
    *,
    base_dir: str | Path | None = None,
) -> list[ManifestEntry]:
    resolved = [Path(raw).expanduser().resolve(strict=False) for raw in paths]
    for path in resolved:
        if not path.is_file():
            raise FileNotFoundError(f"manifest source is not a file: {path}")
    if base_dir is not None:
        root = Path(base_dir).expanduser().resolve(strict=False)
    else:
        root = Path(os.path.commonpath([str(path.parent) for path in resolved]))
    entries: list[ManifestEntry] = []
    for path in resolved:
        relative = _safe_relative(path, root)
        stat = path.stat()
        entries.append(
            ManifestEntry(
                relative_path=relative,
                size_bytes=stat.st_size,
                sha256=_sha256(path),
                mtime_ns=stat.st_mtime_ns,
            )
        )
    entries.sort(key=lambda entry: entry.relative_path)
    return entries


def verify_manifest(entries: Iterable[ManifestEntry], *, root: str | Path) -> BackupVerification:
    base = Path(root).expanduser().resolve(strict=False)
    missing: list[str] = []
    changed: list[str] = []
    checked: set[str] = set()
    for entry in entries:
        checked.add(entry.relative_path)
        path = base / entry.relative_path
        if not path.is_file():
            missing.append(entry.relative_path)
            continue
        stat = path.stat()
        if stat.st_size != entry.size_bytes or _sha256(path) != entry.sha256:
            changed.append(entry.relative_path)
    new_files = []
    if base.is_dir():
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(base).as_posix()
            if relative not in checked:
                new_files.append(relative)
    ok = not missing and not changed
    return BackupVerification(
        ok=ok,
        missing=tuple(missing),
        changed=tuple(changed),
        new_files=tuple(sorted(new_files)),
    )


def restore_to_staging(
    entries: Iterable[ManifestEntry],
    *,
    source_root: str | Path,
    target_dir: str | Path,
    allowed_root: str | Path | None = None,
) -> BackupVerification:
    """Copy manifest entries into a staging directory and verify the result."""

    source_base = Path(source_root).expanduser().resolve(strict=False)
    target = Path(target_dir).expanduser().resolve(strict=False)
    if allowed_root is not None:
        root = Path(allowed_root).expanduser().resolve(strict=False)
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ValueError("staging target must be inside allowed_root") from exc
    target.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        source = source_base / entry.relative_path
        destination = target / entry.relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    return verify_manifest(entries, root=target)
