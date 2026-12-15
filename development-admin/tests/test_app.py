from __future__ import annotations

import socket
import time

from naimeshtally_devadmin.adapters.backup import create_manifest
from naimeshtally_devadmin.app import build_runtime
from naimeshtally_devadmin.config import default_config, load_config, save_config, write_dev_authorization
from naimeshtally_devadmin.storage.database import Database


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_runtime_loads_latest_backup_manifest(tmp_path) -> None:
    data_dir = tmp_path / "data"
    config = default_config(data_dir)
    config_path = tmp_path / "config.json"
    save_config(config, config_path)
    write_dev_authorization(data_dir / "dev-authorization.json", enabled=True)

    payload = tmp_path / "a.txt"
    payload.write_text("alpha", encoding="utf-8")
    manifest = create_manifest([payload], base_dir=tmp_path)
    manifest_payload = {
        "created_at": "2026-01-01T00:00:00+00:00",
        "label": "runtime-check",
        "source_root": str(tmp_path),
        "files": [
            {
                "relative_path": entry.relative_path,
                "size_bytes": entry.size_bytes,
                "sha256": entry.sha256,
                "mtime_ns": entry.mtime_ns,
            }
            for entry in manifest
        ],
    }
    database = Database(data_dir / "devadmin.db")
    database.initialize()
    database.save_backup_manifest(manifest_payload["created_at"], "runtime-check", manifest_payload)

    runtime = build_runtime(str(config_path))
    try:
        runtime.start_monitoring()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and runtime.monitoring.latest() is None:
            time.sleep(0.01)
        snapshot = runtime.monitoring.latest()
        assert snapshot is not None
        assert snapshot.by_key()["backup"].status == "ok"
    finally:
        runtime.stop()
        runtime.server.server_close()
