"""Command-line interface for the Development Admin companion."""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import os
import sys
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

from ..adapters.backup import (
    ManifestEntry,
    create_manifest,
    restore_to_staging,
    verify_manifest,
)
from ..api.server import ProductionModeError
from ..app import build_diagnostics_context, build_runtime
from ..security.passwords import hash_password
from ..config import (
    ConfigError,
    default_config,
    load_config,
    save_config,
    write_dev_authorization,
)
from ..logging_utils import configure_logging
from ..security.auth import UserService, validate_username
from ..security.passwords import validate_password
from ..services.diagnostics import DiagnosticsContext, run_diagnostics
from ..storage.audit import AuditLogger
from ..storage.database import Database


def _normalize_role(role: str) -> str:
    value = role.strip().lower()
    if value in {"admin", "administrator", "root"}:
        return "admin"
    if value in {"developer", "user", "viewer"}:
        return "developer"
    raise ValueError("role must be 'admin' or 'developer'")


def _default_data_dir() -> Path:
    if os.name == "nt":
        program_data = os.environ.get("ProgramData")
        if program_data:
            return Path(program_data) / "NaimeshTallyDevAdmin"
    return Path.home() / ".local" / "share" / "naimeshtally-devadmin"


def _ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


def _load_config_or_die(path: str | None) -> tuple[object, Path]:
    config_path = Path(path).expanduser().resolve(strict=False) if path else _default_config_path()
    try:
        config = load_config(config_path)
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    return config, config_path


def _default_config_path() -> Path:
    return _default_data_dir() / "config.json"


def _load_database(config: object) -> Database:
    db = Database(config.data_dir / "devadmin.db")  # type: ignore[attr-defined]
    db.initialize()
    return db


def _build_context(config: object, **kwargs) -> DiagnosticsContext:
    from ..app import build_diagnostics_context

    return build_diagnostics_context(config, **kwargs)  # type: ignore[arg-type]


def _print_snapshot(snapshot) -> None:
    summary = snapshot.summary()
    print(
        f"diagnostics: {snapshot.generated_at}  "
        f"ok={summary.get('ok', 0)} warning={summary.get('warning', 0)} "
        f"error={summary.get('error', 0)} skipped={summary.get('skipped', 0)}"
    )
    for result in snapshot.results:
        print(f"[{result.status.upper():7}] {result.label}: {result.message}")


def _cmd_init(args: argparse.Namespace) -> int:
    data_dir = Path(args.data_dir).expanduser().resolve(strict=False)
    config_path = data_dir / "config.json"
    if config_path.exists() and not args.force:
        print(f"refusing to overwrite existing configuration: {config_path}", file=sys.stderr)
        return 2
    _ensure_private_dir(data_dir)
    config = default_config(data_dir, mode=args.mode, listen_port=args.listen_port)
    config = _with_tally_paths(config, args)
    save_config(config, config_path)
    if args.mode == "development":
        write_dev_authorization(data_dir / "dev-authorization.json", enabled=True)
    else:
        authorization_path = data_dir / "dev-authorization.json"
        if authorization_path.exists():
            authorization_path.unlink()
    db = Database(data_dir / "devadmin.db")
    db.initialize()
    logs_dir = data_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    print(f"created configuration: {config_path}")
    print(f"data directory:        {data_dir}")
    if args.mode == "development":
        print("development authorization: enabled")
    else:
        print("development authorization: disabled (production fail-closed mode)")
    print()
    print("next steps:")
    print(f"  {sys.executable} -m naimeshtally_devadmin create-user --username admin --role admin")
    print(f"  {sys.executable} -m naimeshtally_devadmin run --config {config_path}")
    return 0


def _with_tally_paths(config, args: argparse.Namespace):
    from dataclasses import replace

    from ..config import TallyPaths

    return replace(
        config,
        tally=TallyPaths(
            install_dir=(
                Path(args.install_dir).expanduser().resolve(strict=False)
                if args.install_dir
                else None
            ),
            config_files=tuple(
                Path(path).expanduser().resolve(strict=False)
                for path in args.config_file
            ),
            data_path=(
                Path(args.data_path).expanduser().resolve(strict=False)
                if args.data_path
                else None
            ),
            gateway_host=args.gateway_host,
            gateway_port=args.gateway_port,
            xml_port=args.xml_port,
            xml_url=args.xml_url,
            odbc_dsn=args.odbc_dsn,
            gateway_service_name=args.gateway_service_name,
            log_paths=tuple(
                Path(path).expanduser().resolve(strict=False)
                for path in args.log_path
            ),
        ),
    )


def _cmd_create_user(args: argparse.Namespace) -> int:
    config, _ = _load_config_or_die(args.config)
    db = _load_database(config)
    username = args.username
    try:
        validate_username(username)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    existing = db.get_user_by_username(username)
    if existing:
        print(f"user already exists: {username}", file=sys.stderr)
        return 2
    if args.password_stdin:
        password = sys.stdin.read().rstrip("\r\n")
    else:
        password = getpass.getpass("New password: ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            print("passwords do not match", file=sys.stderr)
            return 2
    try:
        validate_password(password)
        user = UserService(db).create_user(username, password, _normalize_role(args.role))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    AuditLogger(db).record(
        actor=username,
        action="user.create",
        target=username,
        outcome="success",
        details={"role": user["role"], "user_id": user["id"]},
    )
    print(f"created user '{user['username']}' with role '{user['role']}'.")
    return 0


def _cmd_set_password(args: argparse.Namespace) -> int:
    config, _ = _load_config_or_die(args.config)
    db = _load_database(config)
    user = db.get_user_by_username(args.username)
    if not user:
        print(f"user not found: {args.username}", file=sys.stderr)
        return 2
    if args.password_stdin:
        password = sys.stdin.read().rstrip("\r\n")
    else:
        password = getpass.getpass("New password: ")
        if password != getpass.getpass("Confirm password: "):
            print("passwords do not match", file=sys.stderr)
            return 2
    try:
        validate_password(password)
        db.set_user_password_hash(int(user["id"]), hash_password(password))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    AuditLogger(db).record(
        actor=args.username,
        action="user.password",
        target=args.username,
        outcome="success",
    )
    print("password updated.")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    try:
        runtime = build_runtime(args.config, ui_dir=args.ui_dir)
    except (ConfigError, ProductionModeError) as exc:
        print(f"refusing to start: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"could not bind the local dashboard port: {exc}", file=sys.stderr)
        return 2
    url = f"http://{runtime.config.listen_host}:{runtime.config.listen_port}"
    print(f"development admin dashboard: {url}")
    print("local-only; stop the terminal or service task to stop the server")
    if args.browser:
        import threading

        threading.Timer(0.75, lambda: webbrowser.open(url)).start()
    runtime.start_monitoring()
    try:
        runtime.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping...")
    finally:
        runtime.stop()
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    config, _ = _load_config_or_die(args.config)
    database = _load_database(config)
    latest = database.latest_backup_manifest()
    context = _build_context(
        config,
        backup_manifest=(latest or {}).get("manifest"),
        backup_source_root=(
            Path((latest or {}).get("manifest", {}).get("source_root"))
            if (latest or {}).get("manifest", {}).get("source_root")
            else None
        ),
    )
    snapshot = run_diagnostics(context)
    if args.json:
        print(json.dumps(snapshot.to_dict(), indent=2, sort_keys=True))
    else:
        _print_snapshot(snapshot)
    return 1 if any(result.status == "error" for result in snapshot.results) else 0


def _cmd_audit(args: argparse.Namespace) -> int:
    config, _ = _load_config_or_die(args.config)
    db = _load_database(config)
    logger = AuditLogger(db)
    if args.audit_command == "list":
        events = logger.list_events(limit=args.limit)
        if args.json:
            print(json.dumps({"events": events, "count": len(events)}, indent=2))
        else:
            for event in events:
                print(
                    f"{event['ts']}  {event['actor']}  {event['action']}  "
                    f"{event['target']}  {event['outcome']}"
                )
        return 0
    if args.audit_command == "verify":
        ok, event_id, message = logger.verify()
        print(("ok" if ok else "FAILED"), message, f"event_id={event_id}" if event_id else "")
        return 0 if ok else 1
    if args.audit_command == "export":
        output = Path(args.output).expanduser().resolve(strict=False)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(logger.export_json(limit=args.limit), encoding="utf-8")
        print(f"wrote {output}")
        return 0
    print("unknown audit command", file=sys.stderr)
    return 2


def _expand_paths(values: list[str]) -> list[Path]:
    paths: list[Path] = []
    for raw in values:
        path = Path(raw).expanduser().resolve(strict=False)
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file():
                    paths.append(child)
        else:
            paths.append(path)
    return paths


def _cmd_backup(args: argparse.Namespace) -> int:
    config, _ = _load_config_or_die(args.config)
    db = _load_database(config)
    logger = AuditLogger(db)
    if args.backup_command == "create":
        paths = _expand_paths(args.source)
        if not paths:
            print("no source files", file=sys.stderr)
            return 2
        try:
            source_root = Path(os.path.commonpath([str(path.parent) for path in paths]))
            manifest = create_manifest(paths, base_dir=source_root)
        except (OSError, ValueError) as exc:
            print(f"manifest failed: {exc}", file=sys.stderr)
            return 2
        created_at = datetime.now(timezone.utc).isoformat()
        manifest_payload = {
            "created_at": created_at,
            "label": args.label,
            "source_root": str(source_root),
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
        db.save_backup_manifest(created_at, args.label, manifest_payload)
        logger.record(
            actor="local-admin",
            action="backup.create",
            target=args.label,
            outcome="success",
            details={"files": len(manifest)},
        )
        print(f"created manifest with {len(manifest)} file(s).")
        print(f"source root: {manifest_payload['source_root']}")
        return 0
    if args.backup_command == "verify":
        latest = db.latest_backup_manifest()
        if not latest:
            print("no backup manifest recorded", file=sys.stderr)
            return 2
        manifest = latest["manifest"]
        source_root = Path(args.source).expanduser().resolve(strict=False) if args.source else Path(manifest.get("source_root", ""))
        entries = [
            ManifestEntry(
                relative_path=str(item["relative_path"]),
                size_bytes=int(item["size_bytes"]),
                sha256=str(item["sha256"]),
                mtime_ns=int(item.get("mtime_ns", 0)),
            )
            for item in manifest.get("files", [])
        ]
        result = verify_manifest(entries, root=source_root)
        print(json.dumps(result.to_dict(), indent=2))
        return 0 if result.ok else 1
    if args.backup_command == "restore":
        latest = db.latest_backup_manifest()
        if not latest:
            print("no backup manifest recorded", file=sys.stderr)
            return 2
        manifest = latest["manifest"]
        source_root = Path(args.source).expanduser().resolve(strict=False) if args.source else Path(manifest.get("source_root", ""))
        target = Path(args.target).expanduser().resolve(strict=False)
        allowed = Path(args.allowed_root).expanduser().resolve(strict=False) if args.allowed_root else None
        entries = [
            ManifestEntry(
                relative_path=str(item["relative_path"]),
                size_bytes=int(item["size_bytes"]),
                sha256=str(item["sha256"]),
                mtime_ns=int(item.get("mtime_ns", 0)),
            )
            for item in manifest.get("files", [])
        ]
        try:
            result = restore_to_staging(entries, source_root=source_root, target_dir=target, allowed_root=allowed)
        except (OSError, ValueError) as exc:
            print(f"restore failed: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(result.to_dict(), indent=2))
        return 0 if result.ok else 1
    if args.backup_command == "list":
        latest = db.latest_backup_manifest()
        print(json.dumps(latest, indent=2) if latest else "{}")
        return 0
    print("unknown backup command", file=sys.stderr)
    return 2


def _cmd_config(args: argparse.Namespace) -> int:
    config, path = _load_config_or_die(args.config)
    payload = {
        "path": str(path),
        "mode": config.mode,
        "data_dir": str(config.data_dir),
        "listen_host": config.listen_host,
        "listen_port": config.listen_port,
        "monitor_interval_seconds": config.monitor_interval_seconds,
        "gateway_timeout_seconds": config.gateway_timeout_seconds,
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
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ntda",
        description="Read-only Development Admin companion for NaimeshTally",
    )
    parser.add_argument("--config", help="path to config.json")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="create a separate companion data directory")
    init.add_argument("--data-dir", default=None)
    init.add_argument("--mode", choices=["development", "production"], default="development")
    init.add_argument("--listen-port", type=int, default=8765)
    init.add_argument("--install-dir")
    init.add_argument("--config-file", action="append", default=[])
    init.add_argument("--data-path")
    init.add_argument("--gateway-host")
    init.add_argument("--gateway-port", type=int, default=10000)
    init.add_argument("--xml-port", type=int)
    init.add_argument("--xml-url")
    init.add_argument("--odbc-dsn")
    init.add_argument("--gateway-service-name")
    init.add_argument("--log-path", action="append", default=[])
    init.add_argument("--force", action="store_true")
    init.set_defaults(func=_cmd_init)

    create = sub.add_parser("create-user", help="create a local developer/admin account")
    create.add_argument("--username", required=True)
    create.add_argument("--role", default="admin")
    create.add_argument("--password-stdin", action="store_true")
    create.set_defaults(func=_cmd_create_user)

    setpw = sub.add_parser("set-password", help="change a local account password")
    setpw.add_argument("--username", required=True)
    setpw.add_argument("--password-stdin", action="store_true")
    setpw.set_defaults(func=_cmd_set_password)

    run = sub.add_parser("run", help="start the local dashboard and monitor")
    run.add_argument("--browser", action="store_true", default=True)
    run.add_argument("--no-browser", dest="browser", action="store_false")
    run.add_argument("--ui-dir")
    run.set_defaults(func=_cmd_run)

    doctor = sub.add_parser("doctor", help="run read-only diagnostics")
    doctor.add_argument("--json", action="store_true")
    doctor.set_defaults(func=_cmd_doctor)

    audit = sub.add_parser("audit", help="inspect the audit chain")
    audit_sub = audit.add_subparsers(dest="audit_command", required=True)
    audit_list = audit_sub.add_parser("list")
    audit_list.add_argument("--limit", type=int, default=100)
    audit_list.add_argument("--json", action="store_true")
    audit_list.set_defaults(func=_cmd_audit)
    audit_verify = audit_sub.add_parser("verify")
    audit_verify.set_defaults(func=_cmd_audit)
    audit_export = audit_sub.add_parser("export")
    audit_export.add_argument("--output", required=True)
    audit_export.add_argument("--limit", type=int, default=500)
    audit_export.set_defaults(func=_cmd_audit)

    backup = sub.add_parser("backup", help="development backup manifest and verification")
    backup_sub = backup.add_subparsers(dest="backup_command", required=True)
    backup_create = backup_sub.add_parser("create")
    backup_create.add_argument("--source", action="append", required=True)
    backup_create.add_argument("--label", default="development-config")
    backup_create.set_defaults(func=_cmd_backup)
    backup_verify = backup_sub.add_parser("verify")
    backup_verify.add_argument("--source")
    backup_verify.set_defaults(func=_cmd_backup)
    backup_restore = backup_sub.add_parser("restore")
    backup_restore.add_argument("--source")
    backup_restore.add_argument("--target", required=True)
    backup_restore.add_argument("--allowed-root")
    backup_restore.set_defaults(func=_cmd_backup)
    backup_list = backup_sub.add_parser("list")
    backup_list.set_defaults(func=_cmd_backup)

    config_cmd = sub.add_parser("config", help="show the companion configuration")
    config_cmd.set_defaults(func=_cmd_config)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(Path(_default_data_dir()) / "logs" / "devadmin.log")
    try:
        return int(args.func(args))
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
