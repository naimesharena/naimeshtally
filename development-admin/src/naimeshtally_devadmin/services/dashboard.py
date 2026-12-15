"""Dashboard snapshot assembly."""

from __future__ import annotations

from typing import Any, Protocol

from ..models import DiagnosticSnapshot


class SnapshotProvider(Protocol):
    def latest(self) -> DiagnosticSnapshot | None: ...


class AuditProvider(Protocol):
    def list_events(self, limit: int = 20) -> list[dict[str, Any]]: ...


class SettingsProvider(Protocol):
    def all_settings(self) -> dict[str, str]: ...


_SAFE_SETTINGS = {
    "monitor_interval_seconds",
    "gateway_timeout_seconds",
    "log_max_bytes",
    "backup_retention_days",
}


class DashboardService:
    def __init__(
        self,
        *,
        config: Any,
        snapshots: SnapshotProvider,
        audit: AuditProvider,
        settings: SettingsProvider | None = None,
    ) -> None:
        self._config = config
        self._snapshots = snapshots
        self._audit = audit
        self._settings = settings

    def get_dashboard(self) -> dict[str, Any]:
        snapshot = self._snapshots.latest()
        if snapshot is None:
            return {
                "generated_at": None,
                "mode": self._config.mode,
                "status": "not_collected",
                "summary": None,
                "sections": {},
                "audit": {"recent": [], "count": 0},
                "settings": {},
            }
        sections = snapshot.by_key()
        recent = self._audit.list_events(limit=20)
        settings = {}
        if self._settings is not None:
            all_settings = self._settings.all_settings()
            settings = {
                key: all_settings[key]
                for key in _SAFE_SETTINGS
                if key in all_settings
            }
        return {
            "generated_at": snapshot.generated_at,
            "mode": snapshot.mode,
            "status": "ok",
            "summary": snapshot.summary(),
            "sections": {key: result.to_dict() for key, result in sections.items()},
            "audit": {"recent": recent, "count": len(recent)},
            "settings": settings,
        }
