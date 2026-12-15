"""SQLite persistence for local users, sessions, audit history, and snapshots."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class Database:
    """A small SQLite-backed store.

    A new connection is opened per operation.  SQLite's WAL mode plus a busy
    timeout keeps the monitoring thread and HTTP threads from blocking each
    other under normal local use.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser().resolve(strict=False)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('admin', 'developer')),
                    disabled INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    last_login_at TEXT
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    csrf_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    ip TEXT,
                    user_agent TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_expiry
                    ON sessions(expires_at);
                CREATE TABLE IF NOT EXISTS login_attempts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    ip TEXT NOT NULL,
                    attempted_at TEXT NOT NULL,
                    success INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_login_attempts_lookup
                    ON login_attempts(username, ip, attempted_at);
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS diagnostic_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    generated_at TEXT NOT NULL,
                    summary_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS backup_manifests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    label TEXT NOT NULL,
                    manifest_json TEXT NOT NULL
                );
                """
            )
            conn.execute(
                "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', '1')"
            )

    # ------------------------------------------------------------------
    # Users and authentication
    # ------------------------------------------------------------------
    def create_user(self, username: str, password_hash: str, role: str) -> int:
        if role not in {"admin", "developer"}:
            raise ValueError("invalid role")
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO users(username, password_hash, role, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (username, password_hash, role, _utc_now()),
            )
            return int(cursor.lastrowid)

    def get_user_by_username(self, username: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, username, password_hash, role, disabled, created_at, last_login_at "
                "FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> dict | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, username, password_hash, role, disabled, created_at, last_login_at "
                "FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row) if row else None

    def set_user_disabled(self, user_id: int, disabled: bool) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE users SET disabled = ? WHERE id = ?", (int(disabled), user_id))

    def set_user_role(self, user_id: int, role: str) -> None:
        if role not in {"admin", "developer"}:
            raise ValueError("invalid role")
        with self.connect() as conn:
            conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))

    def update_last_login(self, user_id: int) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE users SET last_login_at = ? WHERE id = ?",
                (_utc_now(), user_id),
            )

    def set_user_password_hash(self, user_id: int, password_hash: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (password_hash, user_id),
            )

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def create_session(
        self,
        *,
        user_id: int,
        token_hash: str,
        csrf_hash: str,
        expires_at: str,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions(token_hash, user_id, csrf_hash, created_at, expires_at, ip, user_agent)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    token_hash,
                    user_id,
                    csrf_hash,
                    _utc_now(),
                    expires_at,
                    ip,
                    user_agent,
                ),
            )

    def get_session(self, token_hash: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT s.token_hash, s.user_id, s.csrf_hash, s.created_at, s.expires_at,
                       s.ip, s.user_agent, u.username, u.role
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            return dict(row) if row else None

    def delete_session(self, token_hash: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def purge_expired_sessions(self, now: datetime) -> int:
        with self.connect() as conn:
            cursor = conn.execute(
                "DELETE FROM sessions WHERE expires_at <= ?",
                (now.isoformat(),),
            )
            return int(cursor.rowcount or 0)

    # ------------------------------------------------------------------
    # Login throttling
    # ------------------------------------------------------------------
    def record_login_attempt(
        self,
        *,
        username: str,
        ip: str,
        success: bool,
        attempted_at: str | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO login_attempts(username, ip, attempted_at, success) VALUES (?, ?, ?, ?)",
                (username, ip, attempted_at or _utc_now(), int(success)),
            )

    def clear_login_failures(self, username: str, ip: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "DELETE FROM login_attempts WHERE username = ? AND ip = ? AND success = 0",
                (username, ip),
            )

    def recent_login_failures(self, username: str, ip: str, window_seconds: int) -> int:
        from datetime import datetime, timedelta, timezone

        cutoff = (
            datetime.now(timezone.utc) - timedelta(seconds=window_seconds)
        ).isoformat()
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS count FROM login_attempts
                WHERE username = ? AND ip = ? AND success = 0
                  AND attempted_at >= ?
                """,
                (username, ip, cutoff),
            ).fetchone()
            return int(row["count"]) if row else 0

    # ------------------------------------------------------------------
    # Audit chain
    # ------------------------------------------------------------------
    def append_audit(
        self,
        *,
        actor: str,
        action: str,
        target: str,
        outcome: str,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        details_json = _canonical_json(details or {})
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                previous = conn.execute(
                    "SELECT hash FROM audit_events ORDER BY id DESC LIMIT 1"
                ).fetchone()
                prev_hash = str(previous["hash"]) if previous else ""
                payload = {
                    "ts": _utc_now(),
                    "actor": actor,
                    "action": action,
                    "target": target,
                    "outcome": outcome,
                    "details_json": details_json,
                    "prev_hash": prev_hash,
                }
                digest = hashlib.sha256(
                    (prev_hash + _canonical_json(payload)).encode("utf-8")
                ).hexdigest()
                cursor = conn.execute(
                    """
                    INSERT INTO audit_events(ts, actor, action, target, outcome, details_json, prev_hash, hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        payload["ts"],
                        actor,
                        action,
                        target,
                        outcome,
                        details_json,
                        prev_hash,
                        digest,
                    ),
                )
                event_id = int(cursor.lastrowid)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        return {
            "id": event_id,
            "ts": payload["ts"],
            "actor": actor,
            "action": action,
            "target": target,
            "outcome": outcome,
            "details": details or {},
            "prev_hash": prev_hash,
            "hash": digest,
        }

    def audit_events(self, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, ts, actor, action, target, outcome, details_json, prev_hash, hash
                FROM audit_events ORDER BY id DESC LIMIT ? OFFSET ?
                """,
                (max(1, min(int(limit), 500)), max(0, int(offset))),
            ).fetchall()
            return [
                {
                    "id": int(row["id"]),
                    "ts": row["ts"],
                    "actor": row["actor"],
                    "action": row["action"],
                    "target": row["target"],
                    "outcome": row["outcome"],
                    "details": json.loads(row["details_json"] or "{}"),
                    "prev_hash": row["prev_hash"],
                    "hash": row["hash"],
                }
                for row in rows
            ]

    def verify_audit(self) -> tuple[bool, int | None, str]:
        previous = ""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, ts, actor, action, target, outcome, details_json, prev_hash, hash "
                "FROM audit_events ORDER BY id ASC"
            ).fetchall()
        for row in rows:
            if row["prev_hash"] != previous:
                return False, int(row["id"]), "previous hash mismatch"
            payload = {
                "ts": row["ts"],
                "actor": row["actor"],
                "action": row["action"],
                "target": row["target"],
                "outcome": row["outcome"],
                "details_json": row["details_json"],
                "prev_hash": row["prev_hash"],
            }
            expected = hashlib.sha256(
                (previous + _canonical_json(payload)).encode("utf-8")
            ).hexdigest()
            if expected != row["hash"]:
                return False, int(row["id"]), "entry hash mismatch"
            previous = row["hash"]
        return True, None, "audit chain intact"

    # ------------------------------------------------------------------
    # Settings and snapshots
    # ------------------------------------------------------------------
    def get_setting(self, key: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else None

    def set_setting(self, key: str, value: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def all_settings(self) -> dict[str, str]:
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            return {str(row["key"]): str(row["value"]) for row in rows}

    def save_diagnostic_run(self, generated_at: str, summary: dict[str, Any]) -> int:
        with self.connect() as conn:
            cursor = conn.execute(
                "INSERT INTO diagnostic_runs(generated_at, summary_json) VALUES (?, ?)",
                (generated_at, json.dumps(summary, sort_keys=True)),
            )
            return int(cursor.lastrowid)

    def latest_diagnostic_run(self) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, generated_at, summary_json FROM diagnostic_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            return {
                "id": int(row["id"]),
                "generated_at": row["generated_at"],
                "summary": json.loads(row["summary_json"]),
            }

    def save_backup_manifest(self, created_at: str, label: str, manifest: dict[str, Any]) -> int:
        with self.connect() as conn:
            cursor = conn.execute(
                "INSERT INTO backup_manifests(created_at, label, manifest_json) VALUES (?, ?, ?)",
                (created_at, label, json.dumps(manifest, sort_keys=True)),
            )
            return int(cursor.lastrowid)

    def latest_backup_manifest(self) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, created_at, label, manifest_json FROM backup_manifests ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            return {
                "id": int(row["id"]),
                "created_at": row["created_at"],
                "label": row["label"],
                "manifest": json.loads(row["manifest_json"]),
            }

    def close(self) -> None:
        # Connections are opened per operation; nothing persistent to close.
        return None
