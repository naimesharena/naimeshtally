from __future__ import annotations

from pathlib import Path

from naimeshtally_devadmin.adapters.odbc import OdbcAdapter


def test_without_pyodbc_is_skipped(tmp_path) -> None:
    install = tmp_path / "install"
    install.mkdir()
    (install / "TLYODBC.dll").write_bytes(b"MZ")
    adapter = OdbcAdapter(install)
    result = adapter.odbc_check(install)
    assert result.status == "skipped"
    assert result.details["tally_driver_present"] is True
    connection = adapter.test_connection("DSN")
    assert connection.status == "skipped"
