from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from naimeshtally_devadmin.config import AppConfig, TallyPaths, default_config
from naimeshtally_devadmin.security.auth import UserService
from naimeshtally_devadmin.storage.database import Database


def make_config(tmp_path: Path, *, mode: str = "development", tally: dict | None = None) -> AppConfig:
    data_dir = Path(tmp_path) / "data"
    config = default_config(data_dir, mode=mode)
    if tally:
        config = replace(config, tally=TallyPaths(**tally))
    return config


def make_db(config: AppConfig) -> Database:
    db = Database(config.data_dir / "devadmin.db")
    db.initialize()
    return db


def add_user(
    db: Database,
    username: str = "admin",
    password: str = "correct horse battery staple",
    role: str = "admin",
) -> dict:
    return UserService(db).create_user(username, password, role)
