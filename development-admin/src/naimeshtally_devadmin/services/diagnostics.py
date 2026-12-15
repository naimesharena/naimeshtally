"""Orchestrates the read-only diagnostic checks."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from ..adapters.backup import ManifestEntry, verify_manifest
from ..adapters.gateway import GatewayProbe, gateway_check
from ..adapters.logs import LogBundle, collect_log_files
from ..adapters.odbc import OdbcAdapter
from ..adapters.tally_config import TallyConfig, parse_tally_ini
from ..adapters.tdl import tdl_check
from ..adapters.windows import ProcessAdapter, ServiceAdapter
from ..adapters.xml import XmlGatewayProbe, xml_check
from ..config import AppConfig
from ..models import CheckResult, DiagnosticSnapshot


@dataclass
class DiagnosticsContext:
    config: AppConfig
    process_adapter: ProcessAdapter | None = None
    service_adapter: ServiceAdapter | None = None
    gateway_probe: GatewayProbe | None = None
    odbc_adapter: OdbcAdapter | None = None
    xml_probe: XmlGatewayProbe | None = None
    log_collector: Callable[[list[Path]], LogBundle] | None = None
    backup_manifest: dict | None = None
    backup_source_root: Path | None = None
    tally_config: TallyConfig | None = None


def _run_check(key: str, label: str, fn: Callable[[], CheckResult]) -> CheckResult:
    started = time.monotonic()
    try:
        result = fn()
        if not isinstance(result, CheckResult):
            raise TypeError("check did not return CheckResult")
        elapsed = int((time.monotonic() - started) * 1000)
        return CheckResult(
            key=result.key,
            label=result.label,
            status=result.status,
            message=result.message,
            duration_ms=elapsed,
            details=result.details,
        )
    except Exception as exc:
        elapsed = int((time.monotonic() - started) * 1000)
        return CheckResult(
            key=key,
            label=label,
            status="error",
            message=f"{type(exc).__name__}: {exc}",
            duration_ms=elapsed,
            details={"exception": type(exc).__name__},
        )


def _config_check(ctx: DiagnosticsContext) -> CheckResult:
    config_files = ctx.config.tally.config_files
    if not config_files:
        return CheckResult(
            key="config",
            label="Workstation configuration",
            status="skipped",
            message="No naimeshtally.ini path configured.",
        )
    parsed_results = []
    errors = []
    for path in config_files:
        if not path.is_file():
            errors.append(f"missing: {path}")
            continue
        try:
            parsed = parse_tally_ini(path)
            parsed_results.append((path, parsed))
        except Exception as exc:
            errors.append(f"{path}: {exc}")
    if not parsed_results:
        return CheckResult(
            key="config",
            label="Workstation configuration",
            status="error",
            message="Configuration file(s) could not be read.",
            details={"errors": errors},
        )
    source, parsed = parsed_results[0]
    warnings = []
    if parsed.gateway_host is None:
        warnings.append("no Tally Gateway Server entry")
    if parsed.data_path and not Path(parsed.data_path).exists():
        warnings.append("configured data path does not exist")
    if parsed.data_path is None:
        warnings.append("no Data path configured")
    status = "warning" if warnings else "ok"
    return CheckResult(
        key="config",
        label="Workstation configuration",
        status=status,
        message=f"Parsed {source.name}" if not warnings else "; ".join(warnings),
        details={
            "source": str(source),
            "gateway_server": parsed.gateway_server,
            "gateway_host": parsed.gateway_host,
            "gateway_port": parsed.gateway_port,
            "server_port": parsed.server_port,
            "data_path": parsed.data_path,
            "tdl_count": len(parsed.tdl_files),
            "warnings": warnings,
            "errors": errors,
        },
    )


def _application_check(ctx: DiagnosticsContext) -> CheckResult:
    if ctx.process_adapter is None:
        return CheckResult(
            key="application",
            label="Workstation process",
            status="skipped",
            message="Process adapter unavailable.",
        )
    process = ctx.process_adapter.find("naimeshtally.exe")
    if process is None:
        return CheckResult(
            key="application",
            label="Workstation process",
            status="warning",
            message="naimeshtally.exe is not currently running.",
        )
    return CheckResult(
        key="application",
        label="Workstation process",
        status="ok",
        message=f"naimeshtally.exe running (PID {process.pid}).",
        details={"pid": process.pid, "path": process.path},
    )


def _gateway_process_check(ctx: DiagnosticsContext) -> CheckResult:
    if ctx.process_adapter is None:
        return CheckResult(
            key="gateway_process",
            label="Gateway process",
            status="skipped",
            message="Process adapter unavailable.",
        )
    process = ctx.process_adapter.find("naimeshtallygatewayserver.exe")
    if process is None:
        return CheckResult(
            key="gateway_process",
            label="Gateway process",
            status="warning",
            message="naimeshtallygatewayserver.exe is not currently running.",
        )
    return CheckResult(
        key="gateway_process",
        label="Gateway process",
        status="ok",
        message=f"Gateway process running (PID {process.pid}).",
        details={"pid": process.pid, "path": process.path},
    )


def _gateway_service_check(ctx: DiagnosticsContext) -> CheckResult:
    service_name = ctx.config.tally.gateway_service_name
    if not service_name or ctx.service_adapter is None:
        return CheckResult(
            key="gateway_service",
            label="Gateway service",
            status="skipped",
            message="Gateway service name not configured.",
        )
    service = ctx.service_adapter.query(service_name)
    if service is None:
        return CheckResult(
            key="gateway_service",
            label="Gateway service",
            status="warning",
            message=f"Windows service '{service_name}' was not found.",
        )
    state = (service.state or "").lower()
    status = "ok" if state in {"running", "ok", "active"} else "warning"
    return CheckResult(
        key="gateway_service",
        label="Gateway service",
        status=status,
        message=f"Service '{service.name}' state={service.state}.",
        details={"name": service.name, "state": service.state, "start_type": service.start_type},
    )


def _gateway_port_check(ctx: DiagnosticsContext) -> CheckResult:
    if ctx.gateway_probe is None:
        return CheckResult(
            key="gateway_port",
            label="Gateway TCP endpoint",
            status="skipped",
            message="Gateway probe unavailable.",
        )
    host = ctx.config.tally.gateway_host or "127.0.0.1"
    return gateway_check(
        ctx.gateway_probe,
        host,
        ctx.config.tally.gateway_port,
        ctx.config.gateway_timeout_seconds,
    )


def _log_check(ctx: DiagnosticsContext) -> CheckResult:
    paths = list(ctx.config.tally.log_paths)
    if not paths:
        return CheckResult(
            key="logs",
            label="Application logs",
            status="skipped",
            message="No log paths configured.",
        )
    collector = ctx.log_collector or collect_log_files
    try:
        bundle = collector(paths)
    except Exception as exc:
        return CheckResult(
            key="logs",
            label="Application logs",
            status="warning",
            message=f"Log collection failed: {exc}",
        )
    if bundle.error:
        return CheckResult(
            key="logs",
            label="Application logs",
            status="warning",
            message=f"Log collection partially failed: {bundle.error}",
            details={"lines": len(bundle.lines), "truncated": bundle.truncated},
        )
    return CheckResult(
        key="logs",
        label="Application logs",
        status="ok" if bundle.lines else "info",
        message=f"{len(bundle.lines)} log line(s) collected",
        details={
            "lines": len(bundle.lines),
            "truncated": bundle.truncated,
            "sample": [line.line for line in bundle.lines[-3:]],
        },
    )


def _backup_check(ctx: DiagnosticsContext) -> CheckResult:
    if ctx.backup_manifest is None or ctx.backup_source_root is None:
        return CheckResult(
            key="backup",
            label="Backup verification",
            status="skipped",
            message="No backup manifest recorded.",
        )
    try:
        entries = [
            ManifestEntry(
                relative_path=str(item["relative_path"]),
                size_bytes=int(item["size_bytes"]),
                sha256=str(item["sha256"]),
                mtime_ns=int(item.get("mtime_ns", 0)),
            )
            for item in ctx.backup_manifest.get("files", [])
        ]
        result = verify_manifest(entries, root=ctx.backup_source_root)
        return CheckResult(
            key="backup",
            label="Backup verification",
            status="ok" if result.ok else "warning",
            message="Backup manifest verified"
            if result.ok
            else "Backup manifest has missing or changed files",
            details=result.to_dict(),
        )
    except Exception as exc:
        return CheckResult(
            key="backup",
            label="Backup verification",
            status="warning",
            message=f"Backup verification failed: {exc}",
        )


def _odbc_check(ctx: DiagnosticsContext) -> CheckResult:
    adapter = ctx.odbc_adapter or OdbcAdapter(ctx.config.tally.install_dir)
    return adapter.odbc_check(ctx.config.tally.install_dir)


def _xml_check(ctx: DiagnosticsContext) -> CheckResult:
    if not ctx.config.dev_features.get("xml_probe", False):
        return CheckResult(
            key="xml",
            label="HTTP/XML gateway",
            status="skipped",
            message="HTTP/XML diagnostics are disabled.",
        )
    if not ctx.config.tally.xml_url:
        return CheckResult(
            key="xml",
            label="HTTP/XML gateway",
            status="skipped",
            message="HTTP/XML URL not configured.",
        )
    probe = ctx.xml_probe or XmlGatewayProbe()
    return xml_check(probe, ctx.config.tally.xml_url, enabled=True)


def _database_check(ctx: DiagnosticsContext) -> CheckResult:
    dsn = ctx.config.tally.odbc_dsn
    if not dsn:
        return CheckResult(
            key="database",
            label="Database connectivity",
            status="skipped",
            message="No ODBC DSN configured.",
        )
    adapter = ctx.odbc_adapter or OdbcAdapter(ctx.config.tally.install_dir)
    return adapter.test_connection(dsn, timeout_seconds=3)


def run_diagnostics(ctx: DiagnosticsContext) -> DiagnosticSnapshot:
    """Run every check independently; one failure must not stop the others."""

    tally_config = ctx.tally_config
    if tally_config is None and ctx.config.tally.config_files:
        first = ctx.config.tally.config_files[0]
        if first.is_file():
            tally_config = parse_tally_ini(first)
    if tally_config is None:
        tally_config = TallyConfig(source=Path("n/a"))

    checks: list[tuple[str, str, Callable[[], CheckResult]]] = [
        ("application", "Workstation process", lambda: _application_check(ctx)),
        ("gateway_process", "Gateway process", lambda: _gateway_process_check(ctx)),
        ("gateway_service", "Gateway service", lambda: _gateway_service_check(ctx)),
        ("gateway_port", "Gateway TCP endpoint", lambda: _gateway_port_check(ctx)),
        ("config", "Workstation configuration", lambda: _config_check(ctx)),
        ("tdl", "TDL modules", lambda: tdl_check(tally_config)),
        ("odbc", "ODBC drivers", lambda: _odbc_check(ctx)),
        ("xml", "HTTP/XML gateway", lambda: _xml_check(ctx)),
        ("logs", "Application logs", lambda: _log_check(ctx)),
        ("database", "Database connectivity", lambda: _database_check(ctx)),
        ("backup", "Backup verification", lambda: _backup_check(ctx)),
    ]
    results = [_run_check(key, label, fn) for key, label, fn in checks]
    return DiagnosticSnapshot(
        generated_at=datetime.now(timezone.utc).isoformat(),
        mode=ctx.config.mode,
        results=results,
    )
