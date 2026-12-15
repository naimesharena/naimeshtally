from __future__ import annotations

from pathlib import Path

from naimeshtally_devadmin.adapters.tally_config import parse_tally_ini


def test_parse_repository_config() -> None:
    repository_ini = Path(__file__).resolve().parents[2] / "naimeshtally.ini"
    config = parse_tally_ini(repository_ini)
    assert config.gateway_server == "PC3:10000"
    assert config.gateway_host == "PC3"
    assert config.gateway_port == 10000
    assert config.server_port == 9000
    assert config.data_path == "Z:\\TallyPrime\\Data"
    assert len(config.tdl_files) == 4
    assert any("CompuGST" in value for value in config.tdl_files)


def test_parse_comments_duplicates_and_ipv6(tmp_path) -> None:
    ini = tmp_path / "naimeshtally.ini"
    ini.write_text(
        "; Tally workstation parameters\n"
        "[TALLY]\n"
        "Tally Gateway Server=[::1]:10000\n"
        "TDL=C:\\Tally\\one.tcp\n"
        "TDL=C:\\Tally\\two.tcp\n"
        "ServerPort=9000\n"
        "Data=C:\\Tally\\Data\n",
        encoding="utf-8",
    )
    config = parse_tally_ini(ini)
    assert config.gateway_host == "::1"
    assert config.gateway_port == 10000
    assert config.tdl_files == ("C:\\Tally\\one.tcp", "C:\\Tally\\two.tcp")
    assert config.server_port == 9000
    assert config.data_path == "C:\\Tally\\Data"


def test_missing_file_returns_empty_config(tmp_path) -> None:
    config = parse_tally_ini(tmp_path / "missing.ini")
    assert config.gateway_host is None
    assert config.tdl_files == ()
