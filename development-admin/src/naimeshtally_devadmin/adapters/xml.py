"""Optional TallyPrime HTTP/XML endpoint probe.

TallyPrime exposes a documented HTTP/XML gateway in some configurations.  This
adapter only checks reachability and, if the operator supplies a read-only XML
request, sends that request.  It does not invent Tally request schemas or
attempt to access company data without an explicit, user-provided request.
"""

from __future__ import annotations

from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlparse

from ..models import CheckResult


@dataclass(frozen=True)
class XmlProbeResult:
    reachable: bool
    status: int | None = None
    body_snippet: str = ""
    error: str | None = None


class XmlGatewayProbe:
    def __init__(self, *, timeout: float = 3.0, max_body: int = 64 * 1024) -> None:
        self.timeout = timeout
        self.max_body = max_body

    def probe(
        self,
        base_url: str,
        *,
        path: str = "/",
        request_xml: str | None = None,
        timeout: float | None = None,
    ) -> XmlProbeResult:
        parsed = urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return XmlProbeResult(reachable=False, error="base URL must be http(s)://host[:port]")
        if parsed.scheme == "https":
            # HTTPS probing is intentionally not enabled in this first build;
            # local Tally gateways are normally HTTP.  Do not silently downgrade.
            return XmlProbeResult(reachable=False, error="https is not enabled in this build")
        port = parsed.port or 80
        connection = HTTPConnection(parsed.hostname, port, timeout=timeout or self.timeout)
        try:
            connection.request("POST" if request_xml else "GET", path, body=request_xml, headers={"Content-Type": "application/xml"})
            response = connection.getresponse()
            body = response.read(self.max_body).decode("utf-8", "replace")
            return XmlProbeResult(
                reachable=True,
                status=response.status,
                body_snippet=body[:512],
            )
        except (HTTPException, OSError) as exc:
            return XmlProbeResult(reachable=False, error=f"{type(exc).__name__}: {exc}")
        finally:
            connection.close()


def xml_check(
    probe: XmlGatewayProbe,
    base_url: str | None,
    *,
    path: str = "/",
    request_xml: str | None = None,
    enabled: bool = False,
) -> CheckResult:
    if not enabled or not base_url:
        return CheckResult(
            key="xml",
            label="HTTP/XML gateway",
            status="skipped",
            message="HTTP/XML diagnostics are not configured.",
        )
    result = probe.probe(base_url, path=path, request_xml=request_xml)
    if not result.reachable:
        return CheckResult(
            key="xml",
            label="HTTP/XML gateway",
            status="error",
            message=f"HTTP/XML endpoint unreachable: {result.error}",
            details={"url": base_url, "path": path},
        )
    if result.status is not None and 400 <= result.status < 500:
        return CheckResult(
            key="xml",
            label="HTTP/XML gateway",
            status="warning",
            message=f"HTTP/XML endpoint returned HTTP {result.status}",
            details={"url": base_url, "path": path, "status": result.status},
        )
    return CheckResult(
        key="xml",
        label="HTTP/XML gateway",
        status="ok",
        message=f"HTTP/XML endpoint reachable (HTTP {result.status})",
        details={"url": base_url, "path": path, "status": result.status},
    )
