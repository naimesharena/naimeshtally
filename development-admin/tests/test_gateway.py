from __future__ import annotations

import socket
import threading

from naimeshtally_devadmin.adapters.gateway import TallyNetGatewayProbe, gateway_check


def _serve_once(port: int, payload: bytes) -> threading.Thread:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", port))
    server.listen(1)

    def run() -> None:
        try:
            connection, _ = server.accept()
            with connection:
                connection.sendall(payload)
        finally:
            server.close()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread


def test_banner_probe() -> None:
    probe = TallyNetGatewayProbe(timeout=2.0)
    free = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    free.bind(("127.0.0.1", 0))
    port = free.getsockname()[1]
    free.close()
    thread = _serve_once(port, b"READY\r\n")
    result = probe.probe("127.0.0.1", port)
    thread.join(timeout=2)
    assert result.reachable
    assert result.banner == "READY"
    assert result.latency_ms >= 0


def test_optional_command_is_sent() -> None:
    probe = TallyNetGatewayProbe(timeout=2.0, command=b"SERVERINFO FOR\n")
    free = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    free.bind(("127.0.0.1", 0))
    port = free.getsockname()[1]
    free.close()
    received = []

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", port))
    server.listen(1)

    def run() -> None:
        try:
            connection, _ = server.accept()
            with connection:
                received.append(connection.recv(4096))
                connection.sendall(b"OK\r\n")
        finally:
            server.close()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    result = probe.probe("127.0.0.1", port)
    thread.join(timeout=2)
    assert result.reachable
    assert received == [b"SERVERINFO FOR\n"]


def test_unreachable_returns_error() -> None:
    probe = TallyNetGatewayProbe(timeout=0.2)
    result = probe.probe("127.0.0.1", 1)
    assert not result.reachable
    assert result.error


def test_gateway_check_status() -> None:
    class Probe:
        def probe(self, host, port, timeout):
            from naimeshtally_devadmin.adapters.base import PortProbeResult

            return PortProbeResult(reachable=True, latency_ms=3)

    result = gateway_check(Probe(), "127.0.0.1", 10000, 2.0)
    assert result.status == "ok"
