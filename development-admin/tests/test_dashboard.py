from __future__ import annotations

from naimeshtally_devadmin.models import CheckResult, DiagnosticSnapshot
from naimeshtally_devadmin.services.dashboard import DashboardService
from tests.helpers import make_config, make_db


class FakeSnapshots:
    def __init__(self, snapshot):
        self.snapshot = snapshot

    def latest(self):
        return self.snapshot


class FakeAudit:
    def list_events(self, limit=20):
        return [{"id": 1, "action": "test"}]


def test_dashboard_filters_unsafe_settings(tmp_path) -> None:
    config = make_config(tmp_path)
    db = make_db(config)
    db.set_setting("monitor_interval_seconds", "120")
    db.set_setting("unrelated_internal_key", "secret")
    snapshot = DiagnosticSnapshot(
        generated_at="2026-01-01T00:00:00+00:00",
        mode="development",
        results=[CheckResult("test", "Test", "ok", "ok")],
    )
    service = DashboardService(
        config=config,
        snapshots=FakeSnapshots(snapshot),
        audit=FakeAudit(),
        settings=db,
    )
    payload = service.get_dashboard()
    assert payload["settings"] == {"monitor_interval_seconds": "120"}
    assert payload["audit"]["count"] == 1
    assert payload["sections"]["test"]["status"] == "ok"


def test_dashboard_without_snapshot(tmp_path) -> None:
    config = make_config(tmp_path)
    db = make_db(config)
    service = DashboardService(
        config=config,
        snapshots=FakeSnapshots(None),
        audit=FakeAudit(),
        settings=db,
    )
    payload = service.get_dashboard()
    assert payload["status"] == "not_collected"
    assert payload["summary"] is None
    assert payload["sections"] == {}
