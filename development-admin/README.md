# NaimeshTally Development Admin

A local, authenticated administration companion for the NaimeshTally development
environment. It runs beside the original application, reads its configuration
and diagnostics, and reports on the workstation, gateway, TDL modules, ODBC
stack, XML gateway, logs, database, and backup integrity. It never modifies the
protected executables, licence files, or production configuration.

> Status: implementation complete for the in-repo feature set. The automated
> test suite passes on Linux/Python 3.11 in this workspace. Windows and Tally
> runtime verification has **not** been performed here; see
> [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md) and
> [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## What is included

| # | Capability | Where |
|---|---|---|
| 1 | Free developer administrator authentication (local accounts, scrypt hashes, sessions, CSRF) | `security/`, `api/auth.py` |
| 2 | Administrator dashboard | `services/dashboard.py`, `ui/` |
| 3 | Original-application monitoring | `adapters/windows.py`, `services/diagnostics.py` |
| 4 | Gateway monitoring (process, service, TCP probe) | `adapters/windows.py`, `adapters/gateway.py` |
| 5 | Configuration diagnostics | `adapters/tally_config.py` |
| 6 | TDL diagnostics | `adapters/tdl.py` |
| 7 | ODBC diagnostics where supported | `adapters/odbc.py` |
| 8 | XML diagnostics where documented | `adapters/xml.py` |
| 9 | Application logs | `adapters/logs.py` |
| 10 | Development settings | `api/server.py` (`/api/settings`), `ui/` |
| 11 | Database diagnostics | `adapters/odbc.py`, `services/diagnostics.py` |
| 12 | Development backup/restore verification | `adapters/backup.py` |
| 13 | Administrative audit history | `storage/audit.py`, `api/server.py` |

## Quick start

```bash
cd development-admin
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"     # Linux/macOS
# .venv\Scripts\pip install -e ".[dev,windows]"   # Windows
```

Create an isolated data directory and a local administrator:

```bash
.venv/bin/python -m naimeshtally_devadmin init --data-dir ./dev-data --mode development
.venv/bin/python -m naimeshtally_devadmin --config ./dev-data/config.json \
  create-user --username admin --role admin
.venv/bin/python -m naimeshtally_devadmin --config ./dev-data/config.json run
```

The dashboard opens at `http://127.0.0.1:8765`. The listener is restricted to
loopback; there is no LAN mode.

## Boundaries

* The companion has its own SQLite database under its data directory.
* It treats the original `.ini`, `.lic`, and `.tsf` files as read-only inputs.
  Only the workstation `.ini` is parsed for diagnostics; licence and state
  files are never decoded, modified, or used as credentials.
* It never patches, replaces, or re-signs `naimeshtally.exe`,
  `naimeshtallygatewayserver.exe`, `naimeshSetup.exe`, or
  `naimeshtallywin.dat`.
* It does not verify, forge, or bypass TallyPrime/Tally Solutions licensing.
  Where the original application requires a valid entitlement, that
  requirement remains; the companion only reports it.
* Production mode (`--mode production`) returns 404 for every admin API route
  and refuses to start the API server, so it fails closed.

See [docs/README.md](docs/README.md) for the documentation index,
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the module map,
[docs/TEST_RESULTS.md](docs/TEST_RESULTS.md) for executed test evidence, and
[docs/WINDOWS_VERIFICATION.md](docs/WINDOWS_VERIFICATION.md) for the outstanding
Windows/Tally verification checklist.
