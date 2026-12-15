"""Adapter interfaces.

Adapters are the only layer that touches the operating system or the vendor
network services.  Tests can replace them with fakes; production code never
needs to know which concrete adapter is installed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ProcessInfo:
    name: str
    pid: int
    path: str | None = None


class ProcessAdapter(Protocol):
    def find(self, name: str) -> ProcessInfo | None: ...

    def list(self) -> list[ProcessInfo]: ...


@dataclass(frozen=True)
class ServiceInfo:
    name: str
    state: str
    start_type: str = "unknown"
    path: str | None = None


class ServiceAdapter(Protocol):
    def query(self, name: str) -> ServiceInfo | None: ...


@dataclass(frozen=True)
class PortProbeResult:
    reachable: bool
    latency_ms: int
    banner: str = ""
    error: str | None = None


class PortProbe(Protocol):
    def probe(self, host: str, port: int, timeout: float) -> PortProbeResult: ...
