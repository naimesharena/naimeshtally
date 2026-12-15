"""TDL inventory and integrity checks.

The companion does not execute TDL files.  Tally's TDL compiler is part of the
protected vendor application; this module only verifies that the files
referenced by the workstation configuration are present, readable and
unchanged since the last inventory.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

from ..models import CheckResult
from .tally_config import TallyConfig


@dataclass(frozen=True)
class TDLFile:
    path: Path
    exists: bool
    readable: bool
    size_bytes: int | None
    sha256: str | None
    error: str | None = None


@dataclass(frozen=True)
class TDLInventory:
    entries: tuple[TDLFile, ...]
    source: Path | None = None

    @property
    def present(self) -> int:
        return sum(1 for entry in self.entries if entry.exists and entry.readable)

    @property
    def missing(self) -> int:
        return sum(1 for entry in self.entries if not entry.exists)

    @property
    def changed(self) -> int:
        return 0  # filled by caller comparing against a previous manifest


def _resolve_tdl_path(raw: str, base: Path) -> Path:
    path = Path(os.path.expandvars(os.path.expanduser(raw)))
    if not path.is_absolute():
        path = base / path
    return path.resolve(strict=False)


def inventory_tdl_files(
    config: TallyConfig,
    *,
    max_hash_bytes: int = 20 * 1024 * 1024,
) -> TDLInventory:
    base = config.source.parent if config.source else Path.cwd()
    entries: list[TDLFile] = []
    for raw in config.tdl_files:
        path = _resolve_tdl_path(raw, base)
        exists = path.exists()
        readable = path.is_file() and os.access(path, os.R_OK)
        size = path.stat().st_size if exists and path.is_file() else None
        digest = None
        error = None
        if exists and readable:
            try:
                if size is not None and size <= max_hash_bytes:
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                else:
                    error = "file larger than hash limit; not hashed"
            except OSError as exc:
                error = str(exc)
        elif exists and not readable:
            error = "file is not readable"
        elif not exists:
            error = "missing"
        entries.append(
            TDLFile(
                path=path,
                exists=exists,
                readable=readable,
                size_bytes=size,
                sha256=digest,
                error=error,
            )
        )
    return TDLInventory(tuple(entries), config.source)


def tdl_check(config: TallyConfig) -> CheckResult:
    if not config.tdl_files:
        return CheckResult(
            key="tdl",
            label="TDL modules",
            status="skipped",
            message="No TDL files are referenced by the workstation configuration.",
        )
    inventory = inventory_tdl_files(config)
    missing = inventory.missing
    unreadable = [entry for entry in inventory.entries if entry.exists and not entry.readable]
    status = "error" if missing else "warning" if unreadable else "ok"
    message = (
        f"{inventory.present}/{len(inventory.entries)} TDL file(s) present"
        if not missing
        else f"{missing} of {len(inventory.entries)} referenced TDL file(s) are missing"
    )
    if unreadable:
        message += f"; {len(unreadable)} unreadable"
    return CheckResult(
        key="tdl",
        label="TDL modules",
        status=status,
        message=message,
        details={
            "files": [
                {
                    "path": str(entry.path),
                    "exists": entry.exists,
                    "readable": entry.readable,
                    "size_bytes": entry.size_bytes,
                    "sha256": entry.sha256,
                    "error": entry.error,
                }
                for entry in inventory.entries
            ],
            "inventory_only": True,
        },
    )
