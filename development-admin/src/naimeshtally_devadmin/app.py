"""Application wiring shared by the CLI and optional Windows service wrapper."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .adapters.gateway import TallyNetGatewayProbe
from .adapters.logs import collect_log_files
from .adapters.odbc import OdbcAdapter
from .adapters.tally_config import parse_tally_ini
from .adapters.windows import ProcessAdapter, ServiceAdapter, WindowsProcessAdapter, WindowsServiceAdapter
from .adapters.xml import XmlGatewayProbe
from .api.server import ApiServer, ApiState, create_api_server
from .config import AppConfig, DevAuthorization, load_config, load_dev_authorization
from .models import DiagnosticSnapshot
from .security.auth import UserService
from .security.sessions import SessionManager
from .services.dashboard import DashboardService
from .services.diagnostics import DiagnosticsContext, run_diagnostics
from .services.monitoring import MonitoringService
from .storage.audit import AuditLogger
from .storage.database import Database


def _default_ui_dir() -> Path | None:
    candidate = Path(__file__).resolve().parent.parent.parent / "ui"
    return candidate if candidate.is_dir() else None


def build_diagnostics_context(
    config: AppConfig,
    *,
    backup_manifest: dict | None = None,
    backup_source_root: Path | None = None,
) -> DiagnosticsContext:
    import os

    tally_config = None
    if config.tally.config_files:
        first = config.tally.config_files[0]
        if first.is_file():
            try:
                tally_config = parse_tally_ini(first)
            except Exception:
                tally_config = None

    process_adapter: ProcessAdapter | None = None
    service_adapter: ServiceAdapter | None = None
    if os.name == "nt":
        process_adapter = WindowsProcessAdapter()
        service_adapter = WindowsServiceAdapter()

    return DiagnosticsContext(
        config=config,
        process_adapter=process_adapter,
        service_adapter=service_adapter,
        gateway_probe=TallyNetGatewayProbe(timeout=config.gateway_timeout_seconds),
        odbc_adapter=OdbcAdapter(config.tally.install_dir),
        xml_probe=XmlGatewayProbe(),
        log_collector=collect_log_files,
        tally_config=tally_config,
        backup_manifest=backup_manifest,
        backup_source_root=backup_source_root,
    )


@dataclass
class ApplicationRuntime:
    config: AppConfig
    dev_authorization: DevAuthorization
    database: Database
    auth: UserService
    sessions: SessionManager
    audit: AuditLogger
    dashboard: DashboardService
    monitoring: MonitoringService
    server: ApiServer
    ui_dir: Path | None = None

    def start_monitoring(self) -> None:
        self.monitoring.start()

    def serve_forever(self) -> None:
        self.server.serve_forever()

    def stop(self) -> None:
        self.monitoring.stop()
        self.server.server_close()


def build_runtime(
    config_path: str | Path,
    *,
    ui_dir: str | Path | None = None,
) -> ApplicationRuntime:
    config = load_config(config_path)
    authorization_path = config.data_dir / "dev-authorization.json"
    authorization = load_dev_authorization(authorization_path)
    database = Database(config.data_dir / "devadmin.db")
    database.initialize()
    auth = UserService(database)
    sessions = SessionManager(database, ttl_seconds=config.session_ttl_seconds)
    audit = AuditLogger(database)
    context = build_diagnostics_context(config)

    def run_checks() -> DiagnosticSnapshot:
        latest = database.latest_backup_manifest()
        if latest:
            manifest = latest.get("manifest") or {}
            context.backup_manifest = manifest or None
            source_root = manifest.get("source_root")
            context.backup_source_root = Path(source_root) if source_root else None
        else:
            context.backup_manifest = None
            context.backup_source_root = None
        return run_diagnostics(context)

    monitoring = MonitoringService(
        run_checks,
        interval_seconds=config.monitor_interval_seconds,
        on_snapshot=lambda snapshot: database.save_diagnostic_run(
            snapshot.generated_at, snapshot.summary()
        ),
    )
    dashboard = DashboardService(
        config=config,
        snapshots=monitoring,
        audit=audit,
        settings=database,
    )
    state = ApiState(
        config=config,
        database=database,
        auth=auth,
        sessions=sessions,
        audit=audit,
        dashboard=dashboard,
        dev_authorization=authorization,
        refresh_callback=monitoring.run_once,
    )
    resolved_ui = Path(ui_dir) if ui_dir else _default_ui_dir()
    server = create_api_server(
        state,
        host=config.listen_host,
        port=config.listen_port,
        ui_dir=resolved_ui,
    )
    return ApplicationRuntime(
        config=config,
        dev_authorization=authorization,
        database=database,
        auth=auth,
        sessions=sessions,
        audit=audit,
        dashboard=dashboard,
        monitoring=monitoring,
        server=server,
        ui_dir=resolved_ui,
    )
