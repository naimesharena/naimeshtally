"""Read-only Tally.NET gateway connectivity probe.

Tally.NET is not a documented public API.  The probe therefore performs a TCP
connect and, optionally, reads a banner.  It does not log in, open a company,
or send company-data commands.  An optional command can be supplied by an
operator for controlled testing; it is off by default.
"""

from __future__ import annotations

import socket
import time
from dataclasses import dataclass
from typing import Protocol

from ..models import CheckResult


@dataclass(frozen=True)
class GatewayProbeResult:
    reachable: bool
    latency_ms: int
    banner: str = ""
    error: str | None = None


class GatewayProbe(Protocol):
    def probe(self, host: str, port: int, timeout: float) -> GatewayProbeResult: ...


class TallyNetGatewayProbe:
    """TCP probe with an optional, explicitly configured banner command."""

    def __init__(
        self,
        *,
        timeout: float = 2.0,
        command: bytes | None = None,
    ) -> None:
        self.timeout = timeout
        self.command = command

    def probe(self, host: str, port: int, timeout: float | None = None) -> GatewayProbeResult:
        started = time.monotonic()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout or self.timeout)
        try:
            sock.connect((host, int(port)))
            if self.command:
                sock.sendall(self.command)
            try:
                data = sock.recv(4096)
            except socket.timeout:
                data = b""
            latency = int((time.monotonic() - started) * 1000)
            return GatewayProbeResult(
                reachable=True,
                latency_ms=latency,
                banner=data.decode("utf-8", "replace").rstrip("\r\n")[:512],
            )
        except OSError as exc:
            latency = int((time.monotonic() - started) * 1000)
            return GatewayProbeResult(
                reachable=False,
                latency_ms=latency,
                error=f"{type(exc).__name__}: {exc}",
            )
        finally:
            sock.close()


def gateway_check(
    probe: GatewayProbe,
    host: str,
    port: int,
    timeout: float,
) -> CheckResult:
    result = probe.probe(host, port, timeout)
    if result.reachable:
        return CheckResult(
            key="gateway_port",
            label="Gateway TCP endpoint",
            status="ok",
            message=f"Reachable on {host}:{port} ({result.latency_ms} ms)",
            details={"host": host, "port": port, "banner": result.banner},
        )
    return CheckResult(
        key="gateway_port",
        label="Gateway TCP endpoint",
        status="error",
        message=f"Not reachable on {host}:{port}: {result.error}",
        details={"host": host, "port": port},
    )
