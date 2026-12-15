"""Windows process and service adapters.

These adapters are imported safely on non-Windows hosts; their methods are
only invoked when the host actually exposes the relevant APIs.
"""

from __future__ import annotations

import csv
import io
import os
import re
import subprocess
from dataclasses import dataclass

from .base import ProcessAdapter, ProcessInfo, ServiceAdapter, ServiceInfo


_SERVICE_NAME_RE = re.compile(r"^[A-Za-z0-9_.\\-]{1,80}$")


@dataclass(frozen=True)
class UnsupportedAdapter:
    message: str = "not available on this platform"

    def find(self, name: str) -> ProcessInfo | None:
        return None

    def list(self) -> list[ProcessInfo]:
        return []


class WindowsProcessAdapter(ProcessAdapter):
    def list(self) -> list[ProcessInfo]:
        if os.name != "nt":
            return []
        try:
            result = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        if result.returncode != 0:
            return []
        processes: list[ProcessInfo] = []
        for row in csv.reader(io.StringIO(result.stdout)):
            if len(row) < 2:
                continue
            name = row[0].strip('"')
            pid_text = row[1].strip('"')
            if name.lower().endswith(".exe"):
                name = name[:-4]
            try:
                pid = int(pid_text)
            except ValueError:
                continue
            processes.append(ProcessInfo(name=name, pid=pid))
        return processes

    def find(self, name: str) -> ProcessInfo | None:
        wanted = name.lower().removesuffix(".exe")
        for process in self.list():
            if process.name.lower() == wanted:
                return process
        return None


class WindowsServiceAdapter(ServiceAdapter):
    def query(self, name: str) -> ServiceInfo | None:
        if os.name != "nt":
            return None
        if not _SERVICE_NAME_RE.match(name):
            return None
        quoted = name.replace("'", "''")
        script = (
            "$s = Get-Service -Name '" + quoted + "' -ErrorAction SilentlyContinue; "
            "if ($null -ne $s) { "
            "$c = Get-CIMInstance Win32_Service -Filter \"Name='" + quoted + "'\"; "
            "[pscustomobject]@{Name=$s.Name;State=$s.Status;StartType=$c.StartMode;Path=$c.PathName} "
            "| ConvertTo-Json -Compress }"
        )
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            result = None
        if result and result.returncode == 0 and result.stdout.strip():
            try:
                import json

                payload = json.loads(result.stdout)
                if isinstance(payload, dict):
                    return ServiceInfo(
                        name=str(payload.get("Name") or name),
                        state=str(payload.get("State") or "unknown"),
                        start_type=str(payload.get("StartType") or "unknown"),
                        path=str(payload.get("Path")) if payload.get("Path") else None,
                    )
            except (ValueError, TypeError):
                pass
        return self._sc_query(name)

    def _sc_query(self, name: str) -> ServiceInfo | None:
        try:
            result = subprocess.run(
                ["sc.exe", "query", name],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if result.returncode != 0:
            return None
        state = "unknown"
        for line in result.stdout.splitlines():
            line = line.strip()
            if line.startswith("STATE"):
                parts = line.split(":", 1)
                if len(parts) == 2:
                    state = parts[1].strip()
                    break
        return ServiceInfo(name=name, state=state)
