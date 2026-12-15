# Test Results

## Environment actually executed

| Item | Value |
|---|---|
| Host OS | Linux (sandbox) |
| Python | 3.11.2 |
| Test runner | pytest 9.2.0 in a local virtual environment |
| Windows host | **not available** |
| TallyPrime / Tally Gateway | **not available** |
| .NET SDK / MSBuild / NuGet | not installed (not required by this Python implementation) |
| `pyodbc` | not installed |
| `pywin32` | not installed |

All results below are from commands actually run in this workspace. They do not
constitute Windows or Tally runtime verification.

## Automated suite

Command:

```bash
cd development-admin
python -m venv /tmp/ntda-venv
/tmp/ntda-venv/bin/pip install pytest
PYTHONPATH=src /tmp/ntda-venv/bin/python -m pytest -q
```

Result:

```text
........................................................                 [100%]
57 passed in 4.24s
```

Collection: `57 tests collected in 0.07s`.

Byte-compilation check:

```bash
PYTHONPATH=src python3 -m compileall -q src tests
# COMPILE_OK
```

Packaging check (executed):

```bash
/tmp/ntda-venv/bin/python -m pip wheel . --no-deps -w /tmp/ntda-wheel
# Created wheel ... naimeshtally_devadmin-0.1.0-py3-none-any.whl (47,951 bytes)
# installed into a clean virtual environment; `ntda --help` and
# `import naimeshtally_devadmin` both succeeded
```

Static UI check (Node 22.22.3 was available in the workspace):

```bash
node --check ui/app.js
# JS_SYNTAX_OK
```

### Coverage by area

| File | Tests | What they establish |
|---|---|---|
| `tests/test_passwords.py` | 5 | scrypt round-trip, unique salts, custom parameters, malformed hashes, password policy |
| `tests/test_sessions.py` | 2 | session create/get/revoke, CSRF match/mismatch, expiry |
| `tests/test_auth.py` | 6 | successful login, generic failure for bad password and unknown user, lockout, disable/role change, username policy |
| `tests/test_config.py` | 5 | config round-trip, production mode preserved, loopback-only enforcement, separate dev-authorization file |
| `tests/test_audit.py` | 2 | hash chain verifies; tampered details are detected; secret redaction |
| `tests/test_tally_config.py` | 3 | real repository `naimeshtally.ini` parsing, comments/duplicates/IPv6, missing file |
| `tests/test_tdl.py` | 3 | TDL inventory and hashes, missing module, no-module skip |
| `tests/test_gateway.py` | 4 | banner probe, optional command sent, unreachable endpoint, check status mapping |
| `tests/test_backup.py` | 4 | manifest/verify/restore, changed and missing files, path-traversal rejection |
| `tests/test_logs.py` | 3 | log collection and redaction, truncation, non-Windows event-log skip |
| `tests/test_odbc.py` | 1 | missing `pyodbc` produces `skipped`, not failure |
| `tests/test_monitoring.py` | 1 | immediate first run, interval loop, stop, non-null latest snapshot |
| `tests/test_diagnostics.py` | 5 | full 11-check snapshot, per-check exception isolation, unreachable gateway, backup-manifest verification, ODBC/database integration |
| `tests/test_dashboard.py` | 2 | safe-settings whitelist, audit count, no-snapshot state |
| `tests/test_api.py` | 6 | healthz and security headers, 401 before login, login/dashboard/audit/refresh/settings/logout flow, CSRF enforcement, development-authorization-off 404s, production-mode refusal, static assets and traversal rejection |
| `tests/test_app.py` | 1 | runtime picks up the latest stored backup manifest for the backup check |
| `tests/test_cli.py` | 4 | `init`/create-user/doctor/audit lifecycle, overwrite refusal, production-mode authorization removal, config round-trip |

## CLI smoke test

Executed against a temporary data directory:

```text
$ python -m naimeshtally_devadmin init --data-dir /tmp/ntda-smoke --mode development
created configuration: /tmp/ntda-smoke/config.json
data directory:        /tmp/ntda-smoke
development authorization: enabled

$ python -m naimeshtally_devadmin --config /tmp/ntda-smoke/config.json create-user \
    --username admin --password-stdin --role admin
created user 'admin' with role 'admin'.

$ python -m naimeshtally_devadmin --config /tmp/ntda-smoke/config.json doctor
diagnostics: 2026-12-15T18:27:37.217981+00:00  ok=1 warning=0 error=1 skipped=9
[SKIPPED] Workstation process: Process adapter unavailable.
[SKIPPED] Gateway process: Process adapter unavailable.
[SKIPPED] Gateway service: Gateway service name not configured.
[ERROR  ] Gateway TCP endpoint: Not reachable on 127.0.0.1:10000: ConnectionRefusedError
[SKIPPED] Workstation configuration: No naimeshtally.ini path configured.
[SKIPPED] TDL modules: No TDL files are referenced by the workstation configuration.
[SKIPPED] ODBC drivers: pyodbc is not installed
[SKIPPED] HTTP/XML gateway: HTTP/XML diagnostics are disabled.
[SKIPPED] Application logs: No log paths configured.
[SKIPPED] Database connectivity: No ODBC DSN configured.
[OK     ] Backup verification: Backup manifest verified

$ python -m naimeshtally_devadmin --config /tmp/ntda-smoke/config.json audit verify
ok audit chain intact

$ python -m naimeshtally_devadmin --config /tmp/ntda-smoke/config.json config
{ ... "listen_port": 8765, "mode": "development" ... }
```

The doctor exit code was `1` because the gateway TCP check reported `error`
against an unreachable endpoint. The backup check reported `ok` because a
manifest had been created earlier in the same data directory. That is the intended semantics: `doctor`
returns non-zero when any check is an error, and reports skipped checks rather
than failing them.

### Backup smoke test

```text
$ python -m naimeshtally_devadmin --config ... backup create \
    --source /tmp/ntda-src/a.txt --source /tmp/ntda-src/sub/b.txt --label smoke
created manifest with 2 file(s).
source root: /tmp/ntda-src

$ python -m naimeshtally_devadmin --config ... backup verify --source /tmp/ntda-src
{ "ok": true, "missing": [], "changed": [], "new_files": [] }

$ python -m naimeshtally_devadmin --config ... backup restore \
    --source /tmp/ntda-src --target /tmp/ntda-staging --allowed-root /tmp
{ "ok": true, ... }
$ find /tmp/ntda-staging -type f
/tmp/ntda-staging/a.txt
/tmp/ntda-staging/sub/b.txt
```

The restore copied and rehashed both files into staging; the live source was
not modified.

## HTTP smoke test

`tests/test_api.py` exercises the real `ThreadingHTTPServer` over loopback:

* unauthenticated `/api/dashboard` returns `401`;
* login returns a session cookie and CSRF token;
* dashboard, audit, refresh, and settings succeed with CSRF;
* logout revokes the session (`401` on reuse);
* a mutation without CSRF returns `403`;
* a wrong password returns `401` with no cookie;
* production mode refuses to construct the API server;

Production-mode CLI check also executed:

```text
$ ntda --config ... run --no-browser
refusing to start: administration API refuses to start outside development mode
$ echo $?
2
```
* `/` serves the bundled UI and `/../config.json` is not served.

## Live dashboard smoke test

A real server was started with `ntda ... run --no-browser` on port 8899 and
exercised over HTTP:

```text
GET /api/healthz                     -> 200 {"status":"ok","mode":"development","admin_api":true,"version":"0.1.0"}
GET /                                -> 200 (bundled UI)
POST /api/login (wrong password)    -> 401
POST /api/login (correct password)  -> 200, session cookie + csrf_token
GET /api/dashboard                   -> 200, 11 sections, summary ok=0 error=1 skipped=10
GET /api/audit                       -> 200
POST /api/settings (no CSRF)        -> 403
```

The dashboard payload was produced by the monitoring service's first pass, so
the live server and the API agreed on the same snapshot.

## Explicitly not verified

* Native Windows process enumeration and service-state reporting.
* `pywin32` imports and COM interaction.
* ODBC driver discovery and any DSN connection test.
* XML gateway request/response behaviour against a live Tally gateway.
* Event-log collection (`Get-WinEvent` path).
* PyInstaller one-file packaging.
* Manual browser walkthrough of the dashboard UI.
* End-to-end TallyPrime start/stop or licence-state changes.

These remain outstanding and are listed in [LIMITATIONS.md](LIMITATIONS.md).
