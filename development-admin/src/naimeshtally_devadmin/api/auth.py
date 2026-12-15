"""Cookie/session helpers used by the HTTP API."""

from __future__ import annotations

from dataclasses import dataclass
from http.cookies import SimpleCookie
from typing import Any

from ..security.authorization import AuthorizationError, is_admin
from ..security.sessions import Session


SESSION_COOKIE = "ntda_session"


@dataclass(frozen=True)
class RequestSession:
    session: Session
    user: dict[str, Any]


def parse_session_cookie(cookie_header: str | None) -> str | None:
    if not cookie_header:
        return None
    cookie = SimpleCookie()
    try:
        cookie.load(cookie_header)
    except Exception:
        return None
    morsel = cookie.get(SESSION_COOKIE)
    return morsel.value if morsel else None


def resolve_session(
    state: Any,
    cookie_header: str | None,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> RequestSession | None:
    token = parse_session_cookie(cookie_header)
    if not token:
        return None
    session = state.sessions.get(token)
    if session is None:
        return None
    return RequestSession(
        session=session,
        user={"id": session.user_id, "username": session.username, "role": session.role},
    )


def require_session(state: Any, cookie_header: str | None) -> RequestSession:
    resolved = resolve_session(state, cookie_header)
    if resolved is None:
        raise AuthorizationError("authentication required")
    return resolved


def require_csrf(session_manager: Any, session: Session, header_value: str | None) -> None:
    if not session_manager.csrf_matches(session.token, header_value or ""):
        raise AuthorizationError("invalid or missing CSRF token")


def require_admin(request_session: RequestSession) -> None:
    if not is_admin(request_session.user):
        raise AuthorizationError("administrator role required")


def require_read_access(request_session: RequestSession) -> None:
    if request_session.user.get("role") not in {"admin", "developer"}:
        raise AuthorizationError("authenticated user required")
