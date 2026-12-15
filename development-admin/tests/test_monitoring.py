from __future__ import annotations

import threading
import time

from naimeshtally_devadmin.models import CheckResult, DiagnosticSnapshot
from naimeshtally_devadmin.services.monitoring import MonitoringService


def test_monitoring_runs_and_stops() -> None:
    calls = []

    def runner():
        calls.append(time.monotonic())
        return DiagnosticSnapshot(
            generated_at="now",
            mode="development",
            results=[CheckResult("test", "Test", "ok", "ok")],
        )

    service = MonitoringService(runner, interval_seconds=0.02)
    service.start()
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and not service.status.runs:
        time.sleep(0.01)
    service.stop()
    assert service.status.runs >= 1
    assert service.latest() is not None
    assert len(calls) >= 1
