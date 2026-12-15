"""Read-only parser for the Tally workstation ``.ini`` format.

The parser intentionally does not use ``configparser`` for Tally files because
Tally uses repeated keys (notably ``TDL=``) and ``;;`` comments.  It keeps all
values so diagnostics can report duplicates without silently discarding them.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TallyConfig:
    source: Path
    gateway_server: str | None = None
    gateway_host: str | None = None
    gateway_port: int | None = None
    server_port: int | None = None
    data_path: str | None = None
    config_path: str | None = None
    client_server: str | None = None
    lic_timeout: str | None = None
    tdl_files: tuple[str, ...] = ()
    raw: dict[str, dict[str, list[str]]] = field(default_factory=dict)


_KEY_LINE = re.compile(r"^\s*([^=]+?)\s*=\s*(.*?)\s*$")
_HOST_PORT = re.compile(r"^(?:\[(?P<ipv6>[^\]]+)\]|(?P<host>[^:]+))(?::(?P<port>\d+))?$")


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _parse_gateway(value: str) -> tuple[str | None, int | None]:
    value = _strip_quotes(value)
    if not value:
        return None, None
    match = _HOST_PORT.match(value)
    if not match:
        return None, None
    host = match.group("ipv6") or match.group("host")
    port = match.group("port")
    return (host or None), (int(port) if port else None)


def parse_tally_ini(path: str | Path) -> TallyConfig:
    source = Path(path).expanduser().resolve(strict=False)
    try:
        text = source.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return TallyConfig(source=source)

    sections: dict[str, dict[str, list[str]]] = {}
    current = ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(";") or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1].strip().lower()
            sections.setdefault(current, {})
            continue
        match = _KEY_LINE.match(raw_line)
        if not match:
            continue
        key = match.group(1).strip().lower()
        value = _strip_quotes(match.group(2))
        if current:
            sections.setdefault(current, {}).setdefault(key, []).append(value)

    def last(section: str, key: str) -> str | None:
        values = sections.get(section, {}).get(key)
        return values[-1] if values else None

    def all_values(section: str, key: str) -> tuple[str, ...]:
        return tuple(sections.get(section, {}).get(key, []))

    gateway_server = last("tally", "tally gateway server")
    gateway_host, gateway_port = _parse_gateway(gateway_server or "")
    server_port_value = last("tally", "serverport")
    try:
        server_port = int(server_port_value) if server_port_value else None
    except ValueError:
        server_port = None

    tdl_values = all_values("tally", "tdl")
    return TallyConfig(
        source=source,
        gateway_server=gateway_server,
        gateway_host=gateway_host,
        gateway_port=gateway_port,
        server_port=server_port,
        data_path=last("tally", "data"),
        config_path=last("tally", "config"),
        client_server=last("tally", "client server"),
        lic_timeout=last("tally", "lictimeout"),
        tdl_files=tdl_values,
        raw=sections,
    )
