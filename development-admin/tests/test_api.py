from __future__ import annotations

import http.client
import json
import threading
from pathlib import Path

from naimeshtally_devadmin.api.server import ApiHandler, ApiState, ProductionModeError, create_api_server
from naimeshtally_devadmin.config import load_dev_authorization, write_dev_authorization
from naimeshtally_devadmin.models import CheckResult, DiagnosticSnapshot
from naimeshtally_devadmin.security.auth import UserService
from naimeshtally_devadmin.security.sessions import SessionManager
from naimeshtally_devadmin.services.dashboard import DashboardService
from naimeshtally_devadmin.storage.audit import AuditLogger
from tests.helpers import add_user, make_config, make_db


class FakeSnapshots:
    def __init__(self, snapshot: DiagnosticSnapshot | None = None) -> None:
        self.snapshot = snapshot

    def latest(self) -> DiagnosticSnapshot | None:
        return self.snapshot


class FakeRefresh:
    def __init__(self, snapshot: DiagnosticSnapshot) -> None:
        self.snapshot = snapshot
        self.calls = 0

    def __call__(self) -> DiagnosticSnapshot:
        self.calls += 1
        return self.snapshot


def _snapshot() -> DiagnosticSnapshot:
    return DiagnosticSnapshot(
        generated_at="2026-01-01T00:00:00+00:00",
        mode="development",
        results=[CheckResult("test", "Test", "ok", "ok")],
    )


def _request(port: int, method: str, path: str, body=None, *, cookie=None, csrf=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {}
    if cookie:
        headers["Cookie"] = cookie
    if csrf:
        headers["X-CSRF-Token"] = csrf
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    connection.request(method, path, body=data, headers=headers)
    response = connection.getresponse()
    raw = response.read()
    result_headers = {key.lower(): value for key, value in response.getheaders()}
    connection.close()
    return response.status, result_headers, raw


def _start_api(tmp_path, *, mode="development", ui_dir=None):
    config = make_config(tmp_path, mode=mode)
    write_dev_authorization(config.data_dir / "dev-authorization.json", enabled=(mode == "development"))
    db = make_db(config)
    add_user(db)
    audit = AuditLogger(db)
    sessions = SessionManager(db, ttl_seconds=3600)
    snapshot = _snapshot()
    refresh = FakeRefresh(snapshot)
    dashboard = DashboardService(
        config=config,
        snapshots=FakeSnapshots(snapshot),
        audit=audit,
        settings=db,
    )
    state = ApiState(
        config=config,
        database=db,
        auth=UserService(db),
        sessions=sessions,
        audit=audit,
        dashboard=dashboard,
        dev_authorization=load_dev_authorization(config.data_dir / "dev-authorization.json"),
        refresh_callback=refresh,
    )
    server = create_api_server(state, host="127.0.0.1", port=0, ui_dir=ui_dir)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, refresh


def test_healthz_and_login_shell(tmp_path) -> None:
    server, thread, _ = _start_api(tmp_path)
    port = server.server_address[1]
    try:
        status, headers, raw = _request(port, "GET", "/api/healthz")
        assert status == 200
        payload = json.loads(raw)
        assert payload["status"] == "ok"
        assert payload["mode"] == "development"
        assert payload["admin_api"] is True
        assert headers["x-frame-options"] == "DENY"
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def test_login_dashboard_audit_settings_and_logout(tmp_path) -> None:
    server, thread, refresh = _start_api(tmp_path)
    port = server.server_address[1]
    try:
        status, _, _ = _request(port, "GET", "/api/dashboard")
        assert status == 401

        status, headers, raw = _request(
            port,
            "POST",
            "/api/login",
            {"username": "admin", "password": "correct horse battery staple"},
        )
        assert status == 200
        payload = json.loads(raw)
        cookie = headers["set-cookie"].split(";")[0]
        csrf = payload["csrf_token"]

        status, _, raw = _request(port, "GET", "/api/dashboard", cookie=cookie)
        assert status == 200
        dashboard = json.loads(raw)
        assert dashboard["summary"]["ok"] == 1
        assert dashboard["sections"]["test"]["status"] == "ok"

        status, _, raw = _request(port, "GET", "/api/audit", cookie=cookie)
        assert status == 200
        assert json.loads(raw)["count"] >= 1

        status, _, raw = _request(
            port,
            "POST",
            "/api/diagnostics/refresh",
            cookie=cookie,
            csrf=csrf,
        )
        assert status == 200
        assert refresh.calls == 1

        status, _, raw = _request(
            port,
            "POST",
            "/api/settings",
            {"monitor_interval_seconds": "120"},
            cookie=cookie,
            csrf=csrf,
        )
        assert status == 200
        assert json.loads(raw)["updated"]["monitor_interval_seconds"] == "120"
        assert server.state.database.get_setting("monitor_interval_seconds") == "120"

        status, _, _ = _request(port, "POST", "/api/logout", cookie=cookie, csrf=csrf)
        assert status == 200
        status, _, _ = _request(port, "GET", "/api/dashboard", cookie=cookie)
        assert status == 401
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def test_csrf_and_wrong_password(tmp_path) -> None:
    server, thread, _ = _start_api(tmp_path)
    port = server.server_address[1]
    try:
        status, headers, raw = _request(
            port,
            "POST",
            "/api/login",
            {"username": "admin", "password": "wrong password value"},
        )
        assert status == 401
        cookie = headers.get("set-cookie")
        assert cookie is None

        status, headers, raw = _request(
            port,
            "POST",
            "/api/login",
            {"username": "admin", "password": "correct horse battery staple"},
        )
        assert status == 200
        session_cookie = headers["set-cookie"].split(";")[0]
        csrf = json.loads(raw)["csrf_token"]
        status, _, _ = _request(
            port,
            "POST",
            "/api/settings",
            {"monitor_interval_seconds": "120"},
            cookie=session_cookie,
        )
        assert status == 403
        status, _, _ = _request(
            port,
            "POST",
            "/api/settings",
            {"monitor_interval_seconds": "120"},
            cookie=session_cookie,
            csrf=csrf,
        )
        assert status == 200
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def test_admin_routes_are_404_when_development_authorization_is_off(tmp_path) -> None:
    config = make_config(tmp_path, mode="development")
    db = make_db(config)
    add_user(db)
    audit = AuditLogger(db)
    dashboard = DashboardService(
        config=config,
        snapshots=FakeSnapshots(_snapshot()),
        audit=audit,
        settings=db,
    )
    state = ApiState(
        config=config,
        database=db,
        auth=UserService(db),
        sessions=SessionManager(db, ttl_seconds=3600),
        audit=audit,
        dashboard=dashboard,
        dev_authorization=load_dev_authorization(config.data_dir / "dev-authorization.json"),
    )
    from naimeshtally_devadmin.api.server import ApiServer

    server = ApiServer(("127.0.0.1", 0), ApiHandler, state, ui_dir=None)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        status, _, _ = _request(port, "GET", "/api/dashboard")
        assert status == 404
        status, _, _ = _request(port, "GET", "/api/healthz")
        assert status == 200
        assert json.loads(_request(port, "GET", "/api/healthz")[2])["admin_api"] is False
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def test_production_mode_refuses_to_start(tmp_path) -> None:
    config = make_config(tmp_path, mode="production")
    db = make_db(config)
    add_user(db)
    audit = AuditLogger(db)
    dashboard = DashboardService(
        config=config,
        snapshots=FakeSnapshots(_snapshot()),
        audit=audit,
        settings=db,
    )
    state = ApiState(
        config=config,
        database=db,
        auth=UserService(db),
        sessions=SessionManager(db, ttl_seconds=3600),
        audit=audit,
        dashboard=dashboard,
        dev_authorization=load_dev_authorization(config.data_dir / "dev-authorization.json"),
    )
    try:
        create_api_server(state, host="127.0.0.1", port=0)
    except ProductionModeError:
        pass
    else:
        raise AssertionError("production mode API was started")


def test_static_assets_and_path_traversal(tmp_path) -> None:
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text("<h1>ok</h1>", encoding="utf-8")
    server, thread, _ = _start_api(tmp_path, ui_dir=ui)
    port = server.server_address[1]
    try:
        status, _, raw = _request(port, "GET", "/")
        assert status == 200
        assert b"ok" in raw
        status, _, _ = _request(port, "GET", "/../config.json")
        assert status in {403, 404}
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()
