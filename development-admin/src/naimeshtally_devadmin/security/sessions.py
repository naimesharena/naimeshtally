"""Server-side session management."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol

from .tokens import generate_token, hash_token


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Session:
    token: str
    user_id: int
    username: str
    role: str
    csrf_token: str
    expires_at: datetime
    created_at: datetime


class SessionStore(Protocol):
    def create_session(
        self,
        *,
        user_id: int,
        token_hash: str,
        csrf_hash: str,
        expires_at: str,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> None: ...

    def get_session(self, token_hash: str) -> dict | None: ...

    def delete_session(self, token_hash: str) -> None: ...

    def purge_expired_sessions(self, now: datetime) -> int: ...


class SessionManager:
    def __init__(
        self,
        store: SessionStore,
        ttl_seconds: int = 12 * 60 * 60,
    ) -> None:
        self._store = store
        self._ttl_seconds = ttl_seconds

    def create(
        self,
        *,
        user_id: int,
        username: str,
        role: str,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> Session:
        token = generate_token()
        csrf_token = generate_token()
        now = _utc_now()
        expires_at = now + timedelta(seconds=self._ttl_seconds)
        self._store.create_session(
            user_id=user_id,
            token_hash=hash_token(token),
            csrf_hash=hash_token(csrf_token),
            expires_at=expires_at.isoformat(),
            ip=ip,
            user_agent=user_agent,
        )
        return Session(
            token=token,
            user_id=user_id,
            username=username,
            role=role,
            csrf_token=csrf_token,
            expires_at=expires_at,
            created_at=now,
        )

    def get(self, token: str) -> Session | None:
        if not token:
            return None
        row = self._store.get_session(hash_token(token))
        if not row:
            return None
        try:
            expires_at = datetime.fromisoformat(row["expires_at"])
        except (KeyError, TypeError, ValueError):
            return None
        if expires_at <= _utc_now():
            self._store.delete_session(hash_token(token))
            return None
        return Session(
            token=token,
            user_id=int(row["user_id"]),
            username=str(row["username"]),
            role=str(row["role"]),
            csrf_token="",  # never return the raw CSRF token again
            expires_at=expires_at,
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def csrf_matches(self, token: str, supplied: str | None) -> bool:
        if not supplied:
            return False
        # The raw CSRF token is only returned once at login.  The session
        # store keeps its hash; compare against that hash.
        row = self._store.get_session(hash_token(token))
        if not row:
            return False
        return hmac_compare_digest(row["csrf_hash"], hash_token(supplied))

    def revoke(self, token: str) -> None:
        if token:
            self._store.delete_session(hash_token(token))

    def purge_expired(self) -> int:
        return self._store.purge_expired_sessions(_utc_now())


def hmac_compare_digest(left: str, right: str) -> bool:
    import hmac as _hmac

    return _hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))
