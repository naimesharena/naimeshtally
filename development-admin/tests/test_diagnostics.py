from __future__ import annotations

from pathlib import Path

from naimeshtally_devadmin.adapters.base import PortProbeResult, ProcessInfo, ServiceInfo
from naimeshtally_devadmin.adapters.tally_config import parse_tally_ini
from naimeshtally_devadmin.models import CheckResult
from naimeshtally_devadmin.services.diagnostics import DiagnosticsContext, run_diagnostics
from tests.helpers import make_config


class FakeProcessAdapter:
    def __init__(self, found: bool = True, error: Exception | None = None) -> None:
        self.found = found
        self.error = error

    def find(self, name: str) -> ProcessInfo | None:
        if self.error:
            raise self.error
        return ProcessInfo(name=name, pid=123) if self.found else None

    def list(self) -> list[ProcessInfo]:
        return []


class FakeServiceAdapter:
    def query(self, name: str) -> ServiceInfo | None:
        return ServiceInfo(name=name, state="Running", start_type="Automatic")


class FakeProbe:
    def probe(self, host: str, port: int, timeout: float) -> PortProbeResult:
        return PortProbeResult(reachable=True, latency_ms=3, banner="READY")


class FakeOdbc:
    def odbc_check(self, install_dir=None) -> CheckResult:
        return CheckResult("odbc", "ODBC drivers", "ok", "1 driver")

    def test_connection(self, dsn: str, timeout_seconds: int = 3) -> CheckResult:
        return CheckResult("database", "Database", "ok", "connected")


def test_full_snapshot(tmp_path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    tdl = tmp_path / "custom.tcp"
    tdl.write_text("tdl", encoding="utf-8")
    ini = tmp_path / "naimeshtally.ini"
    ini.write_text(
        "[TALLY]\n"
        "Tally Gateway Server=127.0.0.1:10000\n"
        "Data=" + str(data) + "\n"
        "ServerPort=9000\n"
        f"TDL={tdl}\n",
        encoding="utf-8",
    )
    config = make_config(
        tmp_path,
        tally={
            "config_files": (ini,),
            "data_path": data,
            "gateway_host": "127.0.0.1",
            "gateway_port": 10000,
            "gateway_service_name": "TallyGateway",
        },
    )
    context = DiagnosticsContext(
        config=config,
        process_adapter=FakeProcessAdapter(),
        service_adapter=FakeServiceAdapter(),
        gateway_probe=FakeProbe(),
        tally_config=parse_tally_ini(ini),
    )
    snapshot = run_diagnostics(context)
    by_key = snapshot.by_key()
    assert by_key["application"].status == "ok"
    assert by_key["gateway_process"].status == "ok"
    assert by_key["gateway_service"].status == "ok"
    assert by_key["gateway_port"].status == "ok"
    assert by_key["config"].status == "ok"
    assert by_key["tdl"].status == "ok"
    assert by_key["odbc"].status == "skipped"
    assert by_key["xml"].status == "skipped"
    assert by_key["database"].status == "skipped"


def test_exception_isolated(tmp_path) -> None:
    config = make_config(tmp_path)
    context = DiagnosticsContext(config=config, process_adapter=FakeProcessAdapter(error=RuntimeError("boom")))
    snapshot = run_diagnostics(context)
    by_key = snapshot.by_key()
    assert by_key["application"].status == "error"
    assert "boom" in by_key["application"].message
    assert by_key["gateway_port"].status == "skipped"


def test_unreachable_gateway(tmp_path) -> None:
    config = make_config(tmp_path, tally={"gateway_host": "127.0.0.1", "gateway_port": 1})

    class DeadProbe:
        def probe(self, host: str, port: int, timeout: float):
            from naimeshtally_devadmin.adapters.base import PortProbeResult

            return PortProbeResult(reachable=False, latency_ms=1, error="refused")

    snapshot = run_diagnostics(
        DiagnosticsContext(config=config, gateway_probe=DeadProbe())
    )
    assert snapshot.by_key()["gateway_port"].status == "error"


def test_backup_manifest_verification(tmp_path) -> None:
    from naimeshtally_devadmin.adapters.backup import create_manifest
    from naimeshtally_devadmin.storage.database import Database

    config = make_config(tmp_path)
    db = Database(config.data_dir / "devadmin.db")
    db.initialize()
    payload = tmp_path / "a.txt"
    payload.write_text("alpha", encoding="utf-8")
    manifest = create_manifest([payload], base_dir=tmp_path)
    manifest_payload = {
        "created_at": "2026-01-01T00:00:00+00:00",
        "label": "test",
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
    db.save_backup_manifest(manifest_payload["created_at"], "test", manifest_payload)
    context = DiagnosticsContext(
        config=config,
        backup_manifest=manifest_payload,
        backup_source_root=tmp_path,
    )
    snapshot = run_diagnostics(context)
    assert snapshot.by_key()["backup"].status == "ok"


def test_odbc_and_database_integration(tmp_path) -> None:
    config = make_config(
        tmp_path,
        tally={"odbc_dsn": "TallyDSN"},
    )
    context = DiagnosticsContext(config=config, odbc_adapter=FakeOdbc())
    snapshot = run_diagnostics(context)
    assert snapshot.by_key()["odbc"].status == "ok"
    assert snapshot.by_key()["database"].status == "ok"
