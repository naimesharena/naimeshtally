"""Local HTTP API and dashboard server.

The server binds to a loopback address only.  In production mode, or when the
companion's development authorization is disabled, administration routes are
not registered at all (requests receive 404).  This is the fail-closed path.
"""

from __future__ import annotations

import json
import mimetypes
import logging
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from .. import __version__
from ..config import AppConfig, DevAuthorization
from ..logging_utils import redact
from ..models import DiagnosticSnapshot
from ..security.authorization import AuthorizationError, dev_mode_active
from .auth import (
    SESSION_COOKIE,
    RequestSession,
    require_admin,
    require_csrf,
    require_read_access,
    resolve_session,
)


class ProductionModeError(RuntimeError):
    """Raised when the admin API is started without development authorization."""


@dataclass
class ApiState:
    config: AppConfig
    database: Any
    auth: Any
    sessions: Any
    audit: Any
    dashboard: Any
    dev_authorization: DevAuthorization
    refresh_callback: Callable[[], DiagnosticSnapshot | None] | None = None


class ApiServer(ThreadingHTTPServer):
    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
        state: ApiState,
        ui_dir: str | Path | None = None,
    ) -> None:
        super().__init__(server_address, handler_class)
        self.state = state
        self.ui_dir = Path(ui_dir) if ui_dir else None


class ApiHandler(BaseHTTPRequestHandler):
    server: ApiServer
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------------
    # HTTP plumbing
    # ------------------------------------------------------------------
    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        message = redact(fmt % args) if args else fmt
        logging.getLogger("ntda.http").debug("%s - %s", self.address_string(), message)

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'",
        )

    def _read_json(self, *, max_bytes: int = 16 * 1024) -> dict:
        length_header = self.headers.get("Content-Length")
        try:
            length = int(length_header) if length_header else 0
        except ValueError as exc:
            raise ValueError("invalid Content-Length") from exc
        if length < 0 or length > max_bytes:
            raise ValueError("request body too large")
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid JSON body") from exc
        if not isinstance(payload, dict):
            raise ValueError("JSON body must be an object")
        return payload

    def _session(self) -> RequestSession | None:
        return resolve_session(self.server.state, self.headers.get("Cookie"))

    def _require_authenticated(self) -> RequestSession:
        session = self._session()
        if session is None:
            raise AuthorizationError("authentication required")
        return session

    def _require_csrf(self, session: RequestSession) -> None:
        require_csrf(self.server.state.sessions, session.session, self.headers.get("X-CSRF-Token"))

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        try:
            self._dispatch("GET")
        except ProductionModeError:
            self._send_error(HTTPStatus.NOT_FOUND, "not found")
        except AuthorizationError as exc:
            status = (
                HTTPStatus.UNAUTHORIZED
                if "authentication" in str(exc)
                else HTTPStatus.FORBIDDEN
            )
            self._send_error(status, str(exc))
        except Exception:
            logging.getLogger("ntda.error").exception("unhandled GET error")
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, "internal server error")

    def do_POST(self) -> None:  # noqa: N802
        try:
            self._dispatch("POST")
        except ProductionModeError:
            self._send_error(HTTPStatus.NOT_FOUND, "not found")
        except AuthorizationError as exc:
            status = (
                HTTPStatus.UNAUTHORIZED
                if "authentication" in str(exc)
                else HTTPStatus.FORBIDDEN
            )
            self._send_error(status, str(exc))
        except ValueError as exc:
            self._send_error(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception:
            logging.getLogger("ntda.error").exception("unhandled POST error")
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, "internal server error")

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        state = self.server.state

        if path == "/api/healthz":
            self._send_json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "mode": state.config.mode,
                    "admin_api": dev_mode_active(state.config, state.dev_authorization),
                    "version": __version__,
                },
            )
            return

        # Everything below is development administration.  In production mode
        # the routes are absent rather than merely returning 403.
        if not dev_mode_active(state.config, state.dev_authorization):
            self._send_error(HTTPStatus.NOT_FOUND, "not found")
            return

        if path == "/api/login":
            if method != "POST":
                self._send_error(HTTPStatus.METHOD_NOT_ALLOWED, "method not allowed")
                return
            self._handle_login()
            return
        if path == "/api/logout":
            if method != "POST":
                self._send_error(HTTPStatus.METHOD_NOT_ALLOWED, "method not allowed")
                return
            self._handle_logout()
            return
        if path == "/api/session":
            if method != "GET":
                self._send_error(HTTPStatus.METHOD_NOT_ALLOWED, "method not allowed")
                return
            request_session = self._require_authenticated()
            self._send_json(HTTPStatus.OK, {"user": request_session.user})
            return

        # The login shell and its static assets are public; every /api route
        # below remains authenticated.  Unknown non-API paths are rejected
        # before authentication so traversal attempts cannot probe sessions.
        if path in {"/", "/index.html", "/app.js", "/styles.css"}:
            self._serve_static(path)
            return
        if path.startswith("/") and not path.startswith("/api/"):
            self._send_error(HTTPStatus.NOT_FOUND, "not found")
            return

        request_session = self._require_authenticated()

        if path == "/api/dashboard" and method == "GET":
            require_read_access(request_session)
            self._send_json(HTTPStatus.OK, state.dashboard.get_dashboard())
            return
        if path == "/api/diagnostics" and method == "GET":
            require_read_access(request_session)
            snapshot = state.dashboard.snapshots.latest()
            if snapshot is None:
                self._send_error(HTTPStatus.SERVICE_UNAVAILABLE, "no diagnostic snapshot yet")
                return
            self._send_json(HTTPStatus.OK, snapshot.to_dict())
            return
        if path == "/api/diagnostics/refresh" and method == "POST":
            require_admin(request_session)
            self._require_csrf(request_session)
            if state.refresh_callback is None:
                self._send_error(HTTPStatus.CONFLICT, "monitoring refresh unavailable")
                return
            snapshot = state.refresh_callback()
            if snapshot is None:
                self._send_error(HTTPStatus.SERVICE_UNAVAILABLE, "diagnostic run failed")
                return
            self._send_json(HTTPStatus.OK, snapshot.to_dict())
            return
        if path == "/api/audit" and method == "GET":
            require_admin(request_session)
            events = state.audit.list_events(limit=100)
            self._send_json(HTTPStatus.OK, {"events": events, "count": len(events)})
            return
        if path == "/api/audit/export" and method == "GET":
            require_admin(request_session)
            payload = state.audit.export_json(limit=500)
            body = payload.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header(
                "Content-Disposition", 'attachment; filename="ntda-audit.json"'
            )
            self.send_header("Content-Length", str(len(body)))
            self._security_headers()
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/config" and method == "GET":
            require_admin(request_session)
            self._send_json(HTTPStatus.OK, self._redacted_config())
            return
        if path == "/api/settings" and method == "POST":
            require_admin(request_session)
            self._require_csrf(request_session)
            try:
                payload = self._read_json()
            except ValueError as exc:
                self._send_error(HTTPStatus.BAD_REQUEST, str(exc))
                return
            self._handle_settings(payload, request_session)
            return
        self._send_error(HTTPStatus.NOT_FOUND, "not found")

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------
    def _handle_login(self) -> None:
        state = self.server.state
        try:
            payload = self._read_json()
        except ValueError as exc:
            self._send_error(HTTPStatus.BAD_REQUEST, str(exc))
            return
        username = str(payload.get("username", ""))
        password = str(payload.get("password", ""))
        ip = self.client_address[0] if self.client_address else None
        result = state.auth.authenticate(
            username,
            password,
            ip=ip,
            lockout_attempts=state.config.lockout_attempts,
            lockout_seconds=state.config.lockout_seconds,
        )
        if not result.ok or result.user is None:
            state.audit.record(
                actor=username,
                action="login",
                target="session",
                outcome="denied",
                details={"reason": result.error},
            )
            self._send_error(HTTPStatus.UNAUTHORIZED, result.error or "authentication failed")
            return
        session = state.sessions.create(
            user_id=result.user["id"],
            username=result.user["username"],
            role=result.user["role"],
            ip=ip,
            user_agent=self.headers.get("User-Agent"),
        )
        state.audit.record(
            actor=result.user["username"],
            action="login",
            target="session",
            outcome="success",
            details={"user_id": result.user["id"], "role": result.user["role"]},
        )
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header(
            "Set-Cookie",
            f"{SESSION_COOKIE}={session.token}; Path=/; HttpOnly; SameSite=Strict; "
            f"Max-Age={state.config.session_ttl_seconds}",
        )
        body = json.dumps(
            {
                "user": result.user,
                "csrf_token": session.csrf_token,
                "expires_at": session.expires_at.isoformat(),
            },
            separators=(",", ":"),
        ).encode("utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _handle_logout(self) -> None:
        session = self._require_authenticated()
        self._require_csrf(session)
        state = self.server.state
        state.sessions.revoke(session.session.token)
        state.audit.record(
            actor=session.user.get("username", ""),
            action="logout",
            target="session",
            outcome="success",
        )
        self.send_response(HTTPStatus.OK)
        self.send_header(
            "Set-Cookie",
            f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0",
        )
        body = b'{"ok":true}'
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _handle_settings(self, payload: dict[str, Any], session: RequestSession) -> None:
        state = self.server.state
        allowed = {
            "monitor_interval_seconds": (1.0, 3600.0),
            "gateway_timeout_seconds": (0.1, 30.0),
            "log_max_bytes": (4096, 10 * 1024 * 1024),
            "backup_retention_days": (1, 365),
        }
        updated: dict[str, str] = {}
        for key, value in payload.items():
            if key not in allowed:
                raise ValueError(f"setting not editable: {key}")
            low, high = allowed[key]
            try:
                number = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{key} must be numeric") from exc
            if not low <= number <= high:
                raise ValueError(f"{key} is outside the allowed range")
            stored = str(int(number)) if number.is_integer() else str(number)
            state.database.set_setting(key, stored)
            updated[key] = stored
        state.audit.record(
            actor=session.user.get("username", ""),
            action="settings.update",
            target="settings",
            outcome="success",
            details=updated,
        )
        self._send_json(HTTPStatus.OK, {"updated": updated})

    def _redacted_config(self) -> dict[str, Any]:
        config = self.server.state.config
        tally = config.tally
        return {
            "mode": config.mode,
            "listen_host": config.listen_host,
            "listen_port": config.listen_port,
            "data_dir": str(config.data_dir),
            "monitor_interval_seconds": config.monitor_interval_seconds,
            "gateway_timeout_seconds": config.gateway_timeout_seconds,
            "tally": {
                "install_dir": str(tally.install_dir) if tally.install_dir else None,
                "config_files": [str(path) for path in tally.config_files],
                "data_path": str(tally.data_path) if tally.data_path else None,
                "gateway_host": tally.gateway_host,
                "gateway_port": tally.gateway_port,
                "xml_port": tally.xml_port,
                "xml_url": tally.xml_url,
                "odbc_dsn": tally.odbc_dsn,
                "gateway_service_name": tally.gateway_service_name,
                "log_paths": [str(path) for path in tally.log_paths],
            },
        }

    def _serve_static(self, path: str) -> None:
        ui_dir = self.server.ui_dir
        if ui_dir is None:
            self._send_error(HTTPStatus.NOT_FOUND, "dashboard assets not installed")
            return
        if path == "/":
            path = "/index.html"
        candidate = (ui_dir / path.lstrip("/")).resolve(strict=False)
        try:
            candidate.relative_to(ui_dir.resolve(strict=False))
        except ValueError:
            self._send_error(HTTPStatus.FORBIDDEN, "forbidden")
            return
        if not candidate.is_file():
            self._send_error(HTTPStatus.NOT_FOUND, "not found")
            return
        body = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)


def create_api_server(
    state: ApiState,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    ui_dir: str | Path | None = None,
) -> ApiServer:
    if not dev_mode_active(state.config, state.dev_authorization):
        raise ProductionModeError(
            "administration API refuses to start outside development mode"
        )
    server = ApiServer((host, port), ApiHandler, state, ui_dir=ui_dir)
    return server
