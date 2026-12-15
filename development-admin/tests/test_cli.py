from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout

from naimeshtally_devadmin.cli.main import main


def test_init_create_user_doctor_audit(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "devdata"
    assert main(["init", "--data-dir", str(data_dir), "--mode", "development"]) == 0
    assert (data_dir / "config.json").is_file()
    assert (data_dir / "dev-authorization.json").is_file()

    monkeypatch.setattr(sys, "stdin", io.StringIO("correct horse battery staple\n"))
    assert (
        main(
            [
                "--config",
                str(data_dir / "config.json"),
                "create-user",
                "--username",
                "admin",
                "--password-stdin",
                "--role",
                "admin",
            ]
        )
        == 0
    )
    assert main(["--config", str(data_dir / "config.json"), "audit", "verify"]) == 0
    assert main(["--config", str(data_dir / "config.json"), "doctor", "--json"]) == 1


def test_init_refuses_overwrite_without_force(tmp_path) -> None:
    data_dir = tmp_path / "devdata"
    assert main(["init", "--data-dir", str(data_dir)]) == 0
    assert main(["init", "--data-dir", str(data_dir)]) == 2
    assert main(["init", "--data-dir", str(data_dir), "--force"]) == 0


def test_production_init_removes_development_authorization(tmp_path) -> None:
    data_dir = tmp_path / "devdata"
    assert main(["init", "--data-dir", str(data_dir), "--mode", "development"]) == 0
    assert (data_dir / "dev-authorization.json").is_file()
    assert main(["init", "--data-dir", str(data_dir), "--mode", "production", "--force"]) == 0
    assert not (data_dir / "dev-authorization.json").exists()
    assert main(["--config", str(data_dir / "config.json"), "audit", "verify"]) == 0


def test_config_round_trip(tmp_path) -> None:
    data_dir = tmp_path / "devdata"
    assert main(["init", "--data-dir", str(data_dir), "--listen-port", "9001"]) == 0
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        assert main(["--config", str(data_dir / "config.json"), "config"]) == 0
    payload = json.loads(buffer.getvalue())
    assert payload["listen_port"] == 9001
    assert payload["mode"] == "development"
