from __future__ import annotations

from pathlib import Path

from naimeshtally_devadmin.adapters.tdl import inventory_tdl_files, tdl_check
from naimeshtally_devadmin.adapters.tally_config import TallyConfig


def test_inventory_and_check(tmp_path) -> None:
    one = tmp_path / "one.tcp"
    two = tmp_path / "two.tcp"
    one.write_text("TDL file one", encoding="utf-8")
    two.write_text("TDL file two", encoding="utf-8")
    config = TallyConfig(source=tmp_path / "naimeshtally.ini", tdl_files=(str(one), str(two)))
    inventory = inventory_tdl_files(config)
    assert inventory.present == 2
    assert all(entry.sha256 for entry in inventory.entries)
    result = tdl_check(config)
    assert result.status == "ok"
    assert result.details["inventory_only"] is True


def test_missing_tdl_is_reported(tmp_path) -> None:
    missing = tmp_path / "missing.tcp"
    config = TallyConfig(source=tmp_path / "naimeshtally.ini", tdl_files=(str(missing),))
    result = tdl_check(config)
    assert result.status == "error"
    assert "missing" in result.message.lower()


def test_no_tdl_is_skipped(tmp_path) -> None:
    result = tdl_check(TallyConfig(source=tmp_path / "naimeshtally.ini"))
    assert result.status == "skipped"
