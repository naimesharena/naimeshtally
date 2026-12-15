"""Optional ODBC diagnostics.

The companion never installs ODBC drivers and never reads company ledgers.
It can list registered drivers/DSNs and, when explicitly configured, run a
harmless ``SELECT 1`` connection test against a user-supplied DSN.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..models import CheckResult


@dataclass(frozen=True)
class OdbcStatus:
    available: bool
    drivers: tuple[str, ...] = ()
    data_sources: tuple[str, ...] = ()
    error: str | None = None
    tally_driver_present: bool = False


class OdbcAdapter:
    def __init__(self, install_dir: str | Path | None = None) -> None:
        self.install_dir = Path(install_dir).expanduser() if install_dir else None

    def _tally_driver_file(self) -> bool:
        if not self.install_dir:
            return False
        return (self.install_dir / "TLYODBC.dll").is_file()

    def status(self) -> OdbcStatus:
        try:
            import pyodbc  # type: ignore
        except Exception as exc:  # pragma: no cover - depends on host
            return OdbcStatus(
                available=False,
                error=f"pyodbc is not installed ({exc})",
                tally_driver_present=self._tally_driver_file(),
            )
        try:
            drivers = tuple(sorted(str(name) for name in pyodbc.drivers()))
            sources = tuple(sorted(str(name) for name in pyodbc.dataSources()))
            return OdbcStatus(
                available=True,
                drivers=drivers,
                data_sources=sources,
                tally_driver_present=self._tally_driver_file()
                or any("tly" in driver.lower() for driver in drivers),
            )
        except Exception as exc:  # pragma: no cover - depends on host
            return OdbcStatus(
                available=False,
                error=str(exc),
                tally_driver_present=self._tally_driver_file(),
            )

    def test_connection(self, dsn: str, timeout_seconds: int = 3) -> CheckResult:
        try:
            import pyodbc  # type: ignore
        except Exception as exc:
            return CheckResult(
                key="database",
                label="Database connection",
                status="skipped",
                message=f"ODBC diagnostics unavailable: {exc}",
            )
        try:
            connection = pyodbc.connect(
                dsn,
                timeout=timeout_seconds,
                autocommit=True,
            )
            try:
                cursor = connection.cursor()
                cursor.execute("SELECT 1")
                cursor.fetchone()
            finally:
                connection.close()
            return CheckResult(
                key="database",
                label="Database connection",
                status="ok",
                message=f"Connection test succeeded for DSN '{dsn}'.",
                details={"dsn": dsn},
            )
        except Exception as exc:
            return CheckResult(
                key="database",
                label="Database connection",
                status="error",
                message=f"Connection test failed for DSN '{dsn}': {exc}",
                details={"dsn": dsn},
            )

    def odbc_check(self, install_dir: str | Path | None = None) -> CheckResult:
        adapter = OdbcAdapter(install_dir or self.install_dir)
        status = adapter.status()
        if not status.available:
            return CheckResult(
                key="odbc",
                label="ODBC drivers",
                status="skipped",
                message=status.error or "ODBC diagnostics unavailable",
                details={"tally_driver_present": status.tally_driver_present},
            )
        tally = status.tally_driver_present
        return CheckResult(
            key="odbc",
            label="ODBC drivers",
            status="ok" if tally else "warning",
            message=(
                f"{len(status.drivers)} ODBC driver(s) registered; "
                f"Tally ODBC driver {'detected' if tally else 'not detected'}"
            ),
            details={
                "drivers": list(status.drivers),
                "data_sources": list(status.data_sources),
            },
        )
