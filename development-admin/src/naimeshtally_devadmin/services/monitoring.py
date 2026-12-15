"""Background monitoring loop.

The loop is deliberately simple and dependency-free: it runs the diagnostics
runner once immediately, then at a configurable interval.  A lock prevents
overlapping runs if a check takes longer than the interval.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from ..models import DiagnosticSnapshot


@dataclass
class MonitoringStatus:
    running: bool = False
    last_snapshot: DiagnosticSnapshot | None = None
    last_error: str | None = None
    runs: int = 0


class MonitoringService:
    def __init__(
        self,
        runner: Callable[[], DiagnosticSnapshot],
        *,
        interval_seconds: float = 60.0,
        on_snapshot: Callable[[DiagnosticSnapshot], None] | None = None,
    ) -> None:
        self._runner = runner
        self._interval = max(0.01, float(interval_seconds))
        self._on_snapshot = on_snapshot
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self.status = MonitoringStatus()

    @property
    def interval_seconds(self) -> float:
        return self._interval

    def latest(self) -> DiagnosticSnapshot | None:
        return self.status.last_snapshot

    def run_once(self) -> DiagnosticSnapshot | None:
        with self._lock:
            started = time.monotonic()
            try:
                snapshot = self._runner()
            except Exception as exc:
                self.status.last_error = f"{type(exc).__name__}: {exc}"
                return None
            self.status.last_snapshot = snapshot
            self.status.last_error = None
            self.status.runs += 1
            if self._on_snapshot is not None:
                try:
                    self._on_snapshot(snapshot)
                except Exception:
                    pass
            return snapshot

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self.status.running = True
        self._thread = threading.Thread(target=self._loop, name="ntda-monitor", daemon=True)
        self._thread.start()

    def stop(self, *, timeout: float = 5.0) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)
        self._thread = None
        self.status.running = False

    def _loop(self) -> None:
        # Immediate first pass so the dashboard has data without a manual click.
        self.run_once()
        while not self._stop.wait(self._interval):
            self.run_once()
