"""Configuration loading and validation.

The companion keeps its own configuration under its own data directory.  It
never writes the original NaimeshTally ``.ini`` files, licence files, or
executables.
"""

from __future__ import annotations

import ipaddress
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ConfigError(ValueError):
    """Raised when configuration is missing or unsafe."""


@dataclass(frozen=True)
class TallyPaths:
    install_dir: Path | None = None
    config_files: tuple[Path, ...] = ()
    data_path: Path | None = None
    gateway_host: str | None = None
    gateway_port: int = 10000
    xml_port: int | None = None
    xml_url: str | None = None
    odbc_dsn: str | None = None
    gateway_service_name: str | None = None
    log_paths: tuple[Path, ...] = ()


@dataclass(frozen=True)
class AppConfig:
    version: int
    mode: str
    data_dir: Path
    listen_host: str
    listen_port: int
    tally: TallyPaths
    monitor_interval_seconds: float = 60.0
    gateway_timeout_seconds: float = 2.0
    session_ttl_seconds: int = 12 * 60 * 60
    lockout_attempts: int = 5
    lockout_seconds: int = 15 * 60
    dev_features: dict[str, bool] = field(default_factory=dict)
    source_path: Path | None = None


@dataclass(frozen=True)
class DevAuthorization:
    enabled: bool
    path: Path
    created_at: str | None = None


def _as_path(value: Any, base: Path) -> Path:
    if value is None:
        return Path()
    path = Path(os.path.expandvars(str(value))).expanduser()
    if not path.is_absolute():
        path = base / path
    return path.resolve(strict=False)


def _as_tuple(value: Any, base: Path) -> tuple[Path, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, list):
        values = value
    else:
        raise ConfigError("'paths' entries must be strings")
    return tuple(_as_path(item, base) for item in values if item is not None)


def is_loopback(host: str) -> bool:
    candidate = (host or "").strip().lower()
    if candidate in {"localhost", "::1"}:
        return True
    if candidate.startswith("127."):
        try:
            return ipaddress.ip_address(candidate).is_loopback
        except ValueError:
            return False
    try:
        return ipaddress.ip_address(candidate).is_loopback
    except ValueError:
        return False


def default_config(
    data_dir: str | Path,
    *,
    mode: str = "development",
    listen_port: int = 8765,
) -> AppConfig:
    return AppConfig(
        version=1,
        mode=mode,
        data_dir=Path(data_dir).expanduser().resolve(strict=False),
        listen_host="127.0.0.1",
        listen_port=listen_port,
        tally=TallyPaths(),
    )


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path).expanduser().resolve(strict=False)
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"configuration file not found: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {config_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError("configuration root must be a JSON object")

    version = int(raw.get("version", 1))
    if version != 1:
        raise ConfigError(f"unsupported configuration version: {version}")

    mode = str(raw.get("mode", "")).strip().lower()
    if mode not in {"development", "production"}:
        raise ConfigError("mode must be 'development' or 'production'")

    data_dir_value = raw.get("data_dir")
    if not data_dir_value:
        raise ConfigError("data_dir is required")
    data_dir = _as_path(data_dir_value, config_path.parent)

    listen_host = str(raw.get("listen_host", "127.0.0.1")).strip()
    if not listen_host:
        raise ConfigError("listen_host must not be empty")
    if not is_loopback(listen_host):
        raise ConfigError(
            "listen_host must be a loopback address; remote administration is "
            "not enabled by this build"
        )

    try:
        listen_port = int(raw.get("listen_port", 8765))
    except (TypeError, ValueError) as exc:
        raise ConfigError("listen_port must be an integer") from exc
    if not 1 <= listen_port <= 65535:
        raise ConfigError("listen_port must be between 1 and 65535")

    tally_raw = raw.get("tally") or {}
    if not isinstance(tally_raw, dict):
        raise ConfigError("tally configuration must be an object")
    gateway_port = int(tally_raw.get("gateway_port", 10000))
    if not 1 <= gateway_port <= 65535:
        raise ConfigError("tally.gateway_port must be between 1 and 65535")
    xml_port_value = tally_raw.get("xml_port")
    xml_port = None if xml_port_value in (None, "") else int(xml_port_value)
    if xml_port is not None and not 1 <= xml_port <= 65535:
        raise ConfigError("tally.xml_port must be between 1 and 65535")
    xml_url = tally_raw.get("xml_url")
    if xml_url is not None:
        xml_url = str(xml_url) or None
    odbc_dsn = tally_raw.get("odbc_dsn")
    if odbc_dsn is not None:
        odbc_dsn = str(odbc_dsn) or None

    tally = TallyPaths(
        install_dir=(
            _as_path(tally_raw["install_dir"], config_path.parent)
            if tally_raw.get("install_dir")
            else None
        ),
        config_files=_as_tuple(tally_raw.get("config_files"), config_path.parent),
        data_path=(
            _as_path(tally_raw["data_path"], config_path.parent)
            if tally_raw.get("data_path")
            else None
        ),
        gateway_host=(
            str(tally_raw["gateway_host"]) if tally_raw.get("gateway_host") else None
        ),
        gateway_port=gateway_port,
        xml_port=xml_port,
        xml_url=xml_url,
        odbc_dsn=odbc_dsn,
        gateway_service_name=(
            str(tally_raw["gateway_service_name"])
            if tally_raw.get("gateway_service_name")
            else None
        ),
        log_paths=_as_tuple(tally_raw.get("log_paths"), config_path.parent),
    )

    try:
        interval = float(raw.get("monitor_interval_seconds", 60.0))
    except (TypeError, ValueError) as exc:
        raise ConfigError("monitor_interval_seconds must be a number") from exc
    if interval < 1:
        raise ConfigError("monitor_interval_seconds must be at least 1")

    try:
        gateway_timeout = float(raw.get("gateway_timeout_seconds", 2.0))
    except (TypeError, ValueError) as exc:
        raise ConfigError("gateway_timeout_seconds must be a number") from exc
    if not 0.1 <= gateway_timeout <= 30:
        raise ConfigError("gateway_timeout_seconds must be between 0.1 and 30")

    try:
        session_ttl = int(raw.get("session_ttl_seconds", 12 * 60 * 60))
    except (TypeError, ValueError) as exc:
        raise ConfigError("session_ttl_seconds must be an integer") from exc
    if session_ttl < 60 or session_ttl > 7 * 24 * 3600:
        raise ConfigError("session_ttl_seconds is out of range")

    try:
        lockout_attempts = int(raw.get("lockout_attempts", 5))
        lockout_seconds = int(raw.get("lockout_seconds", 15 * 60))
    except (TypeError, ValueError) as exc:
        raise ConfigError("lockout settings must be integers") from exc
    if lockout_attempts < 1 or lockout_attempts > 20:
        raise ConfigError("lockout_attempts is out of range")
    if lockout_seconds < 30 or lockout_seconds > 24 * 3600:
        raise ConfigError("lockout_seconds is out of range")

    features_raw = raw.get("dev_features") or {}
    if not isinstance(features_raw, dict):
        raise ConfigError("dev_features must be an object")
    features = {str(key): bool(value) for key, value in features_raw.items()}

    return AppConfig(
        version=version,
        mode=mode,
        data_dir=data_dir,
        listen_host=listen_host,
        listen_port=listen_port,
        tally=tally,
        monitor_interval_seconds=interval,
        gateway_timeout_seconds=gateway_timeout,
        session_ttl_seconds=session_ttl,
        lockout_attempts=lockout_attempts,
        lockout_seconds=lockout_seconds,
        dev_features=features,
        source_path=config_path,
    )


def save_config(config: AppConfig, path: str | Path) -> None:
    """Write a fresh configuration file (used by ``init`` only)."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": config.version,
        "mode": config.mode,
        "data_dir": str(config.data_dir),
        "listen_host": config.listen_host,
        "listen_port": config.listen_port,
        "monitor_interval_seconds": config.monitor_interval_seconds,
        "gateway_timeout_seconds": config.gateway_timeout_seconds,
        "session_ttl_seconds": config.session_ttl_seconds,
        "lockout_attempts": config.lockout_attempts,
        "lockout_seconds": config.lockout_seconds,
        "dev_features": config.dev_features,
        "tally": {
            "install_dir": str(config.tally.install_dir) if config.tally.install_dir else None,
            "config_files": [str(p) for p in config.tally.config_files],
            "data_path": str(config.tally.data_path) if config.tally.data_path else None,
            "gateway_host": config.tally.gateway_host,
            "gateway_port": config.tally.gateway_port,
            "xml_port": config.tally.xml_port,
            "xml_url": config.tally.xml_url,
            "odbc_dsn": config.tally.odbc_dsn,
            "gateway_service_name": config.tally.gateway_service_name,
            "log_paths": [str(p) for p in config.tally.log_paths],
        },
    }
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_dev_authorization(path: str | Path) -> DevAuthorization:
    """Return the companion's own development-mode authorization.

    This is deliberately separate from any Tally licence check.  Its presence
    and ``enabled`` flag select whether the companion's administration API is
    available; it has no effect on TallyPrime's own licence enforcement.
    """

    authorization_path = Path(path).expanduser().resolve(strict=False)
    if not authorization_path.exists():
        return DevAuthorization(enabled=False, path=authorization_path)
    try:
        payload = json.loads(authorization_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DevAuthorization(enabled=False, path=authorization_path)
    if not isinstance(payload, dict) or not bool(payload.get("enabled", False)):
        return DevAuthorization(enabled=False, path=authorization_path)
    return DevAuthorization(
        enabled=True,
        path=authorization_path,
        created_at=str(payload.get("created_at")) if payload.get("created_at") else None,
    )


def write_dev_authorization(path: str | Path, *, enabled: bool = True) -> DevAuthorization:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "enabled": enabled,
        "created_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat(),
        "note": "Companion development-mode switch; not a Tally licence check.",
    }
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return DevAuthorization(enabled=enabled, path=target, created_at=payload["created_at"])
