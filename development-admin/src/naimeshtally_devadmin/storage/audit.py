"""Audit logging with a tamper-evident hash chain."""

from __future__ import annotations

import json
from typing import Any

from ..logging_utils import redact


_SECRET_KEY_MARKERS = ("password", "passwd", "secret", "token", "api_key", "apikey", "authorization")


def sanitize_details(value: Any) -> Any:
    """Recursively remove obvious secrets before persisting audit details."""

    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            if any(marker in key_text.lower() for marker in _SECRET_KEY_MARKERS):
                cleaned[key_text] = "[REDACTED]"
            else:
                cleaned[key_text] = sanitize_details(item)
        return cleaned
    if isinstance(value, list):
        return [sanitize_details(item) for item in value]
    if isinstance(value, str):
        return redact(value)[:2000]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:2000]


class AuditLogger:
    def __init__(self, database: Any) -> None:
        self._database = database

    def record(
        self,
        *,
        actor: str,
        action: str,
        target: str,
        outcome: str,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        try:
            return self._database.append_audit(
                actor=actor,
                action=action,
                target=target,
                outcome=outcome,
                details=sanitize_details(details or {}),
            )
        except Exception as exc:  # pragma: no cover - defensive
            import logging

            logging.getLogger(__name__).error("audit write failed: %s", exc)
            return None

    def verify(self) -> tuple[bool, int | None, str]:
        return self._database.verify_audit()

    def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._database.audit_events(limit=limit)

    def export_json(self, limit: int = 500) -> str:
        return json.dumps(self.list_events(limit=limit), indent=2, sort_keys=True)
