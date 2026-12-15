"""Small shared data types used by the diagnostics and API layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

CheckStatus = Literal["ok", "warning", "error", "skipped", "info"]


@dataclass(frozen=True)
class CheckResult:
    """Result of one diagnostic check.

    ``details`` is deliberately kept JSON-serialisable.  Callers must not
    put passwords, session tokens, licence keys or other secrets in it.
    """

    key: str
    label: str
    status: CheckStatus
    message: str
    duration_ms: int = 0
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "status": self.status,
            "message": self.message,
            "duration_ms": self.duration_ms,
            "details": self.details,
        }


@dataclass(frozen=True)
class DiagnosticSnapshot:
    """A point-in-time collection of diagnostic results."""

    generated_at: str
    mode: str
    results: list[CheckResult]

    def summary(self) -> dict[str, int]:
        counts = {"ok": 0, "warning": 0, "error": 0, "skipped": 0, "info": 0}
        for result in self.results:
            counts[result.status] = counts.get(result.status, 0) + 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "mode": self.mode,
            "summary": self.summary(),
            "results": [result.to_dict() for result in self.results],
        }

    def by_key(self) -> dict[str, CheckResult]:
        return {result.key: result for result in self.results}
