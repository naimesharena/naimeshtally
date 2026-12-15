from __future__ import annotations

import json

from naimeshtally_devadmin.config import (
    ConfigError,
    default_config,
    load_config,
    load_dev_authorization,
    save_config,
    write_dev_authorization,
)
from pathlib import Path


def test_save_and_load(tmp_path: Path) -> None:
    config = default_config(tmp_path / "data", mode="development")
    path = tmp_path / "config.json"
    save_config(config, path)
    loaded = load_config(path)
    assert loaded.mode == "development"
    assert loaded.data_dir == config.data_dir
    assert loaded.listen_port == 8765


def test_production_mode_is_preserved(tmp_path: Path) -> None:
    config = default_config(tmp_path / "data", mode="production")
    path = tmp_path / "config.json"
    save_config(config, path)
    assert load_config(path).mode == "production"


def test_rejects_non_loopback(tmp_path: Path) -> None:
    config = default_config(tmp_path / "data")
    config = config.__class__(
        version=config.version,
        mode=config.mode,
        data_dir=config.data_dir,
        listen_host="0.0.0.0",
        listen_port=config.listen_port,
        tally=config.tally,
        monitor_interval_seconds=config.monitor_interval_seconds,
        gateway_timeout_seconds=config.gateway_timeout_seconds,
        session_ttl_seconds=config.session_ttl_seconds,
        lockout_attempts=config.lockout_attempts,
        lockout_seconds=config.lockout_seconds,
        dev_features=config.dev_features,
    )
    path = tmp_path / "config.json"
    save_config(config, path)
    try:
        load_config(path)
    except ConfigError:
        pass
    else:
        raise AssertionError("non-loopback host was accepted")


def test_invalid_mode(tmp_path: Path) -> None:
    config = default_config(tmp_path / "data")
    path = tmp_path / "config.json"
    save_config(config, path)
    payload = json.loads(path.read_text())
    payload["mode"] = "trial"
    path.write_text(json.dumps(payload))
    try:
        load_config(path)
    except ConfigError:
        pass
    else:
        raise AssertionError("non-loopback host was accepted")


def test_dev_authorization_is_separate(tmp_path: Path) -> None:
    path = tmp_path / "dev-authorization.json"
    assert not load_dev_authorization(path).enabled
    write_dev_authorization(path, enabled=True)
    authorization = load_dev_authorization(path)
    assert authorization.enabled
    assert authorization.created_at
    write_dev_authorization(path, enabled=False)
    assert not load_dev_authorization(path).enabled
