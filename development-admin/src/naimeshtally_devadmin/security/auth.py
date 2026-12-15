"""Local developer/administrator authentication.

Credentials are stored only in the companion's own SQLite database.  No
Tally licence, licence file, or vendor credential is consulted or modified.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from ..logging_utils import redact
from .passwords import hash_password, validate_password, verify_password


USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,64}$")
_ROLES = {"admin", "developer"}


@dataclass(frozen=True)
class AuthResult:
    ok: bool
    user: dict | None = None
    error: str | None = None
    locked_until: datetime | None = None


def validate_username(username: str) -> None:
    if not isinstance(username, str) or not USERNAME_RE.match(username):
        raise ValueError(
            "username must be 3-64 characters using letters, digits, '_', '.', or '-'"
        )


class UserService:
    def __init__(self, database: Any) -> None:
        self._db = database

    def create_user(self, username: str, password: str, role: str = "admin") -> dict:
        validate_username(username)
        if role not in _ROLES:
            raise ValueError("invalid role")
        password_hash = hash_password(password)
        try:
            user_id = self._db.create_user(username, password_hash, role)
        except Exception as exc:
            if "UNIQUE" in str(exc).upper():
                raise ValueError("username already exists") from exc
            raise
        return {
            "id": user_id,
            "username": username,
            "role": role,
            "disabled": False,
        }

    def authenticate(
        self,
        username: str,
        password: str,
        *,
        ip: str | None = None,
        lockout_attempts: int = 5,
        lockout_seconds: int = 15 * 60,
    ) -> AuthResult:
        ip = ip or "unknown"
        user = self._db.get_user_by_username(username)
        if not user:
            return AuthResult(ok=False, error="invalid username or password")
        if int(user.get("disabled") or 0):
            return AuthResult(ok=False, error="account disabled")
        failures = self._db.recent_login_failures(
            username, ip, lockout_seconds
        )
        if failures >= lockout_attempts:
            locked_until = datetime.now(timezone.utc) + timedelta(seconds=lockout_seconds)
            return AuthResult(
                ok=False,
                error="too many failed attempts; try again later",
                locked_until=locked_until,
            )
        if not verify_password(password, str(user["password_hash"])):
            self._db.record_login_attempt(
                username=username, ip=ip, success=False
            )
            failures += 1
            error = "invalid username or password"
            locked_until = None
            if failures >= lockout_attempts:
                locked_until = datetime.now(timezone.utc) + timedelta(seconds=lockout_seconds)
                error = "too many failed attempts; try again later"
            return AuthResult(
                ok=False,
                error=error,
                locked_until=locked_until,
            )
        self._db.record_login_attempt(username=username, ip=ip, success=True)
        self._db.clear_login_failures(username, ip)
        self._db.update_last_login(int(user["id"]))
        return AuthResult(
            ok=True,
            user={
                "id": int(user["id"]),
                "username": user["username"],
                "role": user["role"],
                "disabled": False,
            },
        )

    def set_role(self, user_id: int, role: str) -> None:
        if role not in _ROLES:
            raise ValueError("invalid role")
        self._db.set_user_role(user_id, role)

    def set_disabled(self, user_id: int, disabled: bool) -> None:
        self._db.set_user_disabled(user_id, bool(disabled))

    def change_password(self, user_id: int, new_password: str) -> None:
        validate_password(new_password)
        self._db.set_user_password_hash(user_id, hash_password(new_password))
